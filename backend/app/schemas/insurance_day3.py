from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ProposalStatusLiteral = Literal[
    "draft",
    "submitted",
    "under_review",
    "more_info_requested",
    "approved",
    "rejected",
]
UnderwritingDecisionLiteral = Literal[
    "under_review",
    "more_info_requested",
    "approved",
    "rejected",
]


class InsProposalCreate(BaseModel):
    suggestion_id: UUID
    deal_id: UUID | None = None
    agency_id: UUID | None = None
    form_data: dict = Field(default_factory=dict)
    medical_declaration: dict = Field(default_factory=dict)
    documents: list[dict] = Field(default_factory=list)


class InsProposalUpdate(BaseModel):
    form_data: dict | None = None
    medical_declaration: dict | None = None
    documents: list[dict] | None = None


class InsProposalDocumentAdd(BaseModel):
    doc_type: str = Field(..., min_length=2, max_length=60)
    file_name: str = Field(..., min_length=1, max_length=200)
    url: str = Field(..., min_length=4, max_length=1000)
    notes: str | None = None


class InsProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    proposal_number: str
    customer_id: UUID
    requirement_id: UUID | None
    suggestion_id: UUID | None
    plan_id: UUID
    deal_id: UUID | None
    agency_id: UUID | None
    created_by_user_id: UUID | None
    underwriter_user_id: UUID | None
    base_payable: Decimal
    loading_percent: Decimal
    loading_amount: Decimal
    final_payable: Decimal
    form_data: dict
    medical_declaration: dict
    documents: list
    exclusions: list
    selected_riders: list = Field(default_factory=list)
    underwriting_status: str
    loading_reason: str | None
    underwriter_notes: str | None
    customer_acceptance_status: str
    customer_accepted_at: datetime | None
    more_info_request: str | None
    rejection_reason: str | None
    decline_reason: str | None = None
    submitted_at: datetime | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class UnderwritingDecisionRequest(BaseModel):
    decision: UnderwritingDecisionLiteral
    loading_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    exclusions: list[str] | None = None
    loading_reason: str | None = None
    underwriter_notes: str | None = None
    more_info_request: str | None = None
    rejection_reason: str | None = None


# ─── Phase 3: Policy Issuance, Payments & Free-Look Cancel ────────────────────
PaymentModeLiteral = Literal["upi", "neft", "rtgs", "cheque", "card", "cash"]
PaymentVerifyDecisionLiteral = Literal["verified", "rejected"]


class InsPolicyIssueRequest(BaseModel):
    proposal_id: UUID
    start_date: date | None = None
    nominee_name: str = Field(..., min_length=2, max_length=200)
    nominee_relation: str = Field(..., min_length=2, max_length=50)
    nominee_phone: str | None = Field(default=None, max_length=30)
    policy_documents: list[dict] = Field(default_factory=list)


class InsPolicyDocumentAdd(BaseModel):
    doc_type: str = Field(..., min_length=2, max_length=60)
    file_name: str = Field(..., min_length=1, max_length=200)
    url: str = Field(..., min_length=4, max_length=1000)
    notes: str | None = None


class InsPolicyPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_mode: PaymentModeLiteral
    reference_number: str = Field(..., min_length=2, max_length=120)
    receipt_url: str | None = None
    paid_at: datetime | None = None


class InsPolicyPaymentVerifyRequest(BaseModel):
    decision: PaymentVerifyDecisionLiteral
    verification_notes: str | None = None
    rejection_reason: str | None = None


class InsPolicyCancelRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
    cancel_date: date | None = None


class InsPolicyMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    policy_id: UUID
    member_id: UUID | None
    full_name: str
    relation: str
    dob: date
    gender: str | None
    is_smoker: bool
    conditions_snapshot: list
    created_at: datetime


class InsPolicyPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    recorded_by_user_id: UUID | None
    verified_by_user_id: UUID | None
    amount: Decimal
    payment_mode: str
    reference_number: str
    receipt_url: str | None
    verification_status: str
    verification_notes: str | None
    paid_at: datetime
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class InsPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_number: str
    proposal_id: UUID
    customer_id: UUID
    plan_id: UUID
    deal_id: UUID | None
    agency_id: UUID | None
    renewal_of_policy_id: UUID | None = None
    cumulative_bonus_percent: Decimal = Decimal("0.00")
    sum_insured: Decimal
    remaining_sum_insured: Decimal
    total_premium: Decimal
    loading_percent: Decimal
    exclusions: list
    selected_riders: list = Field(default_factory=list)
    deductible_amount: Decimal
    sub_limits: dict | None
    copay_percent: Decimal
    copay_from_age: int | None
    room_rent_cap_percent: Decimal | None
    icu_cap_percent: Decimal | None
    proportionate_deduction: bool
    initial_waiting_days: int
    ped_waiting_months: int
    specific_disease_waiting_months: int
    start_date: date | None
    end_date: date | None
    free_look_end_date: date | None
    grace_period_end_date: date | None = None
    nominee_name: str | None
    nominee_relation: str | None
    nominee_phone: str | None
    policy_documents: list
    status: str
    payment_status: str
    is_free_look_cancel: bool
    refund_status: str
    refund_amount: Decimal | None
    refund_mode: str | None
    refund_reference: str | None
    refunded_at: datetime | None
    members: list[InsPolicyMemberResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ─── Phase 4: Claims, Rule Engine & Timeline ──────────────────────────────────
ClaimTypeLiteral = Literal["cashless", "reimbursement"]
PreauthDecisionLiteral = Literal["approve", "deny"]
AdjudicateDecisionLiteral = Literal["approve", "partial_approve", "reject"]


class ClaimRulePreviewRequest(BaseModel):
    policy_id: UUID
    policy_member_id: UUID
    claim_type: ClaimTypeLiteral = "reimbursement"
    diagnosis: str = Field(..., min_length=2, max_length=300)
    procedure_category: str | None = Field(default=None, max_length=120)
    is_ped_related: bool = False
    is_specific_disease: bool = False
    admission_date: date
    discharge_date: date | None = None
    room_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_days: int | None = Field(default=None, ge=1)
    is_accident: bool = False
    claimed_amount: Decimal = Field(..., gt=Decimal("0"))


class ClaimRulePreviewResponse(BaseModel):
    eligible: bool
    blocking_reasons: list[str]
    claimed_amount: Decimal
    eligible_room_rent_per_day: Decimal | None
    recommended_payable: Decimal
    breakdown: dict


class CashlessPreauthCreate(BaseModel):
    policy_id: UUID
    policy_member_id: UUID
    hospital_id: UUID
    diagnosis: str = Field(..., min_length=2, max_length=300)
    procedure_category: str | None = Field(default=None, max_length=120)
    is_ped_related: bool = False
    is_specific_disease: bool = False
    admission_date: date
    room_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_days: int | None = Field(default=None, ge=1)
    is_accident: bool = False
    preauth_amount: Decimal = Field(..., gt=Decimal("0"))
    documents: list[dict] = Field(default_factory=list)


class PreauthDecisionRequest(BaseModel):
    decision: PreauthDecisionLiteral
    approved_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    rejection_reason: str | None = None
    note: str | None = None


class CashlessFinalBillRequest(BaseModel):
    discharge_date: date
    room_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_days: int | None = Field(default=None, ge=1)
    is_accident: bool | None = None
    claimed_amount: Decimal = Field(..., gt=Decimal("0"))
    documents: list[dict] = Field(default_factory=list)
    note: str | None = None


class ReimbursementClaimCreate(BaseModel):
    policy_id: UUID
    policy_member_id: UUID
    hospital_id: UUID | None = None
    diagnosis: str = Field(..., min_length=2, max_length=300)
    procedure_category: str | None = Field(default=None, max_length=120)
    is_ped_related: bool = False
    is_specific_disease: bool = False
    admission_date: date
    discharge_date: date | None = None
    room_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_days: int | None = Field(default=None, ge=1)
    is_accident: bool = False
    claimed_amount: Decimal = Field(..., gt=Decimal("0"))
    documents: list[dict] = Field(..., min_length=1)


class ClaimQueryRequest(BaseModel):
    query_message: str = Field(..., min_length=3, max_length=1000)


class ClaimResubmitRequest(BaseModel):
    claimed_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    discharge_date: date | None = None
    room_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_rent_per_day: Decimal | None = Field(default=None, ge=Decimal("0"))
    icu_days: int | None = Field(default=None, ge=1)
    is_accident: bool | None = None
    documents: list[dict] = Field(default_factory=list)
    note: str | None = None


class ClaimAdjudicateRequest(BaseModel):
    decision: AdjudicateDecisionLiteral
    approved_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    rejection_reason: str | None = None
    note: str | None = None


class ClaimSettleRequest(BaseModel):
    settled_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    settlement_reference: str = Field(..., min_length=2, max_length=120)
    note: str | None = None


class InsClaimStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_id: UUID
    from_status: str | None
    to_status: str
    changed_by_user_id: UUID | None
    note: str | None
    created_at: datetime


class InsClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_number: str
    policy_id: UUID
    policy_member_id: UUID
    hospital_id: UUID | None
    claim_type: str
    diagnosis: str
    procedure_category: str | None
    is_ped_related: bool
    is_specific_disease: bool
    admission_date: date
    discharge_date: date | None
    room_rent_per_day: Decimal | None
    eligible_room_rent_per_day: Decimal | None
    preauth_amount: Decimal | None
    claimed_amount: Decimal
    approved_amount: Decimal | None
    settled_amount: Decimal | None
    breakdown_json: dict
    documents: list
    status: str
    query_message: str | None
    rejection_reason: str | None
    settlement_reference: str | None
    created_at: datetime
    updated_at: datetime


# ─── Enhancements: Terms Acceptance & Free-Look Refund ─────────────────────────
CustomerTermsDecisionLiteral = Literal["accepted", "declined"]


class ProposalTermsDecisionRequest(BaseModel):
    decision: CustomerTermsDecisionLiteral
    note: str | None = None
    decline_reason: str | None = None


class InsPolicyRefundRequest(BaseModel):
    refund_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    refund_mode: PaymentModeLiteral
    refund_reference: str = Field(..., min_length=2, max_length=120)
    notes: str | None = None


# ─── Day 4 Phase 3: Renewals, Grace Period & Cumulative Bonus (NCB) ───────────
class InsPolicyRenewRequest(BaseModel):
    renewal_date: date | None = None
    tenure_years: int = Field(default=1, ge=1, le=5)
    ncb_increment_percent: Decimal = Field(default=Decimal("10.00"), ge=Decimal("0"), le=Decimal("50"))
    max_ncb_percent: Decimal = Field(default=Decimal("50.00"), ge=Decimal("0"), le=Decimal("100"))
    nominee_name: str | None = Field(default=None, max_length=200)
    nominee_relation: str | None = Field(default=None, max_length=50)
    nominee_phone: str | None = Field(default=None, max_length=30)


class InsRenewalDueItem(BaseModel):
    policy_id: UUID
    policy_number: str
    customer_id: UUID
    plan_id: UUID
    status: str
    end_date: date
    grace_period_end_date: date
    days_to_expiry: int
    in_grace_period: bool
    sum_insured: Decimal
    cumulative_bonus_percent: Decimal
    total_premium: Decimal
