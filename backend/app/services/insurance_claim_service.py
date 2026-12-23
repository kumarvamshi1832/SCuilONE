from __future__ import annotations

import calendar
import math
import re
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import (
    InsClaim,
    InsClaimStatusHistory,
    InsHospitalNetwork,
    InsPolicy,
    InsPolicyMember,
)
from app.schemas.insurance_day3 import (
    CashlessFinalBillRequest,
    CashlessPreauthCreate,
    ClaimAdjudicateRequest,
    ClaimQueryRequest,
    ClaimResubmitRequest,
    ClaimRulePreviewRequest,
    ClaimSettleRequest,
    PreauthDecisionRequest,
    ReimbursementClaimCreate,
)
from app.services.audit_service import log_audit

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _add_months(d: date, months: int) -> date:
    if months <= 0:
        return d
    total_months = (d.month - 1) + months
    year = d.year + (total_months // 12)
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, max_day))


def _calc_age(dob: date, on_date: date) -> int:
    return on_date.year - dob.year - ((on_date.month, on_date.day) < (dob.month, dob.day))


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def _generate_claim_number(claim_type: str, ref_date: date) -> str:
    prefix = "INSCLM-CSH" if claim_type == "cashless" else "INSCLM-RMB"
    return f"{prefix}-{ref_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _get_active_policy(db: Session, tenant_id: UUID, policy_id: UUID) -> InsPolicy:
    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return policy


