from __future__ import annotations

from datetime import date
import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import (
    InsCustomer,
    InsHospitalNetwork,
    InsMember,
    InsMemberCondition,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
)
from app.schemas.insurance_crm import InsMemberCreate
from app.schemas.insurance_day2 import (
    PortalInsConditionCreate,
    PortalInsMemberCreate,
    PortalInsRequirementCreate,
)
from app.services import insurance_crm_service as crm_svc
from app.services.audit_service import log_audit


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


def get_portal_ins_customer(db: Session, tenant_id: UUID, contact_id: UUID | None) -> InsCustomer:
    if not contact_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Portal account is not linked to an insurance customer profile.",
        )
    customer = (
        db.query(InsCustomer)
        .filter(InsCustomer.tenant_id == tenant_id, InsCustomer.contact_id == contact_id)
        .first()
    )
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No insurance customer profile is linked to this portal account.",
        )
    return customer


def create_portal_requirement(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    payload: PortalInsRequirementCreate,
) -> InsPlanRequirement:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    deduped_ids = list(dict.fromkeys(payload.member_ids))
    if deduped_ids:
        members = (
            db.query(InsMember)
            .filter(
                InsMember.tenant_id == tenant_id,
                InsMember.customer_id == customer.id,
                InsMember.id.in_(deduped_ids),
            )
            .all()
        )
        found = {m.id for m in members}
        missing = [str(mid) for mid in deduped_ids if mid not in found]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more insured members were not found.",
            )

    req = InsPlanRequirement(
        tenant_id=tenant_id,
        contact_id=customer.contact_id,
        customer_id=customer.id,
        deal_id=customer.deal_id,
        portal_user_id=portal_user_id,
        plan_type=payload.plan_type,
        sum_insured_wanted=payload.sum_insured_wanted,
        tenure_years=payload.tenure_years,
        city_tier=payload.city_tier,
        budget_max=payload.budget_max,
        member_ids=[str(mid) for mid in deduped_ids],
        notes=payload.notes,
        status="submitted",
    )
    db.add(req)
    db.flush()
    log_audit(
        db,
        tenant_id,
        None,
        "CREATE",
        "ins_plan_requirements",
        req.id,
        f"Portal user {portal_user_id} submitted insurance requirement ({req.plan_type}, si={req.sum_insured_wanted}).",
    )
    db.commit()
    db.refresh(req)
    return req


