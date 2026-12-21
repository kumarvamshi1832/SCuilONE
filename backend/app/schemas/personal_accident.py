"""Pydantic schemas for Personal Accident (PA) Insurance (Phase 2)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

T = TypeVar("T")


class PaPaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# ─── Plans ──────────────────────────────────────────────────────────────────
class PaPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plan_code: str = Field(..., min_length=2, max_length=60)
    min_entry_age: int = Field(default=18, ge=0, le=80)
    max_entry_age: int = Field(default=65, ge=0, le=90)
    sum_insured_options: list[Decimal] = Field(default_factory=list)
    gst_percent: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("100"))
    ptd_payout_percent: Decimal = Field(default=Decimal("100.00"), gt=Decimal("0"), le=Decimal("200"))
    ttd_weekly_percent: Decimal = Field(default=Decimal("1.00"), gt=Decimal("0"), le=Decimal("100"))
    ttd_max_weeks: int = Field(default=100, ge=1, le=520)
    ppd_schedule: dict[str, Decimal] = Field(default_factory=dict)
    exclusions: list[str] | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_ages(self):
        if self.max_entry_age < self.min_entry_age:
            raise ValueError("max_entry_age must be >= min_entry_age")
        return self


class PaPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    plan_code: str | None = Field(default=None, min_length=2, max_length=60)
    min_entry_age: int | None = Field(default=None, ge=0, le=80)
    max_entry_age: int | None = Field(default=None, ge=0, le=90)
    sum_insured_options: list[Decimal] | None = None
    gst_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    ptd_payout_percent: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("200"))
    ttd_weekly_percent: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("100"))
    ttd_max_weeks: int | None = Field(default=None, ge=1, le=520)
    ppd_schedule: dict[str, Decimal] | None = None
    exclusions: list[str] | None = None
    is_active: bool | None = None


class PaPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    plan_code: str
    status: str
    min_entry_age: int
    max_entry_age: int
    sum_insured_options: list
    gst_percent: Decimal
    ptd_payout_percent: Decimal
    ttd_weekly_percent: Decimal
    ttd_max_weeks: int
    ppd_schedule: dict
    exclusions: list | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Plan Rates ─────────────────────────────────────────────────────────────
class PaPlanRateCreate(BaseModel):
    plan_id: UUID
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"]
    age_min: int = Field(..., ge=0, le=90)
    age_max: int = Field(..., ge=0, le=90)
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    annual_premium: Decimal = Field(..., gt=Decimal("0"))
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_age_band(self):
        if self.age_max < self.age_min:
            raise ValueError("age_max must be >= age_min")
        return self


class PaPlanRateUpdate(BaseModel):
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"] | None = None
    age_min: int | None = Field(default=None, ge=0, le=90)
    age_max: int | None = Field(default=None, ge=0, le=90)
    sum_insured: Decimal | None = Field(default=None, gt=Decimal("0"))
    annual_premium: Decimal | None = Field(default=None, gt=Decimal("0"))
    is_active: bool | None = None


class PaPlanRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    occupation_class: str
    age_min: int
    age_max: int
    sum_insured: Decimal
    annual_premium: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Quote ──────────────────────────────────────────────────────────────────
class PaQuoteRequest(BaseModel):
    plan_id: UUID
    age: int | None = Field(default=None, ge=0, le=90)
    dob: date | None = None
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"]
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    as_of: date | None = None

    @model_validator(mode="after")
    def _validate_age_or_dob(self):
        if self.age is None and self.dob is None:
            raise ValueError("Either age or dob must be provided")
        return self


class PaQuoteResponse(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    age: int
    occupation_class: str
    sum_insured: Decimal
    base_annual_premium: Decimal
    gst_percent: Decimal
    gst_amount: Decimal
    total_payable: Decimal


# ─── Proposals & Underwriting ───────────────────────────────────────────────
class PaProposalCreate(BaseModel):
    customer_id: UUID
    plan_id: UUID
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"]
    occupation_description: str | None = Field(default=None, max_length=255)
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    documents: list[dict] = Field(default_factory=list)
    agency_id: UUID | None = None
    as_of: date | None = None


class PaProposalUpdate(BaseModel):
    occupation_description: str | None = Field(default=None, max_length=255)
    documents: list[dict] | None = None


class PaProposalUnderwritingDecisionRequest(BaseModel):
    decision: Literal["under_review", "more_info_requested", "approved", "rejected"]
    rejection_reason: str | None = None
    note: str | None = None


class PaProposalCustomerDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class PaProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    proposal_number: str
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    created_by_user_id: UUID | None
    occupation_class: str
    occupation_description: str | None
    sum_insured: Decimal
    base_annual_premium: Decimal
    final_annual_premium: Decimal
    documents: list
    underwriting_status: str
    customer_acceptance_status: str
    rejection_reason: str | None = None
    decline_reason: str | None = None
    created_at: datetime
    updated_at: datetime


# ─── Policies & Nominees ────────────────────────────────────────────────────
class PaNomineeCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    relation: str = Field(..., min_length=2, max_length=60)
    dob: date | None = None
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    share_percent: Decimal = Field(..., gt=Decimal("0"), le=Decimal("100"))
    appointee_name: str | None = Field(default=None, max_length=200)
    appointee_relation: str | None = Field(default=None, max_length=60)
    bank_account_number: str | None = Field(default=None, max_length=40)
    bank_ifsc: str | None = Field(default=None, max_length=20)
    bank_verified: bool = False


class PaNomineeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    full_name: str
    relation: str
    dob: date | None
    email: str | None
    phone: str | None
    share_percent: Decimal
    appointee_name: str | None
    appointee_relation: str | None
    bank_account_masked: str | None
    bank_ifsc: str | None
    bank_verified: bool
    created_at: datetime
    updated_at: datetime


class PaPolicyIssueRequest(BaseModel):
    proposal_id: UUID
    start_date: date | None = None
    nominees: list[PaNomineeCreate] = Field(..., min_length=1)
    exclusions: list[str] | None = None


class PaPolicyVerifyPaymentRequest(BaseModel):
    decision: Literal["verified", "rejected"] = "verified"
    rejection_reason: str | None = None
    note: str | None = None


class PaPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_number: str
    proposal_id: UUID
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    occupation_class: str
    sum_insured: Decimal
    annual_premium: Decimal
    ptd_payout_percent: Decimal
    ttd_weekly_percent: Decimal
    ttd_max_weeks: int
    ppd_schedule: dict
    exclusions: list | None
    start_date: date
    end_date: date
    free_look_end_date: date | None
    grace_period_end_date: date | None
    status: str
    payment_status: str
    policy_documents: list
    nominees: list[PaNomineeResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ─── Plan Subscribers / Customers List ──────────────────────────────────────
class PaPlanCustomerItem(BaseModel):
    policy_id: UUID
    policy_number: str
    policy_status: str
    payment_status: str
    customer_id: UUID
    customer_name: str
    customer_email: str | None = None
    agency_id: UUID | None = None
    occupation_class: str
    sum_insured: Decimal
    annual_premium: Decimal
    start_date: date
    end_date: date


# ─── PA Claims (Phase 3) ────────────────────────────────────────────────────
class PaClaimCreate(BaseModel):
    policy_id: UUID
    claim_type: Literal["accidental_death", "ptd", "ppd", "ttd"]
    reporter_name: str = Field(..., min_length=2, max_length=200)
    reporter_relation: str = Field(..., min_length=2, max_length=60)
    reporter_email: str | None = Field(default=None, max_length=255)
    accident_date: date
    accident_location: str | None = Field(default=None, max_length=255)
    accident_description: str | None = None
    injury_code: str | None = Field(default=None, max_length=60)
    disability_weeks: int | None = Field(default=None, ge=1)
    note: str | None = None


class PaClaimDocVerifyRequest(BaseModel):
    status: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    ocr_summary: dict | None = None


class PaClaimQueryRequest(BaseModel):
    query_message: str = Field(..., min_length=3)


class PaClaimAdjudicateRequest(BaseModel):
    decision: Literal["under_review", "approved", "rejected"]
    rejection_reason: str | None = None
    note: str | None = None


class PaClaimSettleRequest(BaseModel):
    settlement_reference: str = Field(..., min_length=2, max_length=120)
    note: str | None = None


class PaClaimHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_id: UUID
    from_status: str | None
    to_status: str
    changed_by_user_id: UUID | None
    note: str | None
    created_at: datetime


class PaClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_number: str
    policy_id: UUID
    claim_type: str
    reported_via: str
    reporter_name: str
    reporter_relation: str
    reporter_email: str | None
    accident_date: date
    accident_location: str | None
    accident_description: str | None
    injury_code: str | None
    disability_weeks: int | None
    required_documents: list
    documents: list
    payout_amount: Decimal | None
    payout_split: dict | None
    status: str
    query_message: str | None
    rejection_reason: str | None
    settlement_reference: str | None
    settled_at: datetime | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class PaAnalyticsSummaryResponse(BaseModel):
    active_policies: int
    pending_payment_policies: int
    grace_period_policies: int
    lapsed_policies: int
    claimed_policies: int
    total_sum_insured_active: Decimal
    total_annual_premium_active: Decimal
    pending_underwriting: int
    open_claims: int
    settled_claims_amount: Decimal


# ─── PA Policy Payments & Requirements (Parity Upgrade) ─────────────────────
class PaPolicyPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(default="INR", max_length=10)
    payment_mode: Literal["upi", "neft", "rtgs", "card", "cash", "cheque", "online"]
    transaction_reference: str = Field(..., min_length=2, max_length=120)
    payment_date: date | None = None
    receipt_url: str | None = None
    notes: str | None = None


class PaPolicyPaymentVerifyRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    notes: str | None = None


class PaPolicyPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    amount: Decimal
    currency: str
    payment_mode: str
    transaction_reference: str
    payment_date: date
    receipt_url: str | None
    status: str
    rejection_reason: str | None
    recorded_by_user_id: UUID | None
    verified_by_user_id: UUID | None
    verified_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PaRequirementCreate(BaseModel):
    customer_id: UUID | None = None
    requested_cover_amount: Decimal = Field(..., gt=Decimal("0"))
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"] | None = None
    notes: str | None = None


class PaRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_number: str
    customer_id: UUID
    source: str
    requested_cover_amount: Decimal
    occupation_class: str | None
    notes: str | None
    status: str
    linked_proposal_id: UUID | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


# ─── PA Matching, Suggestions & Side-by-Side Comparison ─────────────────────
class PaMatchCandidateItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    match_score: int
    match_reasons: list[str]
    quoted_base_premium: Decimal | None = None
    quoted_gst_amount: Decimal | None = None
    quoted_total_premium: Decimal | None = None
    quote_error: str | None = None


class PaPlanSuggestRequest(BaseModel):
    plan_id: UUID
    valid_days: int = Field(default=30, ge=1, le=90)


class PaPlanSuggestionDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class PaPlanSuggestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_id: UUID
    plan_id: UUID
    customer_id: UUID
    quoted_base_premium: Decimal
    quoted_gst_amount: Decimal
    quoted_total_premium: Decimal
    match_score: int
    match_reasons: list
    status: str
    decline_reason: str | None
    expires_at: datetime | None
    suggested_by_user_id: UUID | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaPlanCompareRequest(BaseModel):
    plan_ids: list[UUID] = Field(..., min_length=2, max_length=3)
    age: int | None = Field(default=None, ge=0, le=120)
    dob: date | None = None
    occupation_class: Literal["class_1", "class_2", "class_3", "class_4"]
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    as_of: date | None = None


class PaPlanCompareItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    status: str
    entry_age_min: int
    entry_age_max: int
    ptd_payout_percent: Decimal
    ttd_weekly_percent: Decimal
    ttd_max_weeks: int
    ppd_schedule_count: int
    base_annual_premium: Decimal | None = None
    gst_percent: Decimal | None = None
    gst_amount: Decimal | None = None
    total_payable: Decimal | None = None
    error: str | None = None


class PaPlanCompareResponse(BaseModel):
    items: list[PaPlanCompareItem]


# ─── Full Parity: Free-Look, Renewal, Endorsements & Commission Ledger ──────
class PaFreeLookCancelRequest(BaseModel):
    reason: str
    cancel_date: date | None = None


class PaPolicyRenewRequest(BaseModel):
    renewal_date: date | None = None


class PaEndorsementCreate(BaseModel):
    endorsement_type: Literal["nominee_update", "contact_update", "occupation_change", "other"]
    payload: dict = Field(default_factory=dict)


class PaEndorsementDecideRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    rejection_reason: str | None = None


class PaEndorsementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    endorsement_number: str
    policy_id: UUID
    customer_id: UUID
    source: str
    endorsement_type: str
    payload: dict
    status: str
    rejection_reason: str | None
    requested_by_user_id: UUID | None
    decided_by_user_id: UUID | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaCommissionLedgerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_id: UUID
    payment_id: UUID | None
    agency_id: UUID | None
    commission_rate_percent: Decimal
    base_ex_gst_amount: Decimal
    commission_amount: Decimal
    status: str
    payout_reference: str | None
    paid_at: datetime | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class PaCommissionPayoutRequest(BaseModel):
    payout_reference: str = Field(..., min_length=2, max_length=120)