def _get_policy_member(db: Session, tenant_id: UUID, policy_id: UUID, policy_member_id: UUID) -> InsPolicyMember:
    member = (
        db.query(InsPolicyMember)
        .filter(
            InsPolicyMember.id == policy_member_id,
            InsPolicyMember.policy_id == policy_id,
            InsPolicyMember.tenant_id == tenant_id,
            InsPolicyMember.deleted_at.is_(None),
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy member not found for this policy.")
    return member


def _get_claim(db: Session, tenant_id: UUID, claim_id: UUID) -> InsClaim:
    claim = (
        db.query(InsClaim)
        .filter(
            InsClaim.id == claim_id,
            InsClaim.tenant_id == tenant_id,
            InsClaim.deleted_at.is_(None),
        )
        .first()
    )
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found.")
    return claim


def _record_timeline(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    from_status: str | None,
    to_status: str,
    user_id: UUID | None,
    note: str | None = None,
) -> InsClaimStatusHistory:
    entry = InsClaimStatusHistory(
        tenant_id=tenant_id,
        claim_id=claim_id,
        from_status=from_status,
        to_status=to_status,
        changed_by_user_id=user_id,
        note=note,
    )
    db.add(entry)
    return entry


def _has_room_rent_waiver_rider(policy: InsPolicy) -> bool:
    """Return True if the policy has an active Room Rent Waiver rider snapshot."""
    riders = getattr(policy, "selected_riders", None) or []
    for r in riders:
        if not isinstance(r, dict):
            continue
        code = str(r.get("rider_code") or "").strip().lower()
        name = str(r.get("name") or r.get("rider_name") or "").strip().lower()
        combined = f"{code} {name}".replace("_", " ").replace("-", " ")
        if "room rent" in combined and "waiver" in combined:
            return True
        if "no room rent" in combined:
            return True
    return False


def _exclusion_matches(excl_str: str, text: str) -> bool:
    cleaned = excl_str.strip()
    if not cleaned or not text:
        return False
    pattern = re.escape(cleaned)
    if re.match(r"^\w", cleaned):
        pattern = r"\b" + pattern
    if re.search(r"\w$", cleaned):
        pattern = pattern + r"\b"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def _stored_decimal(raw) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(str(raw))
    except Exception:
        return None


def _stored_int(raw) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        val = int(raw)
        return val if val >= 1 else None
    except Exception:
        return None


def evaluate_claim_rules(
    policy: InsPolicy,
    member: InsPolicyMember,
    *,
    diagnosis: str,
    procedure_category: str | None,
    is_ped_related: bool,
    is_specific_disease: bool,
    admission_date: date,
    discharge_date: date | None,
    room_rent_per_day: Decimal | None,
    claimed_amount: Decimal,
    icu_rent_per_day: Decimal | None = None,
    icu_days: int | None = None,
    is_accident: bool = False,
) -> dict:
    """Deterministic health insurance claim rule engine (no AI, exact Decimal math)."""
    claimed = _q2(Decimal(str(claimed_amount)))
    blocking_reasons: list[str] = []
    initial_wait_waived_for_accident = False

    if policy.status != "active" or policy.is_free_look_cancel:
        blocking_reasons.append(f"Policy is not active (status={policy.status}).")

    if not policy.start_date or not policy.end_date:
        blocking_reasons.append("Policy coverage period is not initialized.")
    else:
        if admission_date < policy.start_date or admission_date > policy.end_date:
            blocking_reasons.append(
                f"Admission date {admission_date.isoformat()} is outside policy period "
                f"({policy.start_date.isoformat()} to {policy.end_date.isoformat()})."
            )

        if discharge_date is not None and discharge_date < admission_date:
            blocking_reasons.append("Discharge date cannot be before admission date.")

        # Waiting periods (accident waives initial waiting period only; PED & specific disease still apply)
        days_since_start = (admission_date - policy.start_date).days
        if days_since_start < int(policy.initial_waiting_days or 0):
            if is_accident:
                initial_wait_waived_for_accident = True
            else:
                blocking_reasons.append(
                    f"Initial waiting period of {policy.initial_waiting_days} days not completed "
                    f"({days_since_start} days elapsed)."
                )

        if is_ped_related:
            ped_clear_date = _add_months(policy.start_date, int(policy.ped_waiting_months or 0))
            if admission_date < ped_clear_date:
                blocking_reasons.append(
                    f"Pre-existing disease (PED) waiting period of {policy.ped_waiting_months} months "
                    f"ends on {ped_clear_date.isoformat()}."
                )

        if is_specific_disease:
            spec_clear_date = _add_months(policy.start_date, int(policy.specific_disease_waiting_months or 0))
            if admission_date < spec_clear_date:
                blocking_reasons.append(
                    f"Specific disease waiting period of {policy.specific_disease_waiting_months} months "
                    f"ends on {spec_clear_date.isoformat()}."
                )

    # Exclusions check (whole-word, case-insensitive)
    diag_text = (diagnosis or "").strip()
    proc_text = (procedure_category or "").strip()
    proc_lower = proc_text.lower()
    matched_exclusions: list[str] = []
    for excl in policy.exclusions or []:
        excl_str = str(excl).strip()
        if not excl_str:
            continue
        if _exclusion_matches(excl_str, diag_text) or (proc_text and _exclusion_matches(excl_str, proc_text)):
            matched_exclusions.append(excl_str)
    if matched_exclusions:
        blocking_reasons.append(f"Claim matches policy exclusions: {', '.join(matched_exclusions)}.")

    # Remaining Sum Insured check
    rem_si = _q2(Decimal(str(policy.remaining_sum_insured)))
    if rem_si <= Decimal("0.00"):
        blocking_reasons.append("Remaining sum insured is exhausted (0.00).")

    # Room rent cap, waiver rider & missing-room-rent warning
    warnings: list[str] = []
    room_rent_waiver_applied = _has_room_rent_waiver_rider(policy)
    room_rent_missing_warning = False

    eligible_room_rent: Decimal | None = None
    if (
        not room_rent_waiver_applied
        and policy.room_rent_cap_percent is not None
        and Decimal(str(policy.room_rent_cap_percent)) > Decimal("0")
    ):
        eligible_room_rent = _q2(
            Decimal(str(policy.sum_insured)) * Decimal(str(policy.room_rent_cap_percent)) / Decimal("100")
        )
        if room_rent_per_day is None:
            room_rent_missing_warning = True
            warnings.append(
                "room_rent_per_day is not entered for a policy with a room rent cap. "
                "Verify the itemized hospital bill or raise a query before approving."
            )

    room_rent_deduction = Decimal("0.00")
    proportionate_ratio: Decimal | None = None
    after_room_rent = claimed

    if (
        not room_rent_waiver_applied
        and room_rent_per_day is not None
        and eligible_room_rent is not None
        and Decimal(str(room_rent_per_day)) > eligible_room_rent
        and Decimal(str(room_rent_per_day)) > Decimal("0")
    ):
        actual_rr = _q2(Decimal(str(room_rent_per_day)))
        if policy.proportionate_deduction:
            proportionate_ratio = (eligible_room_rent / actual_rr).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            after_room_rent = _q2(claimed * eligible_room_rent / actual_rr)
            room_rent_deduction = _q2(claimed - after_room_rent)
        else:
            stay_days = 1
            if discharge_date is not None and discharge_date >= admission_date:
                stay_days = max(1, (discharge_date - admission_date).days)
            excess_total = _q2((actual_rr - eligible_room_rent) * Decimal(stay_days))
            room_rent_deduction = min(claimed, excess_total)
            after_room_rent = _q2(claimed - room_rent_deduction)

    # ICU rent cap & missing-ICU warning (daily cap = sum_insured * icu_cap_percent / 100)
    eligible_icu_rent: Decimal | None = None
    icu_missing_warning = False
    icu_deduction = Decimal("0.00")
    icu_deduction_mode: str | None = None
    after_icu = after_room_rent

    if policy.icu_cap_percent is not None and Decimal(str(policy.icu_cap_percent)) > Decimal("0"):
        eligible_icu_rent = _q2(
            Decimal(str(policy.sum_insured)) * Decimal(str(policy.icu_cap_percent)) / Decimal("100")
        )
        if icu_rent_per_day is None:
            icu_missing_warning = True
            warnings.append(
                "icu_rent_per_day is not entered for a policy with an ICU cap. "
                "Verify the itemized hospital bill or raise a query before approving."
            )
        elif Decimal(str(icu_rent_per_day)) > eligible_icu_rent and Decimal(str(icu_rent_per_day)) > Decimal("0"):
            actual_icu = _q2(Decimal(str(icu_rent_per_day)))
            if icu_days is not None and int(icu_days) >= 1:
                excess_icu = _q2((actual_icu - eligible_icu_rent) * Decimal(int(icu_days)))
                icu_deduction = min(after_room_rent, excess_icu)
                after_icu = _q2(after_room_rent - icu_deduction)
                icu_deduction_mode = "excess_per_day"
            elif policy.proportionate_deduction:
                after_icu = _q2(after_room_rent * eligible_icu_rent / actual_icu)
                icu_deduction = _q2(after_room_rent - after_icu)
                icu_deduction_mode = "proportionate"
            else:
                excess_icu = _q2(actual_icu - eligible_icu_rent)
                icu_deduction = min(after_room_rent, excess_icu)
                after_icu = _q2(after_room_rent - icu_deduction)
                icu_deduction_mode = "excess_per_day"

    # Procedure sub-limits
    sub_limit_cap: Decimal | None = None
    sub_limit_deduction = Decimal("0.00")
    after_sub_limit = after_icu
    if proc_lower and isinstance(policy.sub_limits, dict):
        for k, v in policy.sub_limits.items():
            if str(k).strip().lower() == proc_lower and v is not None:
                sub_limit_cap = _q2(Decimal(str(v)))
                break
        if sub_limit_cap is not None and after_icu > sub_limit_cap:
            sub_limit_deduction = _q2(after_icu - sub_limit_cap)
            after_sub_limit = sub_limit_cap

    # Top-Up Deductible
    deductible_amt = _q2(Decimal(str(getattr(policy, "deductible_amount", 0) or 0)))
    deductible_deduction = Decimal("0.00")
    after_deductible = after_sub_limit
    if deductible_amt > Decimal("0.00"):
        deductible_deduction = min(after_sub_limit, deductible_amt)
        after_deductible = _q2(after_sub_limit - deductible_deduction)

    # Co-pay
    member_age = _calc_age(member.dob, admission_date)
    copay_pct = _q2(Decimal(str(policy.copay_percent or 0)))
    copay_applied = False
    copay_deduction = Decimal("0.00")
    after_copay = after_deductible
    if (
        after_deductible > Decimal("0.00")
        and copay_pct > Decimal("0.00")
        and (policy.copay_from_age is None or member_age >= int(policy.copay_from_age))
    ):
        copay_applied = True
        copay_deduction = _q2(after_deductible * copay_pct / Decimal("100"))
        after_copay = _q2(after_deductible - copay_deduction)

    # Remaining Sum Insured Cap
    si_cap_deduction = Decimal("0.00")
    recommended_payable = after_copay
    if recommended_payable > rem_si:
        si_cap_deduction = _q2(recommended_payable - rem_si)
        recommended_payable = max(Decimal("0.00"), rem_si)

    eligible = len(blocking_reasons) == 0
    if not eligible:
        recommended_payable = Decimal("0.00")

    breakdown = {
        "eligible": eligible,
        "blocking_reasons": blocking_reasons,
        "warnings": warnings,
        "room_rent_waiver_applied": room_rent_waiver_applied,
        "room_rent_missing_warning": room_rent_missing_warning,
        "claimed_amount": str(claimed),
        "eligible_room_rent_per_day": str(eligible_room_rent) if eligible_room_rent is not None else None,
        "actual_room_rent_per_day": str(_q2(Decimal(str(room_rent_per_day)))) if room_rent_per_day is not None else None,
        "proportionate_deduction_applied": bool(
            room_rent_deduction > Decimal("0.00") and policy.proportionate_deduction
        ),
        "proportionate_ratio": str(proportionate_ratio) if proportionate_ratio is not None else None,
        "is_accident": bool(is_accident),
        "initial_waiting_waived_for_accident": initial_wait_waived_for_accident,
        "room_rent_deduction": str(room_rent_deduction),
        "after_room_rent": str(after_room_rent),
        "icu_missing_warning": icu_missing_warning,
        "eligible_icu_rent_per_day": str(eligible_icu_rent) if eligible_icu_rent is not None else None,
        "actual_icu_rent_per_day": str(_q2(Decimal(str(icu_rent_per_day)))) if icu_rent_per_day is not None else None,
        "icu_days": int(icu_days) if icu_days is not None else None,
        "icu_deduction_mode": icu_deduction_mode,
        "icu_deduction": str(icu_deduction),
        "after_icu": str(after_icu),
        "sub_limit_cap": str(sub_limit_cap) if sub_limit_cap is not None else None,
        "sub_limit_deduction": str(sub_limit_deduction),
        "after_sub_limit": str(after_sub_limit),
        "deductible_amount": str(deductible_amt),
        "deductible_deduction": str(deductible_deduction),
        "after_deductible": str(after_deductible),
        "member_age_at_admission": member_age,
        "copay_percent": str(copay_pct),
        "copay_applied": copay_applied,
        "copay_deduction": str(copay_deduction),
        "after_copay": str(after_copay),
        "remaining_sum_insured": str(rem_si),
        "sum_insured_cap_deduction": str(si_cap_deduction),
        "recommended_payable": str(recommended_payable),
    }

    return {
        "eligible": eligible,
        "blocking_reasons": blocking_reasons,
        "claimed_amount": claimed,
        "eligible_room_rent_per_day": eligible_room_rent,
        "recommended_payable": recommended_payable,
        "breakdown": breakdown,
    }


def preview_claim_rules(
    db: Session,
    tenant_id: UUID,
    payload: ClaimRulePreviewRequest,
) -> dict:
    policy = _get_active_policy(db, tenant_id, payload.policy_id)
    member = _get_policy_member(db, tenant_id, policy.id, payload.policy_member_id)
    return evaluate_claim_rules(
        policy,
        member,
        diagnosis=payload.diagnosis,
        procedure_category=payload.procedure_category,
        is_ped_related=payload.is_ped_related,
        is_specific_disease=payload.is_specific_disease,
        admission_date=payload.admission_date,
        discharge_date=payload.discharge_date,
        room_rent_per_day=payload.room_rent_per_day,
        claimed_amount=payload.claimed_amount,
        icu_rent_per_day=payload.icu_rent_per_day,
        icu_days=payload.icu_days,
        is_accident=payload.is_accident,
    )


def list_claims(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    claim_type: str | None = None,
    policy_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsClaim).filter(InsClaim.tenant_id == tenant_id, InsClaim.deleted_at.is_(None))
    if status_filter:
        q = q.filter(InsClaim.status == status_filter)
    if claim_type:
        q = q.filter(InsClaim.claim_type == claim_type)
    if policy_id:
        q = q.filter(InsClaim.policy_id == policy_id)
    q = q.order_by(InsClaim.created_at.desc())
    return _paginate(q, page, page_size)


def get_claim_detail(db: Session, tenant_id: UUID, claim_id: UUID) -> InsClaim:
    return _get_claim(db, tenant_id, claim_id)


def get_claim_timeline(db: Session, tenant_id: UUID, claim_id: UUID) -> list[InsClaimStatusHistory]:
    _get_claim(db, tenant_id, claim_id)
    return (
        db.query(InsClaimStatusHistory)
        .filter(
            InsClaimStatusHistory.tenant_id == tenant_id,
            InsClaimStatusHistory.claim_id == claim_id,
            InsClaimStatusHistory.deleted_at.is_(None),
        )
        .order_by(InsClaimStatusHistory.created_at.asc())
        .all()
    )


def submit_cashless_preauth(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payload: CashlessPreauthCreate,
) -> InsClaim:
    policy = _get_active_policy(db, tenant_id, payload.policy_id)
    if policy.status != "active" or policy.is_free_look_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Claims can only be filed against an active policy (current status: {policy.status}).",
        )
    member = _get_policy_member(db, tenant_id, policy.id, payload.policy_member_id)

    hospital = (
        db.query(InsHospitalNetwork)
        .filter(
            InsHospitalNetwork.id == payload.hospital_id,
            InsHospitalNetwork.tenant_id == tenant_id,
            InsHospitalNetwork.deleted_at.is_(None),
        )
        .first()
    )
    if not hospital or not hospital.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active network hospital not found.")
    if not hospital.is_cashless:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected hospital does not support cashless claims.",
        )

    preauth_amt = _q2(payload.preauth_amount)
    eval_res = evaluate_claim_rules(
        policy,
        member,
        diagnosis=payload.diagnosis,
        procedure_category=payload.procedure_category,
        is_ped_related=payload.is_ped_related,
        is_specific_disease=payload.is_specific_disease,
        admission_date=payload.admission_date,
        discharge_date=None,
        room_rent_per_day=payload.room_rent_per_day,
        claimed_amount=preauth_amt,
        icu_rent_per_day=payload.icu_rent_per_day,
        icu_days=payload.icu_days,
        is_accident=payload.is_accident,
    )
    breakdown = dict(eval_res["breakdown"])
    breakdown["stage"] = "preauth_requested"

    claim = InsClaim(
        tenant_id=tenant_id,
        claim_number=_generate_claim_number("cashless", payload.admission_date),
        policy_id=policy.id,
        policy_member_id=member.id,
        hospital_id=hospital.id,
        claim_type="cashless",
        diagnosis=payload.diagnosis,
        procedure_category=payload.procedure_category,
        is_ped_related=payload.is_ped_related,
        is_specific_disease=payload.is_specific_disease,
        admission_date=payload.admission_date,
        discharge_date=None,
        room_rent_per_day=payload.room_rent_per_day,
        eligible_room_rent_per_day=eval_res["eligible_room_rent_per_day"],
        preauth_amount=preauth_amt,
        claimed_amount=preauth_amt,
        approved_amount=None,
        settled_amount=None,
        breakdown_json=breakdown,
        documents=payload.documents,
        status="submitted",
    )
    db.add(claim)
    db.flush()

    _record_timeline(
        db,
        tenant_id,
        claim.id,
        None,
        "submitted",
        user_id,
        f"Cashless pre-auth requested for {preauth_amt}.",
    )

    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="CREATE",
        module="ins_claims",
        record_id=str(claim.id),
        after_data={
            "claim_number": claim.claim_number,
            "policy_id": str(policy.id),
            "claim_type": "cashless",
            "status": "submitted",
            "preauth_amount": str(preauth_amt),
        },
    )
    db.commit()
    db.refresh(claim)
    return claim