def list_portal_requirements(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    query = (
        db.query(InsPlanRequirement)
        .filter(
            InsPlanRequirement.tenant_id == tenant_id,
            InsPlanRequirement.customer_id == customer.id,
        )
        .order_by(InsPlanRequirement.created_at.desc())
    )
    return _paginate(query, page, page_size)


def list_portal_members(db: Session, tenant_id: UUID, contact_id: UUID | None) -> list[dict]:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    members = (
        db.query(InsMember)
        .filter(InsMember.tenant_id == tenant_id, InsMember.customer_id == customer.id)
        .order_by(InsMember.created_at.asc())
        .all()
    )
    member_ids = [m.id for m in members]
    conds_by_member: dict[UUID, list[InsMemberCondition]] = {mid: [] for mid in member_ids}
    if member_ids:
        conds = (
            db.query(InsMemberCondition)
            .filter(
                InsMemberCondition.tenant_id == tenant_id,
                InsMemberCondition.member_id.in_(member_ids),
            )
            .order_by(InsMemberCondition.created_at.asc())
            .all()
        )
        for c in conds:
            conds_by_member[c.member_id].append(c)

    return [
        {
            "id": m.id,
            "customer_id": m.customer_id,
            "full_name": m.full_name,
            "relation": m.relation,
            "dob": m.dob,
            "gender": m.gender,
            "height_cm": m.height_cm,
            "weight_kg": m.weight_kg,
            "is_smoker": m.is_smoker,
            "conditions": conds_by_member.get(m.id, []),
            "created_at": m.created_at,
            "updated_at": m.updated_at,
        }
        for m in members
    ]


def create_portal_member(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    payload: PortalInsMemberCreate,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    member = crm_svc.create_member(
        db,
        tenant_id,
        None,
        InsMemberCreate(
            customer_id=customer.id,
            full_name=payload.full_name,
            relation=payload.relation,
            dob=payload.dob,
            gender=payload.gender,
            height_cm=payload.height_cm,
            weight_kg=payload.weight_kg,
            is_smoker=payload.is_smoker,
        ),
    )
    return {
        "id": member.id,
        "customer_id": member.customer_id,
        "full_name": member.full_name,
        "relation": member.relation,
        "dob": member.dob,
        "gender": member.gender,
        "height_cm": member.height_cm,
        "weight_kg": member.weight_kg,
        "is_smoker": member.is_smoker,
        "conditions": [],
        "created_at": member.created_at,
        "updated_at": member.updated_at,
    }


def create_portal_member_condition(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    member_id: UUID,
    payload: PortalInsConditionCreate,
) -> InsMemberCondition:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    member = (
        db.query(InsMember)
        .filter(
            InsMember.id == member_id,
            InsMember.tenant_id == tenant_id,
            InsMember.customer_id == customer.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insured member not found.")

    cond = InsMemberCondition(
        tenant_id=tenant_id,
        member_id=member.id,
        condition_name=payload.condition_name,
        since_year=payload.since_year,
        on_medication=payload.on_medication,
        notes=payload.notes,
    )
    db.add(cond)
    db.flush()
    log_audit(
        db,
        tenant_id,
        None,
        "CREATE",
        "ins_member_conditions",
        cond.id,
        f"Portal user {portal_user_id} recorded medical disclosure for member {member.id}.",
    )
    db.commit()
    db.refresh(cond)
    return cond


def list_portal_suggestions(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    requirement_id: UUID | None = None,
) -> list[dict]:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    req_query = db.query(InsPlanRequirement).filter(
        InsPlanRequirement.tenant_id == tenant_id,
        InsPlanRequirement.customer_id == customer.id,
    )
    if requirement_id is not None:
        req = req_query.filter(InsPlanRequirement.id == requirement_id).first()
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan requirement not found.")
        req_ids = [req.id]
    else:
        req_ids = [r.id for r in req_query.all()]

    if not req_ids:
        return []

    suggestions = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.requirement_id.in_(req_ids),
        )
        .order_by(InsPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return []

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p
        for p in db.query(InsPlan).filter(InsPlan.tenant_id == tenant_id, InsPlan.id.in_(plan_ids)).all()
    }

    hospitals: list[InsHospitalNetwork] = []
    if customer.city:
        hospitals = (
            db.query(InsHospitalNetwork)
            .filter(
                InsHospitalNetwork.tenant_id == tenant_id,
                InsHospitalNetwork.is_cashless.is_(True),
                InsHospitalNetwork.is_active.is_(True),
                InsHospitalNetwork.city.ilike(customer.city.strip()),
            )
            .order_by(InsHospitalNetwork.name.asc())
            .all()
        )

    out = []
    for s in suggestions:
        plan = plans_by_id.get(s.plan_id)
        if not plan:
            continue
        out.append(
            {
                "id": s.id,
                "requirement_id": s.requirement_id,
                "plan_id": s.plan_id,
                "estimated_base_premium": s.estimated_base_premium,
                "riders_total": s.riders_total,
                "floater_discount": s.floater_discount,
                "gst_amount": s.gst_amount,
                "total_payable": s.total_payable,
                "breakdown_json": s.breakdown_json,
                "staff_note": s.staff_note,
                "customer_decision": s.customer_decision,
                "valid_until": s.valid_until,
                "plan": plan,
                "cashless_hospitals": hospitals,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            }
        )
    return out


def respond_to_suggestion(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    suggestion_id: UUID,
    decision: str,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    row = (
        db.query(InsPlanSuggestion, InsPlanRequirement)
        .join(InsPlanRequirement, InsPlanRequirement.id == InsPlanSuggestion.requirement_id)
        .filter(
            InsPlanSuggestion.id == suggestion_id,
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanRequirement.tenant_id == tenant_id,
            InsPlanRequirement.customer_id == customer.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")

    suggestion, req = row
    if req.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot respond to a suggestion on a closed requirement.",
        )
    if suggestion.valid_until is not None and suggestion.valid_until < utcnow_naive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This plan suggestion quote has expired.",
        )

    prev = suggestion.customer_decision
    suggestion.customer_decision = decision
    log_audit(
        db,
        tenant_id,
        None,
        "UPDATE",
        "ins_plan_suggestions",
        suggestion.id,
        f"Portal user {portal_user_id} updated suggestion decision ({prev} -> {decision}).",
    )
    db.commit()
    db.refresh(suggestion)

    items = list_portal_suggestions(db, tenant_id, contact_id, requirement_id=req.id)
    for item in items:
        if item["id"] == suggestion.id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")


# ─── Day 3 Phase 5: Customer Portal Proposals, Policies & Claims ────────────────
from app.models.insurance import (  # noqa: E402
    InsClaim,
    InsClaimStatusHistory,
    InsPolicy,
    InsProposal,
)
from app.schemas.insurance_day3 import (  # noqa: E402
    ClaimResubmitRequest,
    ProposalTermsDecisionRequest,
    InsPolicyCancelRequest,
    ReimbursementClaimCreate,
)
from app.services import insurance_claim_service as claim_svc  # noqa: E402
from app.services import insurance_policy_service as policy_svc  # noqa: E402
from app.services import insurance_proposal_service as proposal_svc  # noqa: E402


def list_portal_proposals(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    query = (
        db.query(InsProposal)
        .filter(
            InsProposal.tenant_id == tenant_id,
            InsProposal.customer_id == customer.id,
            InsProposal.deleted_at.is_(None),
        )
        .order_by(InsProposal.created_at.desc())
    )
    return _paginate(query, page, page_size)


def get_portal_proposal(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    proposal_id: UUID,
) -> InsProposal:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    prop = (
        db.query(InsProposal)
        .filter(
            InsProposal.id == proposal_id,
            InsProposal.tenant_id == tenant_id,
            InsProposal.customer_id == customer.id,
            InsProposal.deleted_at.is_(None),
        )
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found.")
    return prop


def list_portal_policies(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    query = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer.id,
            InsPolicy.deleted_at.is_(None),
        )
        .order_by(InsPolicy.created_at.desc())
    )
    page_data = _paginate(query, page, page_size)
    page_data["items"] = [policy_svc._serialize_policy(db, tenant_id, p) for p in page_data["items"]]
    return page_data


def get_portal_policy(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    policy_id: UUID,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer.id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return policy_svc._serialize_policy(db, tenant_id, policy)


def portal_free_look_cancel_policy(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    policy_id: UUID,
    payload: InsPolicyCancelRequest,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer.id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return policy_svc.cancel_policy_free_look(db, tenant_id, None, policy.id, payload)


def _get_owned_portal_claim(
    db: Session,
    tenant_id: UUID,
    customer_id: UUID,
    claim_id: UUID,
) -> InsClaim:
    claim = (
        db.query(InsClaim)
        .join(InsPolicy, InsClaim.policy_id == InsPolicy.id)
        .filter(
            InsClaim.id == claim_id,
            InsClaim.tenant_id == tenant_id,
            InsClaim.deleted_at.is_(None),
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer_id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found.")
    return claim


def list_portal_claims(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    policy_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    query = (
        db.query(InsClaim)
        .join(InsPolicy, InsClaim.policy_id == InsPolicy.id)
        .filter(
            InsClaim.tenant_id == tenant_id,
            InsClaim.deleted_at.is_(None),
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer.id,
            InsPolicy.deleted_at.is_(None),
        )
    )
    if policy_id is not None:
        query = query.filter(InsClaim.policy_id == policy_id)
    query = query.order_by(InsClaim.created_at.desc())
    return _paginate(query, page, page_size)


def get_portal_claim(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    claim_id: UUID,
) -> InsClaim:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    return _get_owned_portal_claim(db, tenant_id, customer.id, claim_id)


def get_portal_claim_timeline(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    claim_id: UUID,
) -> list[InsClaimStatusHistory]:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    _get_owned_portal_claim(db, tenant_id, customer.id, claim_id)
    return claim_svc.get_claim_timeline(db, tenant_id, claim_id)


def submit_portal_reimbursement_claim(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    payload: ReimbursementClaimCreate,
) -> InsClaim:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == payload.policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == customer.id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return claim_svc.submit_reimbursement_claim(db, tenant_id, None, payload)


def resubmit_portal_claim(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    claim_id: UUID,
    payload: ClaimResubmitRequest,
) -> InsClaim:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    _get_owned_portal_claim(db, tenant_id, customer.id, claim_id)
    return claim_svc.resubmit_queried_claim(db, tenant_id, None, claim_id, payload)


def respond_portal_proposal_terms(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    proposal_id: UUID,
    payload: ProposalTermsDecisionRequest,
) -> InsProposal:
    get_portal_proposal(db, tenant_id, contact_id, proposal_id)
    return proposal_svc.respond_proposal_terms(
        db, tenant_id, None, proposal_id, payload.decision, payload.note
    )


# ─── Day 4 Phase 5: Customer Portal Renewals Due & Endorsements ──────────────
def list_portal_renewals_due(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    days: int = 30,
    as_of: date | None = None,
) -> list[dict]:
    from datetime import timedelta as _td
    from app.models.insurance import InsPolicy as _InsPolicy

    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    today = as_of or date.today()
    horizon = today + _td(days=days)
    rows = (
        db.query(_InsPolicy)
        .filter(
            _InsPolicy.tenant_id == tenant_id,
            _InsPolicy.customer_id == customer.id,
            _InsPolicy.deleted_at.is_(None),
            _InsPolicy.is_free_look_cancel.is_(False),
            _InsPolicy.status.in_(["active", "grace_period"]),
            _InsPolicy.end_date.isnot(None),
            _InsPolicy.end_date <= horizon,
        )
        .order_by(_InsPolicy.end_date.asc())
        .all()
    )
    out = []
    for p in rows:
        grace_end = p.grace_period_end_date or (p.end_date + _td(days=30))
        if grace_end < today:
            continue
        out.append(
            {
                "policy_id": p.id,
                "policy_number": p.policy_number,
                "customer_id": p.customer_id,
                "plan_id": p.plan_id,
                "status": p.status,
                "end_date": p.end_date,
                "grace_period_end_date": grace_end,
                "days_to_expiry": (p.end_date - today).days,
                "in_grace_period": today > p.end_date,
                "sum_insured": p.sum_insured,
                "cumulative_bonus_percent": p.cumulative_bonus_percent,
                "total_premium": p.total_premium,
            }
        )
    return out


def list_portal_endorsements(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
) -> list:
    from app.models.insurance import InsPolicy as _InsPolicy, InsPolicyEndorsement as _End

    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    return (
        db.query(_End)
        .join(_InsPolicy, _InsPolicy.id == _End.policy_id)
        .filter(
            _End.tenant_id == tenant_id,
            _InsPolicy.tenant_id == tenant_id,
            _InsPolicy.customer_id == customer.id,
            _End.deleted_at.is_(None),
        )
        .order_by(_End.created_at.desc())
        .all()
    )


def create_portal_endorsement(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    policy_id: UUID,
    payload,
):
    from app.models.insurance import InsPolicy as _InsPolicy
    from app.services.insurance_day4_service import create_endorsement

    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    policy = (
        db.query(_InsPolicy)
        .filter(
            _InsPolicy.id == policy_id,
            _InsPolicy.tenant_id == tenant_id,
            _InsPolicy.customer_id == customer.id,
            _InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return create_endorsement(db, tenant_id, None, policy.id, payload, portal_user_id=portal_user_id)


def compare_portal_requirement_suggestions(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    requirement_id: UUID,
) -> dict:
    """Side-by-side comparison of suggested Health plans for a customer-owned requirement."""
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    req = (
        db.query(InsPlanRequirement)
        .filter(
            InsPlanRequirement.id == requirement_id,
            InsPlanRequirement.tenant_id == tenant_id,
            InsPlanRequirement.customer_id == customer.id,
        )
        .first()
    )
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insurance plan requirement not found.",
        )

    suggestions = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.requirement_id == req.id,
        )
        .order_by(InsPlanSuggestion.total_payable.asc(), InsPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return {"requirement_id": str(req.id), "items": []}

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p
        for p in db.query(InsPlan)
        .filter(InsPlan.tenant_id == tenant_id, InsPlan.id.in_(plan_ids))
        .all()
    }
    cashless_hospital_count = 0
    if customer.city:
        cashless_hospital_count = (
            db.query(InsHospitalNetwork.id)
            .filter(
                InsHospitalNetwork.tenant_id == tenant_id,
                InsHospitalNetwork.is_cashless.is_(True),
                InsHospitalNetwork.is_active.is_(True),
                InsHospitalNetwork.city.ilike(customer.city.strip()),
            )
            .count()
        )

    items = []
    for s in suggestions:
        p = plans_by_id.get(s.plan_id)
        if not p:
            continue
        items.append(
            {
                "suggestion_id": str(s.id),
                "plan_id": str(p.id),
                "plan_code": p.plan_code,
                "plan_name": p.name,
                "plan_type": p.plan_type,
                "customer_decision": s.customer_decision,
                "valid_until": s.valid_until.isoformat() if s.valid_until else None,
                "estimated_base_premium": str(s.estimated_base_premium),
                "riders_total": str(s.riders_total),
                "floater_discount": str(s.floater_discount),
                "gst_amount": str(s.gst_amount),
                "total_payable": str(s.total_payable),
                "room_rent_cap_percent": str(p.room_rent_cap_percent) if p.room_rent_cap_percent is not None else None,
                "icu_cap_percent": str(p.icu_cap_percent) if p.icu_cap_percent is not None else None,
                "copay_percent": str(p.copay_percent) if p.copay_percent is not None else None,
                "deductible_amount": str(p.deductible_amount) if p.deductible_amount is not None else None,
                "initial_waiting_days": p.initial_waiting_days,
                "ped_waiting_months": p.ped_waiting_months,
                "specific_disease_waiting_months": p.specific_disease_waiting_months,
                "cashless_hospital_count": cashless_hospital_count,
                "staff_note": s.staff_note,
            }
        )
    return {"requirement_id": str(req.id), "items": items}
