from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.insurance_day3 import PaymentModeLiteral

CommissionDecisionLiteral = Literal["approved", "paid", "rejected"]
EndorsementTypeLiteral = Literal["update_nominee", "add_member", "contact_update"]
EndorsementDecisionLiteral = Literal["approved", "rejected"]


# ─── Commission Ledger ────────────────────────────────────────────────────────
class InsCommissionLedgerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    payment_id: UUID
    agency_id: UUID | None
    agent_user_id: UUID | None
    commission_rule_id: UUID | None
    commission_type: str
    premium_amount: Decimal
    commission_percent: Decimal
    commission_amount: Decimal
    status: str
    payout_mode: str | None
    payout_reference: str | None
    paid_at: datetime | None
    notes: str | None
    approved_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class InsCommissionPayoutRequest(BaseModel):
    decision: CommissionDecisionLiteral
    payout_mode: PaymentModeLiteral | None = None
    payout_reference: str | None = Field(default=None, min_length=2, max_length=120)
    notes: str | None = None


# ─── Policy Endorsements ──────────────────────────────────────────────────────
class InsPolicyEndorsementCreate(BaseModel):
    endorsement_type: EndorsementTypeLiteral
    request_data: dict = Field(default_factory=dict)
    pro_rata_premium: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class InsPolicyEndorsementDecideRequest(BaseModel):
    decision: EndorsementDecisionLiteral
    decision_notes: str | None = None


class InsPolicyEndorsementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    endorsement_number: str
    endorsement_type: str
    request_data: dict
    pro_rata_premium: Decimal
    status: str
    requested_by_user_id: UUID | None
    requested_by_portal_user_id: UUID | None
    decided_by_user_id: UUID | None
    decision_notes: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class InsAnalyticsSummaryResponse(BaseModel):
    active_policies: int
    pending_payment_policies: int
    total_gwp_collected: Decimal
    pending_underwriting: int
    open_claims: int
    settled_claims_amount: Decimal
    renewals_due_30_days: int
    refunds_pending: int
    refunds_processed_amount: Decimal
    commissions_pending_amount: Decimal
    commissions_paid_amount: Decimal
    pending_endorsements: int