def decide_cashless_preauth(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: PreauthDecisionRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.claim_type != "cashless":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pre-auth decision applies only to cashless claims.")
    if claim.status not in ("submitted", "under_review"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pre-auth cannot be decided from status '{claim.status}'.",
        )

    old_status = claim.status
    breakdown = dict(claim.breakdown_json or {})

    if payload.decision == "approve":
        policy = _get_active_policy(db, tenant_id, claim.policy_id)
        if not breakdown.get("eligible", False):
            reasons = "; ".join(breakdown.get("blocking_reasons") or ["Claim failed eligibility rules."])
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve pre-auth because rule engine flagged blocking rules: {reasons}",
            )
        rec_amt = Decimal(str(breakdown.get("recommended_payable", "0.00")))
        appr = _q2(payload.approved_amount) if payload.approved_amount is not None else rec_amt
        if appr <= Decimal("0.00"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Approved pre-auth amount must be > 0.")
        if appr > policy.remaining_sum_insured:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Approved pre-auth amount exceeds remaining sum insured.",
            )
        claim.approved_amount = appr
        claim.status = "preauth_approved"
        breakdown["stage"] = "preauth_approved"
        note = payload.note or f"Cashless pre-auth approved for {appr}."
    else:
        if not payload.rejection_reason:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="rejection_reason is required when denying pre-auth.")
        claim.approved_amount = Decimal("0.00")
        claim.rejection_reason = payload.rejection_reason
        claim.status = "rejected"
        breakdown["stage"] = "preauth_denied"
        note = payload.note or f"Cashless pre-auth denied: {payload.rejection_reason}"

    claim.breakdown_json = breakdown
    _record_timeline(db, tenant_id, claim.id, old_status, claim.status, user_id, note)
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status},
        after_data={"status": claim.status, "approved_amount": str(claim.approved_amount)},
    )
    db.commit()
    db.refresh(claim)

    if claim.status == "preauth_approved":
        from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

        policy_obj = (
            db.query(InsPolicy)
            .filter(InsPolicy.id == claim.policy_id, InsPolicy.tenant_id == tenant_id)
            .first()
        )
        if policy_obj:
            recipient = get_customer_email(db, tenant_id, policy_obj.customer_id)
            if recipient:
                send_insurance_email_alert(
                    recipient,
                    f"Cashless Pre-Authorization Approved: {claim.claim_number}",
                    (
                        f"Dear Customer,\n\n"
                        f"Your cashless pre-authorization for claim {claim.claim_number} "
                        f"under policy {policy_obj.policy_number} has been approved.\n"
                        f"Approved Pre-Auth Amount: INR {claim.approved_amount}\n\n"
                        f"You can download the Pre-Authorization Letter from the Customer Portal.\n"
                    ),
                )
    return claim


