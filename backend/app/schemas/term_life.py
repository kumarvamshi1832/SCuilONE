"""Pydantic schemas for Term Life / Death Insurance (Phase 2)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

T = TypeVar("T")


class TlPaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# ─── Plans ──────────────────────────────────────────────────────────────────
class TlPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plan_code: str = Field(..., min_length=2, max_length=60)
    term_min_years: int = Field(default=5, ge=1, le=80)
    term_max_years: int = Field(default=40, ge=1, le=80)
    min_entry_age: int = Field(default=18, ge=18, le=80)
    max_entry_age: int = Field(default=65, ge=18, le=85)
    sum_assured_options: list[Decimal] = Field(default_factory=list)
    gst_percent: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("100"))
    suicide_clause_months: int = Field(default=12, ge=0, le=60)
    contestability_years: int = Field(default=3, ge=0, le=10)
    exclusions: list[str] | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_ranges(self):
        if self.term_max_years < self.term_min_years:
            raise ValueError("term_max_years must be >= term_min_years")
        if self.max_entry_age < self.min_entry_age:
            raise ValueError("max_entry_age must be >= min_entry_age")
        return self


class TlPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    plan_code: str | None = Field(default=None, min_length=2, max_length=60)
    term_min_years: int | None = Field(default=None, ge=1, le=80)
    term_max_years: int | None = Field(default=None, ge=1, le=80)
    min_entry_age: int | None = Field(default=None, ge=18, le=80)
    max_entry_age: int | None = Field(default=None, ge=18, le=85)
    sum_assured_options: list[Decimal] | None = None
    gst_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    suicide_clause_months: int | None = Field(default=None, ge=0, le=60)
    contestability_years: int | None = Field(default=None, ge=0, le=10)
    exclusions: list[str] | None = None
    is_active: bool | None = None


class TlPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    plan_code: str
    status: str
    term_min_years: int
    term_max_years: int
    min_entry_age: int
    max_entry_age: int
    sum_assured_options: list
    gst_percent: Decimal
    suicide_clause_months: int
    contestability_years: int
    exclusions: list | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Plan Rates ─────────────────────────────────────────────────────────────
class TlPlanRateCreate(BaseModel):
    plan_id: UUID
    age_min: int = Field(..., ge=18, le=90)
    age_max: int = Field(..., ge=18, le=90)
    gender: Literal["male", "female", "other"]
    is_smoker: bool = False
    term_years: int = Field(..., ge=1, le=80)
    sum_assured: Decimal = Field(..., gt=Decimal("0"))
    annual_premium: Decimal = Field(..., gt=Decimal("0"))
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_age_band(self):
        if self.age_max < self.age_min:
            raise ValueError("age_max must be >= age_min")
        return self


class TlPlanRateUpdate(BaseModel):
    age_min: int | None = Field(default=None, ge=18, le=90)
    age_max: int | None = Field(default=None, ge=18, le=90)
    gender: Literal["male", "female", "other"] | None = None
    is_smoker: bool | None = None
    term_years: int | None = Field(default=None, ge=1, le=80)
    sum_assured: Decimal | None = Field(default=None, gt=Decimal("0"))
    annual_premium: Decimal | None = Field(default=None, gt=Decimal("0"))
    is_active: bool | None = None


class TlPlanRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    age_min: int
    age_max: int
    gender: str
    is_smoker: bool
    term_years: int
    sum_assured: Decimal
    annual_premium: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Plan Riders ────────────────────────────────────────────────────────────
class TlPlanRiderCreate(BaseModel):
    plan_id: UUID
    name: str = Field(..., min_length=2, max_length=150)
    rider_code: Literal["accidental_death", "critical_illness", "terminal_illness", "waiver_of_premium"]
    payout_type: Literal["fixed", "percent_of_sa"]
    payout_value: Decimal = Field(..., ge=Decimal("0"))
    premium_type: Literal["fixed", "percent_of_base"]
    premium_value: Decimal = Field(..., ge=Decimal("0"))
    is_mandatory: bool = False
    is_active: bool = True


class TlPlanRiderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    payout_type: Literal["fixed", "percent_of_sa"] | None = None
    payout_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    premium_type: Literal["fixed", "percent_of_base"] | None = None
    premium_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_mandatory: bool | None = None
    is_active: bool | None = None


class TlPlanRiderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    name: str
    rider_code: str
    payout_type: str
    payout_value: Decimal
    premium_type: str
    premium_value: Decimal
    is_mandatory: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Quote ──────────────────────────────────────────────────────────────────
class TlQuoteRequest(BaseModel):
    plan_id: UUID
    age: int | None = Field(default=None, ge=18, le=90)
    dob: date | None = None
    gender: Literal["male", "female", "other"]
    is_smoker: bool = False
    term_years: int = Field(..., ge=1, le=80)
    sum_assured: Decimal = Field(..., gt=Decimal("0"))
    selected_rider_ids: list[UUID] | None = None
    as_of: date | None = None

    @model_validator(mode="after")
    def _validate_age_or_dob(self):
        if self.age is None and self.dob is None:
            raise ValueError("Either age or dob must be provided")
        return self


class TlQuoteRiderItem(BaseModel):
    rider_id: str
    rider_code: str
    name: str
    is_mandatory: bool
    payout_type: str
    payout_amount: Decimal
    premium_type: str
    premium_amount: Decimal


class TlQuoteResponse(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    age: int
    gender: str
    is_smoker: bool
    term_years: int
    sum_assured: Decimal
    base_annual_premium: Decimal
    riders_total: Decimal
    gst_percent: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    selected_riders: list[TlQuoteRiderItem]


# ─── Proposals & Underwriting ───────────────────────────────────────────────
class TlProposalCreate(BaseModel):
    customer_id: UUID
    plan_id: UUID
    term_years: int = Field(..., ge=1, le=80)
    sum_assured: Decimal = Field(..., gt=Decimal("0"))
    is_smoker: bool = False
    selected_rider_ids: list[UUID] = Field(default_factory=list)
    medical_declaration: dict = Field(default_factory=dict)
    documents: list[dict] = Field(default_factory=list)
    agency_id: UUID | None = None
    as_of: date | None = None


class TlProposalUpdate(BaseModel):
    medical_declaration: dict | None = None
    documents: list[dict] | None = None


class TlProposalUnderwritingDecisionRequest(BaseModel):
    decision: Literal["under_review", "more_info_requested", "approved", "rejected"]
    loading_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("500"))
    loading_reason: str | None = None
    rejection_reason: str | None = None
    note: str | None = None


class TlProposalCustomerDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class TlProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    proposal_number: str
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    created_by_user_id: UUID | None
    term_years: int
    sum_assured: Decimal
    is_smoker: bool
    base_annual_premium: Decimal
    riders_total: Decimal
    loading_percent: Decimal
    loading_amount: Decimal
    loading_reason: str | None
    final_annual_premium: Decimal
    selected_riders: list
    medical_declaration: dict
    documents: list
    underwriting_status: str
    customer_acceptance_status: str
    rejection_reason: str | None = None
    decline_reason: str | None = None
    submitted_at: datetime | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ─── Policies & Nominees ────────────────────────────────────────────────────
class TlNomineeCreate(BaseModel):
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


class TlNomineeResponse(BaseModel):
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


class TlPolicyIssueRequest(BaseModel):
    proposal_id: UUID
    start_date: date | None = None
    nominees: list[TlNomineeCreate] = Field(..., min_length=1)
    exclusions: list[str] | None = None


class TlPolicyVerifyPaymentRequest(BaseModel):
    decision: Literal["verified", "rejected"] = "verified"
    rejection_reason: str | None = None
    note: str | None = None


class TlPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_number: str
    proposal_id: UUID
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    sum_assured: Decimal
    term_years: int
    annual_premium: Decimal
    loading_percent: Decimal
    selected_riders: list
    exclusions: list | None
    start_date: date
    end_date: date
    effective_or_revival_date: date
    free_look_end_date: date | None
    grace_period_end_date: date | None
    suicide_clause_months: int
    contestability_years: int
    status: str
    payment_status: str
    is_free_look_cancel: bool
    policy_documents: list
    nominees: list[TlNomineeResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ─── Death Claims (Phase 3) ─────────────────────────────────────────────────
class TlDeathClaimCreate(BaseModel):
    policy_id: UUID
    reporter_name: str = Field(..., min_length=2, max_length=200)
    reporter_relation: str = Field(..., min_length=2, max_length=60)
    reporter_email: str | None = Field(default=None, max_length=255)
    cause_of_death: Literal["natural", "accidental", "suicide"]
    date_of_death: date
    place_of_death: str | None = Field(default=None, max_length=255)
    note: str | None = None


class TlDeathClaimQueryRequest(BaseModel):
    query_message: str = Field(..., min_length=3)


class TlDeathClaimAdjudicateRequest(BaseModel):
    decision: Literal["under_review", "approved", "rejected"]
    rejection_reason: str | None = None
    note: str | None = None


class TlDeathClaimSettleRequest(BaseModel):
    settlement_reference: str = Field(..., min_length=2, max_length=120)
    note: str | None = None


class TlDeathClaimHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_id: UUID
    from_status: str | None
    to_status: str
    changed_by_user_id: UUID | None
    note: str | None
    created_at: datetime


class TlDeathClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_number: str
    policy_id: UUID
    reported_via: str
    reporter_name: str
    reporter_relation: str
    reporter_email: str | None
    cause_of_death: str
    date_of_death: date
    place_of_death: str | None
    required_documents: list
    documents: list
    early_claim_review_required: bool
    section_45_protected: bool
    suicide_clause_triggered: bool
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


class PortalUserStatusUpdate(BaseModel):
    is_active: bool
    reason: str = Field(..., min_length=3, max_length=255)


class PortalUserStatusResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    status: str
    is_active: bool
    reason: str


class TlAnalyticsSummaryResponse(BaseModel):
    active_policies: int
    pending_payment_policies: int
    claimed_policies: int
    total_sum_assured_active: Decimal
    total_annual_premium_active: Decimal
    pending_underwriting: int
    open_death_claims: int
    early_claim_reviews_pending: int
    settled_death_claims_amount: Decimal


# ─── Plan Subscribers / Customers List ──────────────────────────────────────
class TlPlanCustomerItem(BaseModel):
    policy_id: UUID
    policy_number: str
    policy_status: str
    payment_status: str
    customer_id: UUID
    customer_name: str
    customer_email: str | None = None
    agency_id: UUID | None = None
    sum_assured: Decimal
    annual_premium: Decimal
    start_date: date
    end_date: date


# ─── Term Life Policy Payments & Requirements (Parity Upgrade) ──────────────
class TlPolicyPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(default="INR", max_length=10)
    payment_mode: Literal["upi", "neft", "rtgs", "card", "cash", "cheque", "online"]
    transaction_reference: str = Field(..., min_length=2, max_length=120)
    payment_date: date | None = None
    receipt_url: str | None = None
    notes: str | None = None


class TlPolicyPaymentVerifyRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    notes: str | None = None


class TlPolicyPaymentResponse(BaseModel):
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


class TlRequirementCreate(BaseModel):
    customer_id: UUID | None = None
    requested_cover_amount: Decimal = Field(..., gt=Decimal("0"))
    term_years: int | None = Field(default=None, ge=1, le=80)
    is_smoker: bool | None = None
    notes: str | None = None


class TlRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_number: str
    customer_id: UUID
    source: str
    requested_cover_amount: Decimal
    term_years: int | None
    is_smoker: bool | None
    notes: str | None
    status: str
    linked_proposal_id: UUID | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


# ─── Term Life Matching, Suggestions & Side-by-Side Comparison ──────────────
class TlMatchCandidateItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    match_score: int
    match_reasons: list[str]
    quoted_base_premium: Decimal | None = None
    quoted_gst_amount: Decimal | None = None
    quoted_total_premium: Decimal | None = None
    quote_error: str | None = None


class TlPlanSuggestRequest(BaseModel):
    plan_id: UUID
    valid_days: int = Field(default=30, ge=1, le=90)
    selected_rider_ids: list[UUID] = Field(default_factory=list)


class TlPlanSuggestionDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class TlPlanSuggestionResponse(BaseModel):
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


class TlPlanCompareRequest(BaseModel):
    plan_ids: list[UUID] = Field(..., min_length=2, max_length=3)
    age: int | None = Field(default=None, ge=0, le=120)
    dob: date | None = None
    gender: Literal["male", "female", "other"] = "male"
    is_smoker: bool = False
    term_years: int = Field(..., ge=1, le=80)
    sum_assured: Decimal = Field(..., gt=Decimal("0"))
    as_of: date | None = None


class TlPlanCompareItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    status: str
    entry_age_min: int
    entry_age_max: int
    term_min_years: int
    term_max_years: int
    suicide_clause_months: int
    contestability_years: int
    riders_count: int
    riders: list[dict] = Field(default_factory=list)
    base_annual_premium: Decimal | None = None
    riders_total: Decimal | None = None
    gst_percent: Decimal | None = None
    gst_amount: Decimal | None = None
    total_payable: Decimal | None = None
    error: str | None = None


class TlPlanCompareResponse(BaseModel):
    items: list[TlPlanCompareItem]


# ─── Full Parity: Free-Look, Revival, Endorsements & Commission Ledger ──────
class TlFreeLookCancelRequest(BaseModel):
    reason: str
    cancel_date: date | None = None


class TlPolicyReviveRequest(BaseModel):
    revival_date: date


class TlEndorsementCreate(BaseModel):
    endorsement_type: Literal["nominee_update", "contact_update", "occupation_change", "other"]
    payload: dict = Field(default_factory=dict)


class TlEndorsementDecideRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    rejection_reason: str | None = None


class TlEndorsementResponse(BaseModel):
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


class TlCommissionLedgerResponse(BaseModel):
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


class TlCommissionPayoutRequest(BaseModel):
    payout_reference: str = Field(..., min_length=2, max_length=120)
