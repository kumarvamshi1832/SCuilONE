
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.core.timeutils import utcnow_naive
from app.database.connection import SessionLocal
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.pipeline import PipelineStage
from app.models.software_growth_and_integrations import SalesTarget, SoftwareMeeting
from app.models.user import User
from app.services.audit_service import log_audit
from app.services.forecast_service import classify_deal

router = APIRouter(prefix="/api/v1/sales-targets", tags=["Sales Targets & Forecast"])
TWO_PLACES = Decimal("0.01")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _money(val: Decimal | float | int | None) -> Decimal:
    return Decimal(str(val or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class SalesTargetCreateIn(BaseModel):
    user_id: UUID
    period_type: Literal["Month", "Quarter", "Year"] = "Month"
    period_start: date
    period_end: date
    metric: Literal["closed_won_value", "new_leads", "meetings_held"] = "closed_won_value"
    target_value: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=10)

    @model_validator(mode="after")
    def check_dates(self):
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on or after period_start")
        self.currency = self.currency.strip().upper()
        return self


class SalesTargetBulkIn(BaseModel):
    targets: list[SalesTargetCreateIn] = Field(min_length=1, max_length=100)
    upsert: bool = True


def _compute_target_row(db: Session, tenant_id: UUID, t: SalesTarget, user_name: str) -> dict:
    start_dt = datetime.combine(t.period_start, datetime.min.time())
    end_dt = datetime.combine(t.period_end, datetime.max.time())
    target_val = _money(t.target_value)
    achieved = Decimal("0.00")
    open_pipeline = Decimal("0.00")
    weighted_pipeline = Decimal("0.00")

    if t.metric == "closed_won_value":
        rows = (
            db.query(Deal, PipelineStage)
            .outerjoin(PipelineStage, PipelineStage.id == Deal.pipeline_stage_id)
            .filter(Deal.tenant_id == tenant_id, Deal.assigned_to == t.user_id)
            .all()
        )
        for deal, stage_row in rows:
            kind, prob = classify_deal(deal.stage, stage_row)
            amt = _money(deal.amount)
            if kind == "won":
                closed_ref = deal.closed_at or deal.updated_at
                if closed_ref and start_dt <= closed_ref <= end_dt:
                    achieved += amt
            elif kind == "open":
                open_pipeline += amt
                weighted_pipeline += _money(amt * Decimal(prob) / Decimal("100"))
    elif t.metric == "new_leads":
        cnt = (
            db.query(Lead.id)
            .filter(
                Lead.tenant_id == tenant_id,
                Lead.assigned_to == t.user_id,
                Lead.created_at >= start_dt,
                Lead.created_at <= end_dt,
            )
            .count()
        )
        achieved = _money(cnt)
    elif t.metric == "meetings_held":
        cnt = (
            db.query(SoftwareMeeting.id)
            .filter(
                SoftwareMeeting.tenant_id == tenant_id,
                SoftwareMeeting.owner_id == t.user_id,
                SoftwareMeeting.status == "Completed",
                SoftwareMeeting.scheduled_start >= start_dt,
                SoftwareMeeting.scheduled_start <= end_dt,
            )
            .count()
        )
        achieved = _money(cnt)

    achieved = _money(achieved)
    open_pipeline = _money(open_pipeline)
    weighted_pipeline = _money(weighted_pipeline)
    gap = max(Decimal("0.00"), _money(target_val - achieved))
    attainment = _money((achieved / target_val) * Decimal("100")) if target_val > 0 else Decimal("0.00")
    projected_total = _money(achieved + weighted_pipeline)

    return {
        "id": str(t.id),
        "user_id": str(t.user_id),
        "user_name": user_name,
        "period_type": t.period_type,
        "period_start": t.period_start.isoformat(),
        "period_end": t.period_end.isoformat(),
        "metric": t.metric,
        "currency": t.currency,
        "target": float(target_val),
        "achieved": float(achieved),
        "attainment_percent": float(attainment),
        "gap": float(gap),
        "open_pipeline": float(open_pipeline),
        "weighted_pipeline": float(weighted_pipeline),
        "projected_total": float(projected_total),
        "projected_total_label": "Achieved + Weighted Open Pipeline (stage-probability forecast)",
    }


@router.post("/", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("sales_target.manage"))])
@limiter.limit("30/minute")
def create_sales_target(
    request: Request,
    response: Response,
    payload: SalesTargetCreateIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    actor_id = UUID(str(current_user["user_id"]))
    user = db.query(User).filter(User.id == payload.user_id, User.tenant_id == tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Target user not found in this tenant.")

    existing = (
        db.query(SalesTarget)
        .filter(
            SalesTarget.tenant_id == tenant_id,
            SalesTarget.user_id == payload.user_id,
            SalesTarget.metric == payload.metric,
            SalesTarget.period_start == payload.period_start,
            SalesTarget.period_end == payload.period_end,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="A sales target already exists for this user, metric, and period.")

    row = SalesTarget(
        tenant_id=tenant_id,
        user_id=payload.user_id,
        period_type=payload.period_type,
        period_start=payload.period_start,
        period_end=payload.period_end,
        metric=payload.metric,
        target_value=payload.target_value,
        currency=payload.currency,
        created_by=actor_id,
    )
    db.add(row)
    try:
        db.flush()
        log_audit(db, tenant_id, actor_id, "create", "sales_target", row.id, f"Set {row.metric} target for {user.full_name}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate sales target for user, metric, and period.") from exc
    db.refresh(row)
    return _compute_target_row(db, tenant_id, row, user.full_name)


@router.post("/bulk", dependencies=[Depends(require_permission("sales_target.manage"))])
@limiter.limit("20/minute")
def bulk_set_sales_targets(
    request: Request,
    response: Response,
    payload: SalesTargetBulkIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    actor_id = UUID(str(current_user["user_id"]))
    created_count = 0
    updated_count = 0
    items = []

    for item in payload.targets:
        user = db.query(User).filter(User.id == item.user_id, User.tenant_id == tenant_id).first()
        if not user:
            raise HTTPException(status_code=404, detail=f"User {item.user_id} not found in this tenant.")
        existing = (
            db.query(SalesTarget)
            .filter(
                SalesTarget.tenant_id == tenant_id,
                SalesTarget.user_id == item.user_id,
                SalesTarget.metric == item.metric,
                SalesTarget.period_start == item.period_start,
                SalesTarget.period_end == item.period_end,
            )
            .first()
        )
        if existing:
            if not payload.upsert:
                raise HTTPException(status_code=409, detail="Duplicate sales target encountered.")
            existing.target_value = item.target_value
            existing.currency = item.currency
            existing.period_type = item.period_type
            existing.updated_at = utcnow_naive()
            updated_count += 1
            items.append((existing, user.full_name))
        else:
            row = SalesTarget(
                tenant_id=tenant_id,
                user_id=item.user_id,
                period_type=item.period_type,
                period_start=item.period_start,
                period_end=item.period_end,
                metric=item.metric,
                target_value=item.target_value,
                currency=item.currency,
                created_by=actor_id,
            )
            db.add(row)
            created_count += 1
            items.append((row, user.full_name))

    db.commit()
    return {
        "created": created_count,
        "updated": updated_count,
        "items": [_compute_target_row(db, tenant_id, row, uname) for row, uname in items],
    }


@router.get("/my")
@limiter.limit("30/minute")
def get_my_sales_targets(
    request: Request,
    response: Response,
    metric: str | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    user = db.query(User).filter(User.id == user_id, User.tenant_id == tenant_id).first()
    q = db.query(SalesTarget).filter(SalesTarget.tenant_id == tenant_id, SalesTarget.user_id == user_id)
    if metric:
        q = q.filter(SalesTarget.metric == metric)
    rows = q.order_by(SalesTarget.period_start.desc()).all()
    uname = user.full_name if user else "Me"
    return {"items": [_compute_target_row(db, tenant_id, r, uname) for r in rows]}


@router.get("/team-dashboard", dependencies=[Depends(require_permission("sales_target.manage"))])
@limiter.limit("30/minute")
def get_team_sales_target_dashboard(
    request: Request,
    response: Response,
    metric: str = Query(default="closed_won_value"),
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    q = db.query(SalesTarget).filter(SalesTarget.tenant_id == tenant_id, SalesTarget.metric == metric)
    if period_start:
        q = q.filter(SalesTarget.period_start >= period_start)
    if period_end:
        q = q.filter(SalesTarget.period_end <= period_end)
    rows = q.order_by(SalesTarget.period_start.desc()).all()

    user_ids = {r.user_id for r in rows}
    names = {u.id: u.full_name for u in db.query(User.id, User.full_name).filter(User.id.in_(list(user_ids))).all()} if user_ids else {}
    computed = [_compute_target_row(db, tenant_id, r, names.get(r.user_id, "Unknown")) for r in rows]

    currencies = sorted({c["currency"] for c in computed})
    mixed_currency = len(currencies) > 1
    totals = None
    if not mixed_currency and computed:
        totals = {
            "currency": currencies[0],
            "target": float(_money(sum(Decimal(str(c["target"])) for c in computed))),
            "achieved": float(_money(sum(Decimal(str(c["achieved"])) for c in computed))),
            "open_pipeline": float(_money(sum(Decimal(str(c["open_pipeline"])) for c in computed))),
            "weighted_pipeline": float(_money(sum(Decimal(str(c["weighted_pipeline"])) for c in computed))),
        }

    return {
        "metric": metric,
        "currencies": currencies,
        "mixed_currency_warning": (
            "Multiple currencies detected; team totals are omitted to avoid adding mixed currencies."
            if mixed_currency
            else None
        ),
        "totals": totals,
        "items": computed,
    }