def submit_cashless_final_bill(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: CashlessFinalBillRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.claim_type != "cashless":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Final bill submission applies only to cashless claims.")
    if claim.status != "preauth_approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Final bill requires 'preauth_approved' status (current: {claim.status}).",
        )
    if payload.discharge_date < claim.admission_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="discharge_date cannot be before admission_date.")

    policy = _get_active_policy(db, tenant_id, claim.policy_id)
    member = _get_policy_member(db, tenant_id, policy.id, claim.policy_member_id)

    final_claimed = _q2(payload.claimed_amount)
    room_rent = payload.room_rent_per_day if payload.room_rent_per_day is not None else claim.room_rent_per_day

    prev_bd = claim.breakdown_json if isinstance(claim.breakdown_json, dict) else {}
    icu_rent = payload.icu_rent_per_day if payload.icu_rent_per_day is not None else _stored_decimal(prev_bd.get("actual_icu_rent_per_day"))
    icu_d = payload.icu_days if payload.icu_days is not None else _stored_int(prev_bd.get("icu_days"))
    is_acc = payload.is_accident if payload.is_accident is not None else bool(prev_bd.get("is_accident", False))

    eval_res = evaluate_claim_rules(
        policy,
        member,
        diagnosis=claim.diagnosis,
        procedure_category=claim.procedure_category,
        is_ped_related=claim.is_ped_related,
        is_specific_disease=claim.is_specific_disease,
        admission_date=claim.admission_date,
        discharge_date=payload.discharge_date,
        room_rent_per_day=room_rent,
        claimed_amount=final_claimed,
        icu_rent_per_day=icu_rent,
        icu_days=icu_d,
        is_accident=is_acc,
    )
    breakdown = dict(eval_res["breakdown"])
    breakdown["stage"] = "final_bill_submitted"

    old_status = claim.status
    claim.discharge_date = payload.discharge_date
    claim.room_rent_per_day = room_rent
    claim.eligible_room_rent_per_day = eval_res["eligible_room_rent_per_day"]
    claim.claimed_amount = final_claimed
    if payload.documents:
        claim.documents = list(claim.documents or []) + list(payload.documents)
    claim.breakdown_json = breakdown
    claim.status = "under_review"

    _record_timeline(
        db,
        tenant_id,
        claim.id,
        old_status,
        "under_review",
        user_id,
        payload.note or f"Final hospital bill submitted for {final_claimed}.",
    )
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status},
        after_data={"status": "under_review", "claimed_amount": str(final_claimed)},
    )
    db.commit()
    db.refresh(claim)
    return claim


def submit_reimbursement_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payload: ReimbursementClaimCreate,
) -> InsClaim:
    policy = _get_active_policy(db, tenant_id, payload.policy_id)
    if policy.status != "active" or policy.is_free_look_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Claims can only be filed against an active policy (current status: {policy.status}).",
        )
    member = _get_policy_member(db, tenant_id, policy.id, payload.policy_member_id)

    if payload.hospital_id is not None:
        hospital = (
            db.query(InsHospitalNetwork)
            .filter(
                InsHospitalNetwork.id == payload.hospital_id,
                InsHospitalNetwork.tenant_id == tenant_id,
                InsHospitalNetwork.deleted_at.is_(None),
            )
            .first()
        )
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found.")

    if payload.discharge_date is not None and payload.discharge_date < payload.admission_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="discharge_date cannot be before admission_date.")

    claimed = _q2(payload.claimed_amount)
    eval_res = evaluate_claim_rules(
        policy,
        member,
        diagnosis=payload.diagnosis,
        procedure_category=payload.procedure_category,
        is_ped_related=payload.is_ped_related,
        is_specific_disease=payload.is_specific_disease,
        admission_date=payload.admission_date,
        discharge_date=payload.discharge_date,
        room_rent_per_day=payload.room_rent_per_day,
        claimed_amount=claimed,
        icu_rent_per_day=payload.icu_rent_per_day,
        icu_days=payload.icu_days,
        is_accident=payload.is_accident,
    )
    breakdown = dict(eval_res["breakdown"])
    breakdown["stage"] = "reimbursement_submitted"

    claim = InsClaim(
        tenant_id=tenant_id,
        claim_number=_generate_claim_number("reimbursement", payload.admission_date),
        policy_id=policy.id,
        policy_member_id=member.id,
        hospital_id=payload.hospital_id,
        claim_type="reimbursement",
        diagnosis=payload.diagnosis,
        procedure_category=payload.procedure_category,
        is_ped_related=payload.is_ped_related,
        is_specific_disease=payload.is_specific_disease,
        admission_date=payload.admission_date,
        discharge_date=payload.discharge_date,
        room_rent_per_day=payload.room_rent_per_day,
        eligible_room_rent_per_day=eval_res["eligible_room_rent_per_day"],
        preauth_amount=None,
        claimed_amount=claimed,
        approved_amount=None,
        settled_amount=None,
        breakdown_json=breakdown,
        documents=payload.documents,
        status="submitted",
    )
    db.add(claim)
    db.flush()

    _record_timeline(
        db,
        tenant_id,
        claim.id,
        None,
        "submitted",
        user_id,
        f"Reimbursement claim submitted for {claimed}.",
    )
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="CREATE",
        module="ins_claims",
        record_id=str(claim.id),
        after_data={
            "claim_number": claim.claim_number,
            "policy_id": str(policy.id),
            "claim_type": "reimbursement",
            "status": "submitted",
            "claimed_amount": str(claimed),
        },
    )
    db.commit()
    db.refresh(claim)
    return claim


def raise_claim_query(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: ClaimQueryRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status not in ("submitted", "under_review"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Query cannot be raised from status '{claim.status}'.",
        )
    old_status = claim.status
    claim.query_message = payload.query_message
    claim.status = "query_raised"
    _record_timeline(db, tenant_id, claim.id, old_status, "query_raised", user_id, payload.query_message)
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status},
        after_data={"status": "query_raised"},
    )
    db.commit()
    db.refresh(claim)

    from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

    policy_obj = (
        db.query(InsPolicy)
        .filter(InsPolicy.id == claim.policy_id, InsPolicy.tenant_id == tenant_id)
        .first()
    )
    if policy_obj:
        recipient = get_customer_email(db, tenant_id, policy_obj.customer_id)
        if recipient:
            send_insurance_email_alert(
                recipient,
                f"Action Required on Claim: {claim.claim_number}",
                (
                    f"Dear Customer,\n\n"
                    f"Additional information or supporting documents have been requested for claim "
                    f"{claim.claim_number} under policy {policy_obj.policy_number}.\n"
                    f"Please log in to the Customer Portal to view the query and submit your response.\n"
                ),
            )
    return claim


def resubmit_queried_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: ClaimResubmitRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "query_raised":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only claims in 'query_raised' status can be resubmitted (current: {claim.status}).",
        )

    policy = _get_active_policy(db, tenant_id, claim.policy_id)
    member = _get_policy_member(db, tenant_id, policy.id, claim.policy_member_id)

    if payload.claimed_amount is not None:
        claim.claimed_amount = _q2(payload.claimed_amount)
    if payload.discharge_date is not None:
        if payload.discharge_date < claim.admission_date:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="discharge_date cannot be before admission_date.")
        claim.discharge_date = payload.discharge_date
    if payload.room_rent_per_day is not None:
        claim.room_rent_per_day = payload.room_rent_per_day
    if payload.documents:
        claim.documents = list(claim.documents or []) + list(payload.documents)

    prev_bd = claim.breakdown_json if isinstance(claim.breakdown_json, dict) else {}
    icu_rent = payload.icu_rent_per_day if payload.icu_rent_per_day is not None else _stored_decimal(prev_bd.get("actual_icu_rent_per_day"))
    icu_d = payload.icu_days if payload.icu_days is not None else _stored_int(prev_bd.get("icu_days"))
    is_acc = payload.is_accident if payload.is_accident is not None else bool(prev_bd.get("is_accident", False))

    eval_res = evaluate_claim_rules(
        policy,
        member,
        diagnosis=claim.diagnosis,
        procedure_category=claim.procedure_category,
        is_ped_related=claim.is_ped_related,
        is_specific_disease=claim.is_specific_disease,
        admission_date=claim.admission_date,
        discharge_date=claim.discharge_date,
        room_rent_per_day=claim.room_rent_per_day,
        claimed_amount=claim.claimed_amount,
        icu_rent_per_day=icu_rent,
        icu_days=icu_d,
        is_accident=is_acc,
    )
    breakdown = dict(eval_res["breakdown"])
    breakdown["stage"] = "resubmitted"
    claim.eligible_room_rent_per_day = eval_res["eligible_room_rent_per_day"]
    claim.breakdown_json = breakdown
    old_status = claim.status
    claim.status = "under_review"

    _record_timeline(
        db,
        tenant_id,
        claim.id,
        old_status,
        "under_review",
        user_id,
        payload.note or "Claim resubmitted with updated details/documents.",
    )
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status},
        after_data={"status": "under_review", "claimed_amount": str(claim.claimed_amount)},
    )
    db.commit()
    db.refresh(claim)
    return claim


def adjudicate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: ClaimAdjudicateRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status not in ("submitted", "under_review", "preauth_approved"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Claim cannot be adjudicated from status '{claim.status}'.",
        )

    policy = _get_active_policy(db, tenant_id, claim.policy_id)
    member = _get_policy_member(db, tenant_id, policy.id, claim.policy_member_id)

    prev_bd = claim.breakdown_json if isinstance(claim.breakdown_json, dict) else {}
    eval_res = evaluate_claim_rules(
        policy,
        member,
        diagnosis=claim.diagnosis,
        procedure_category=claim.procedure_category,
        is_ped_related=claim.is_ped_related,
        is_specific_disease=claim.is_specific_disease,
        admission_date=claim.admission_date,
        discharge_date=claim.discharge_date,
        room_rent_per_day=claim.room_rent_per_day,
        claimed_amount=claim.claimed_amount,
        icu_rent_per_day=_stored_decimal(prev_bd.get("actual_icu_rent_per_day")),
        icu_days=_stored_int(prev_bd.get("icu_days")),
        is_accident=bool(prev_bd.get("is_accident", False)),
    )
    breakdown = dict(eval_res["breakdown"])
    old_status = claim.status

    if payload.decision == "reject":
        if not payload.rejection_reason:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="rejection_reason is required when rejecting a claim.")
        claim.approved_amount = Decimal("0.00")
        claim.rejection_reason = payload.rejection_reason
        claim.status = "rejected"
        breakdown["stage"] = "rejected"
        breakdown["is_partial"] = False
        note = payload.note or f"Claim rejected: {payload.rejection_reason}"
    else:
        if not eval_res["eligible"]:
            reasons = "; ".join(eval_res["blocking_reasons"])
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve claim because rule engine flagged blocking rules: {reasons}",
            )
        rec = eval_res["recommended_payable"]
        appr = _q2(payload.approved_amount) if payload.approved_amount is not None else rec
        if appr <= Decimal("0.00"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approved_amount must be greater than 0.")
        if appr > claim.claimed_amount:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approved_amount cannot exceed claimed_amount.")
        if appr > policy.remaining_sum_insured:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="approved_amount cannot exceed policy remaining_sum_insured.",
            )
        if payload.decision == "partial_approve" and appr >= claim.claimed_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="partial_approve requires approved_amount < claimed_amount.",
            )

        is_partial = (payload.decision == "partial_approve") or (appr < claim.claimed_amount)
        claim.approved_amount = appr
        claim.status = "approved"
        breakdown["stage"] = "approved"
        breakdown["is_partial"] = is_partial
        note = payload.note or (
            f"Claim partially approved for {appr} (claimed {claim.claimed_amount})."
            if is_partial
            else f"Claim approved for {appr}."
        )

    claim.eligible_room_rent_per_day = eval_res["eligible_room_rent_per_day"]
    claim.breakdown_json = breakdown

    _record_timeline(db, tenant_id, claim.id, old_status, claim.status, user_id, note)
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status},
        after_data={"status": claim.status, "approved_amount": str(claim.approved_amount)},
    )
    db.commit()
    db.refresh(claim)

    if claim.status == "preauth_approved":
        from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

        policy_obj = (
            db.query(InsPolicy)
            .filter(InsPolicy.id == claim.policy_id, InsPolicy.tenant_id == tenant_id)
            .first()
        )
        if policy_obj:
            recipient = get_customer_email(db, tenant_id, policy_obj.customer_id)
            if recipient:
                send_insurance_email_alert(
                    recipient,
                    f"Cashless Pre-Authorization Approved: {claim.claim_number}",
                    (
                        f"Dear Customer,\n\n"
                        f"Your cashless pre-authorization for claim {claim.claim_number} "
                        f"under policy {policy_obj.policy_number} has been approved.\n"
                        f"Approved Pre-Auth Amount: INR {claim.approved_amount}\n\n"
                        f"You can download the Pre-Authorization Letter from the Customer Portal.\n"
                    ),
                )
    return claim


def settle_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: ClaimSettleRequest,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'approved' claims can be settled (current status: {claim.status}).",
        )
    if claim.approved_amount is None or claim.approved_amount <= Decimal("0.00"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Claim has no positive approved_amount.")

    policy = _get_active_policy(db, tenant_id, claim.policy_id)
    settled = _q2(payload.settled_amount) if payload.settled_amount is not None else _q2(claim.approved_amount)
    if settled <= Decimal("0.00") or settled > claim.approved_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="settled_amount must be > 0 and <= approved_amount.",
        )
    if settled > policy.remaining_sum_insured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="settled_amount exceeds policy remaining_sum_insured.",
        )

    old_status = claim.status
    old_rem_si = _q2(Decimal(str(policy.remaining_sum_insured)))
    new_rem_si = _q2(old_rem_si - settled)

    policy.remaining_sum_insured = new_rem_si
    claim.settled_amount = settled
    claim.settlement_reference = payload.settlement_reference
    claim.status = "settled"

    breakdown = dict(claim.breakdown_json or {})
    breakdown["stage"] = "settled"
    breakdown["settled_amount"] = str(settled)
    breakdown["remaining_sum_insured_after_settlement"] = str(new_rem_si)
    claim.breakdown_json = breakdown

    _record_timeline(
        db,
        tenant_id,
        claim.id,
        old_status,
        "settled",
        user_id,
        payload.note or f"Claim settled for {settled} (ref: {payload.settlement_reference}).",
    )
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        before_data={"status": old_status, "remaining_sum_insured": str(old_rem_si)},
        after_data={
            "status": "settled",
            "settled_amount": str(settled),
            "settlement_reference": payload.settlement_reference,
            "remaining_sum_insured": str(new_rem_si),
        },
    )
    db.commit()
    db.refresh(claim)

    from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

    recipient = get_customer_email(db, tenant_id, policy.customer_id)
    if recipient:
        send_insurance_email_alert(
            recipient,
            f"Claim Settled: {claim.claim_number}",
            (
                f"Dear Customer,\n\n"
                f"Your claim {claim.claim_number} under policy {policy.policy_number} has been settled.\n"
                f"Settled Amount: INR {claim.settled_amount}\n"
                f"Settlement Reference: {claim.settlement_reference or 'N/A'}\n\n"
                f"You can download the Claim Settlement Letter from the Customer Portal.\n"
            ),
        )
    return claim


def get_claim_for_upload(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if customer_id is not None:
        policy = (
            db.query(InsPolicy)
            .filter(
                InsPolicy.id == claim.policy_id,
                InsPolicy.tenant_id == tenant_id,
                InsPolicy.customer_id == customer_id,
            )
            .first()
        )
        if not policy:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found.")
    if claim.status in ("rejected", "settled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot attach documents to a '{claim.status}' claim.",
        )
    return claim


def add_claim_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    claim_id: UUID,
    *,
    doc_type: str,
    file_name: str,
    url: str,
    notes: str | None = None,
    customer_id: UUID | None = None,
) -> InsClaim:
    claim = get_claim_for_upload(db, tenant_id, claim_id, customer_id=customer_id)
    docs = list(claim.documents or [])
    docs.append(
        {
            "id": str(uuid.uuid4()),
            "doc_type": doc_type,
            "file_name": file_name,
            "url": url,
            "notes": notes,
            "uploaded_at": utcnow_naive().isoformat(),
            "verification_status": "pending",
            "verified_by_user_id": None,
            "verified_at": None,
            "rejection_reason": None,
            "ocr_status": "not_run",
            "ocr_summary": None,
        }
    )
    claim.documents = docs
    claim.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        description=f"Uploaded document ({doc_type}) on claim.",
    )
    db.commit()
    db.refresh(claim)
    return claim


def verify_claim_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    doc_id: str,
    *,
    decision: str,
    rejection_reason: str | None = None,
    ocr_summary: dict | None = None,
) -> InsClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if decision == "rejected" and not (rejection_reason and rejection_reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rejection_reason is required when rejecting a claim document.",
        )

    docs = [dict(d) if isinstance(d, dict) else d for d in (claim.documents or [])]
    target_idx = None
    for idx, d in enumerate(docs):
        if isinstance(d, dict) and d.get("id") and str(d.get("id")) == str(doc_id):
            target_idx = idx
            break
    if target_idx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim document not found.")

    doc = dict(docs[target_idx])
    doc["verification_status"] = decision
    doc["verified_by_user_id"] = str(user_id)
    doc["verified_at"] = utcnow_naive().isoformat()
    doc["rejection_reason"] = rejection_reason.strip() if (decision == "rejected" and rejection_reason) else None
    if ocr_summary is not None:
        doc["ocr_summary"] = ocr_summary
        doc["ocr_status"] = "completed"
    else:
        doc.setdefault("ocr_status", "not_run")
        doc.setdefault("ocr_summary", None)
    docs[target_idx] = doc
    claim.documents = docs
    claim.updated_at = utcnow_naive()

    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_claims",
        record_id=str(claim.id),
        description=f"Document {doc_id} verification status set to '{decision}' on claim {claim.claim_number}.",
    )
    db.commit()
    db.refresh(claim)
    return claim


def get_claim_letter_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    """Generate Claim Pre-Authorization or Settlement Letter PDF bytes."""
    from app.models.insurance import InsInsurerProfile
    from app.services.insurance_pdf_service import generate_claim_letter_pdf

    claim = _get_claim(db, tenant_id, claim_id)
    policy_q = db.query(InsPolicy).filter(
        InsPolicy.id == claim.policy_id,
        InsPolicy.tenant_id == tenant_id,
    )
    if customer_id is not None:
        policy_q = policy_q.filter(InsPolicy.customer_id == customer_id)
    policy = policy_q.first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found.")

    if claim.status not in ("preauth_approved", "approved", "settled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Claim letter is available only for preauth_approved, approved, or settled claims (current status: '{claim.status}').",
        )

    member = (
        db.query(InsPolicyMember)
        .filter(
            InsPolicyMember.id == claim.policy_member_id,
            InsPolicyMember.tenant_id == tenant_id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Covered member not found.")

    hospital = None
    if claim.hospital_id:
        hospital = (
            db.query(InsHospitalNetwork)
            .filter(
                InsHospitalNetwork.id == claim.hospital_id,
                InsHospitalNetwork.tenant_id == tenant_id,
            )
            .first()
        )
    insurer_profile = (
        db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    )

    safe_num = (claim.claim_number or str(claim.id)).replace(" ", "_")
    kind_suffix = "preauth_letter" if claim.status == "preauth_approved" else "settlement_letter"
    return (
        generate_claim_letter_pdf(claim, policy, member, hospital, insurer_profile),
        f"{safe_num}_{kind_suffix}.pdf",
    )


# ─── Cashless Pre-Auth Enhancements ─────────────────────────────────────────
def submit_preauth_enhancement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    *,
    additional_requested_amount: Decimal,
    medical_justification: str,
):
    from app.models.insurance import InsPreauthEnhancement

    claim = _get_claim(db, tenant_id, claim_id)
    if claim.claim_type != "cashless":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pre-auth enhancement applies only to cashless claims.",
        )
    if claim.status != "preauth_approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pre-auth enhancement requires 'preauth_approved' status (current: '{claim.status}').",
        )
    add_req = _q2(Decimal(str(additional_requested_amount)))
    if add_req <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="additional_requested_amount must be greater than 0.",
        )
    justif = (medical_justification or "").strip()
    if not justif:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="medical_justification is required.",
        )

    prev_approved = _q2(Decimal(str(claim.approved_amount or 0)))
    enh = InsPreauthEnhancement(
        tenant_id=tenant_id,
        claim_id=claim.id,
        previous_approved_amount=prev_approved,
        additional_requested_amount=add_req,
        medical_justification=justif,
        status="submitted",
    )
    db.add(enh)
    db.flush()
    _record_timeline(
        db,
        tenant_id,
        claim.id,
        claim.status,
        claim.status,
        user_id,
        f"Pre-auth enhancement requested for {add_req} (previous approved: {prev_approved}).",
    )
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="CREATE",
        module="ins_preauth_enhancements",
        record_id=str(enh.id),
        before_data=None,
        after_data={
            "claim_id": str(claim.id),
            "previous_approved_amount": str(prev_approved),
            "additional_requested_amount": str(add_req),
            "status": "submitted",
        },
    )
    db.commit()
    db.refresh(enh)
    return enh


def list_preauth_enhancements(db: Session, tenant_id: UUID, claim_id: UUID) -> list:
    from app.models.insurance import InsPreauthEnhancement

    _get_claim(db, tenant_id, claim_id)
    return (
        db.query(InsPreauthEnhancement)
        .filter(
            InsPreauthEnhancement.tenant_id == tenant_id,
            InsPreauthEnhancement.claim_id == claim_id,
            InsPreauthEnhancement.deleted_at.is_(None),
        )
        .order_by(InsPreauthEnhancement.created_at.desc())
        .all()
    )


def decide_preauth_enhancement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    enhancement_id: UUID,
    *,
    decision: str,
    approved_additional_amount: Decimal | None = None,
    decision_reason: str | None = None,
):
    from app.models.insurance import InsPreauthEnhancement

    claim = _get_claim(db, tenant_id, claim_id)
    enh = (
        db.query(InsPreauthEnhancement)
        .filter(
            InsPreauthEnhancement.id == enhancement_id,
            InsPreauthEnhancement.claim_id == claim.id,
            InsPreauthEnhancement.tenant_id == tenant_id,
            InsPreauthEnhancement.deleted_at.is_(None),
        )
        .first()
    )
    if not enh:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pre-auth enhancement not found.")
    if enh.status != "submitted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Enhancement is already decided ('{enh.status}').",
        )
    if decision not in ("approved", "partially_approved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="decision must be 'approved', 'partially_approved', or 'rejected'.",
        )

    now = utcnow_naive()
    reason_clean = (decision_reason or "").strip() or None
    prev_approved = _q2(Decimal(str(claim.approved_amount or 0)))

    if decision == "rejected":
        if not reason_clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="decision_reason is required when rejecting an enhancement.",
            )
        enh.status = "rejected"
        enh.approved_additional_amount = Decimal("0.00")
        enh.decision_reason = reason_clean
        note = f"Pre-auth enhancement rejected: {reason_clean}"
    else:
        policy = _get_active_policy(db, tenant_id, claim.policy_id)
        req_amt = _q2(Decimal(str(enh.additional_requested_amount)))
        if decision == "approved":
            add_appr = _q2(Decimal(str(approved_additional_amount))) if approved_additional_amount is not None else req_amt
        else:
            if approved_additional_amount is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="approved_additional_amount is required for partially_approved.",
                )
            add_appr = _q2(Decimal(str(approved_additional_amount)))
        if add_appr <= Decimal("0.00") or add_appr > req_amt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"approved_additional_amount must be > 0 and <= {req_amt}.",
            )
        rem_si = _q2(Decimal(str(policy.remaining_sum_insured)))
        if _q2(prev_approved + add_appr) > rem_si:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Enhanced pre-auth total ({_q2(prev_approved + add_appr)}) "
                    f"exceeds remaining sum insured ({rem_si})."
                ),
            )
        enh.status = decision
        enh.approved_additional_amount = add_appr
        enh.decision_reason = reason_clean
        claim.approved_amount = _q2(prev_approved + add_appr)
        breakdown = dict(claim.breakdown_json or {})
        breakdown["last_enhancement_approved"] = str(add_appr)
        claim.breakdown_json = breakdown
        note = f"Pre-auth enhancement {decision}: +{add_appr} (new total: {claim.approved_amount})."

    enh.decided_by_user_id = user_id
    enh.decided_at = now
    enh.updated_at = now
    claim.updated_at = now
    _record_timeline(db, tenant_id, claim.id, claim.status, claim.status, user_id, note)
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="UPDATE",
        module="ins_preauth_enhancements",
        record_id=str(enh.id),
        before_data={"status": "submitted", "claim_approved_amount": str(prev_approved)},
        after_data={
            "status": enh.status,
            "approved_additional_amount": str(enh.approved_additional_amount),
            "claim_approved_amount": str(claim.approved_amount),
        },
    )
    db.commit()
    db.refresh(enh)
    return enh
