"""Pydantic v2 schemas for Travel Insurance."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

TrvTripType = Literal["single_trip", "annual_multi_trip"]
TrvRegion = Literal["domestic", "asia", "schengen", "worldwide_ex_us", "worldwide_inc_us"]
TrvCurrency = Literal["INR", "USD", "EUR"]
TrvRatePricingType = Literal["per_day", "flat"]
TrvAddonPricingType = Literal["fixed", "percent_of_base"]


class TrvPaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# ─── Plans ──────────────────────────────────────────────────────────────────
class TrvPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plan_code: str = Field(..., min_length=2, max_length=60)
    trip_type: TrvTripType
    region: TrvRegion
    currency: TrvCurrency = "INR"
    sum_insured_amount: Decimal = Field(..., gt=Decimal("0"))
    deductible_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    schengen_compliant: bool = False
    max_trip_days: int = Field(default=180, ge=1, le=365)
    gst_percent: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("100"))
    exclusions: list[str] | None = None


class TrvPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    trip_type: TrvTripType | None = None
    region: TrvRegion | None = None
    currency: TrvCurrency | None = None
    sum_insured_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    deductible_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    schengen_compliant: bool | None = None
    max_trip_days: int | None = Field(default=None, ge=1, le=365)
    gst_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    exclusions: list[str] | None = None
    is_active: bool | None = None


class TrvPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    plan_code: str
    trip_type: str
    region: str
    currency: str
    sum_insured_amount: Decimal
    deductible_amount: Decimal
    schengen_compliant: bool
    max_trip_days: int
    gst_percent: Decimal
    exclusions: list | None
    status: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Rates ──────────────────────────────────────────────────────────────────
class TrvPlanRateCreate(BaseModel):
    plan_id: UUID
    region: TrvRegion
    min_age: int = Field(..., ge=0)
    max_age: int = Field(..., ge=0)
    min_days: int = Field(..., ge=1)
    max_days: int = Field(..., ge=1)
    pricing_type: TrvRatePricingType
    rate_amount: Decimal = Field(..., ge=Decimal("0"))
    effective_from: date
    effective_to: date | None = None


class TrvPlanRateUpdate(BaseModel):
    min_age: int | None = Field(default=None, ge=0)
    max_age: int | None = Field(default=None, ge=0)
    min_days: int | None = Field(default=None, ge=1)
    max_days: int | None = Field(default=None, ge=1)
    pricing_type: TrvRatePricingType | None = None
    rate_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    effective_from: date | None = None
    effective_to: date | None = None
    is_active: bool | None = None


class TrvPlanRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    region: str
    min_age: int
    max_age: int
    min_days: int
    max_days: int
    pricing_type: str
    rate_amount: Decimal
    effective_from: date
    effective_to: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Add-ons ────────────────────────────────────────────────────────────────
class TrvPlanAddonCreate(BaseModel):
    plan_id: UUID
    addon_code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=150)
    pricing_type: TrvAddonPricingType
    amount: Decimal = Field(..., ge=Decimal("0"))
    is_mandatory: bool = False


class TrvPlanAddonUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    pricing_type: TrvAddonPricingType | None = None
    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_mandatory: bool | None = None
    is_active: bool | None = None


class TrvPlanAddonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    addon_code: str
    name: str
    pricing_type: str
    amount: Decimal
    is_mandatory: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Quote & Compare ────────────────────────────────────────────────────────
class TrvQuoteRequest(BaseModel):
    plan_id: UUID
    trip_type: TrvTripType
    region: TrvRegion
    trip_start_date: date
    trip_end_date: date
    traveler_ages: list[int] = Field(..., min_length=1)
    selected_addon_ids: list[UUID] = Field(default_factory=list)
    as_of: date | None = None


class TrvQuoteResponse(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    trip_type: str
    region: str
    currency: str
    trip_start_date: date
    trip_end_date: date
    trip_days: int
    traveler_ages: list[int]
    base_premium: Decimal
    addons_total: Decimal
    taxable_amount: Decimal
    gst_percent: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    selected_addons: list[dict] = Field(default_factory=list)
    traveler_breakdown: list[dict] = Field(default_factory=list)


class TrvPlanCompareRequest(BaseModel):
    plan_ids: list[UUID] = Field(..., min_length=2, max_length=3)
    trip_type: TrvTripType
    region: TrvRegion
    trip_start_date: date
    trip_end_date: date
    traveler_ages: list[int] = Field(..., min_length=1)
    as_of: date | None = None


class TrvPlanCompareItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    status: str
    trip_type: str
    region: str
    currency: str
    sum_insured_amount: Decimal
    deductible_amount: Decimal
    schengen_compliant: bool
    max_trip_days: int
    addons_count: int
    base_premium: Decimal | None = None
    addons_total: Decimal | None = None
    gst_percent: Decimal | None = None
    gst_amount: Decimal | None = None
    total_payable: Decimal | None = None
    error: str | None = None


class TrvPlanCompareResponse(BaseModel):
    items: list[TrvPlanCompareItem]


# ─── Plan Customers ─────────────────────────────────────────────────────────
class TrvPlanCustomerItem(BaseModel):
    policy_id: UUID
    policy_number: str
    policy_status: str
    payment_status: str
    customer_id: UUID
    customer_name: str
    customer_email: str | None = None
    agency_id: UUID | None = None
    destination_country: str
    trip_start_date: date
    trip_end_date: date
    total_premium: Decimal


# ─── Requirements, Match Preview & Suggestions ──────────────────────────────
class TrvRequirementCreate(BaseModel):
    customer_id: UUID | None = None
    trip_type: TrvTripType
    region: TrvRegion
    destination_country: str = Field(..., min_length=2, max_length=100)
    trip_start_date: date
    trip_end_date: date
    traveler_ages: list[int] = Field(..., min_length=1)
    expected_sum_insured: Decimal = Field(..., gt=Decimal("0"))
    notes: str | None = None


class TrvRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_number: str
    source: str
    customer_id: UUID
    trip_type: str
    region: str
    destination_country: str
    trip_start_date: date
    trip_end_date: date
    traveler_count: int
    traveler_ages: list
    expected_sum_insured: Decimal
    notes: str | None
    status: str
    linked_proposal_id: UUID | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class TrvMatchCandidateItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    region: str
    trip_type: str
    schengen_compliant: bool
    match_score: int
    match_reasons: list[str]
    quoted_base_premium: Decimal | None = None
    quoted_gst_amount: Decimal | None = None
    quoted_total_premium: Decimal | None = None
    quote_error: str | None = None


class TrvSuggestionCreateRequest(BaseModel):
    plan_id: UUID
    valid_days: int = Field(default=30, ge=1, le=90)
    selected_addon_ids: list[UUID] = Field(default_factory=list)


class TrvSuggestionDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class TrvSuggestionResponse(BaseModel):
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


# ─── Proposals, Policies, Payments, Commissions & Endorsements (Phase 3) ────
class TrvTravelerInput(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    age: int = Field(..., ge=0, le=120)
    passport_number: str | None = Field(default=None, max_length=40)
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)


class TrvProposalCreate(BaseModel):
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None = None
    trip_type: TrvTripType
    region: TrvRegion
    destination_country: str = Field(..., min_length=2, max_length=100)
    trip_start_date: date
    trip_end_date: date
    travelers: list[TrvTravelerInput] = Field(..., min_length=1)
    selected_addon_ids: list[UUID] = Field(default_factory=list)
    documents: list[dict] = Field(default_factory=list)
    as_of: date | None = None


class TrvProposalUpdate(BaseModel):
    destination_country: str | None = Field(default=None, min_length=2, max_length=100)
    documents: list[dict] | None = None


class TrvProposalUnderwritingDecisionRequest(BaseModel):
    decision: Literal["under_review", "more_info_requested", "approved", "rejected"]
    rejection_reason: str | None = None


class TrvProposalCustomerDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class TrvProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    proposal_number: str
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    created_by_user_id: UUID | None
    trip_type: str
    region: str
    destination_country: str
    trip_start_date: date
    trip_end_date: date
    trip_days: int
    travelers: list
    selected_addons: list
    base_premium: Decimal
    addons_total: Decimal
    gst_amount: Decimal
    final_premium: Decimal
    documents: list
    underwriting_status: str
    rejection_reason: str | None
    customer_acceptance_status: str
    decline_reason: str | None
    created_at: datetime
    updated_at: datetime


class TrvPolicyIssueRequest(BaseModel):
    proposal_id: UUID
    free_look_days: int = Field(default=15, ge=0, le=30)


class TrvFreeLookCancelRequest(BaseModel):
    reason: str
    cancel_date: date | None = None


class TrvPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_number: str
    proposal_id: UUID
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    trip_type: str
    region: str
    destination_country: str
    trip_start_date: date
    trip_end_date: date
    trip_days: int
    currency: str
    sum_insured_amount: Decimal
    deductible_amount: Decimal
    travelers: list
    selected_addons: list
    total_premium: Decimal
    free_look_end_date: date | None
    status: str
    payment_status: str
    policy_documents: list
    created_at: datetime
    updated_at: datetime


class TrvPolicyPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(default="INR", max_length=10)
    payment_mode: Literal["upi", "neft", "rtgs", "card", "cash", "cheque", "online"]
    transaction_reference: str = Field(..., min_length=2, max_length=120)
    payment_date: date | None = None
    receipt_url: str | None = None
    notes: str | None = None


class TrvPolicyPaymentVerifyRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    notes: str | None = None


class TrvPolicyPaymentResponse(BaseModel):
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


class TrvCommissionResponse(BaseModel):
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


class TrvCommissionPayoutRequest(BaseModel):
    payout_reference: str = Field(..., min_length=2, max_length=120)


class TrvEndorsementCreate(BaseModel):
    endorsement_type: Literal["trip_extension", "traveler_fix", "addon_update", "other"]
    payload: dict = Field(default_factory=dict)


class TrvEndorsementDecideRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    rejection_reason: str | None = None


class TrvEndorsementResponse(BaseModel):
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


# ─── Phase 4 & 5: Claims & Analytics ────────────────────────────────────────
TrvClaimType = Literal[
    "medical",
    "evacuation",
    "trip_cancellation",
    "flight_delay",
    "baggage_loss",
    "baggage_delay",
    "passport_loss",
    "personal_liability",
]


class TrvClaimCreate(BaseModel):
    policy_id: UUID
    claim_type: TrvClaimType
    incident_date: date
    incident_country: str | None = Field(default=None, max_length=100)
    reporter_name: str = Field(..., min_length=2, max_length=200)
    reporter_relation: str = Field(..., min_length=2, max_length=60)
    claimed_amount: Decimal = Field(..., ge=Decimal("0"))


class TrvClaimDocVerifyRequest(BaseModel):
    status: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    ocr_summary: dict | None = None


class TrvClaimAdjudicateRequest(BaseModel):
    decision: Literal["approved", "partial_approved", "rejected", "query_raised"]
    approved_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    rejection_reason: str | None = None
    query_message: str | None = None
    note: str | None = None


class TrvClaimSettleRequest(BaseModel):
    settlement_reference: str = Field(..., min_length=2, max_length=120)
    note: str | None = None


class TrvClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_number: str
    policy_id: UUID
    claim_type: str
    incident_date: date
    incident_country: str | None
    reported_via: str
    reporter_name: str
    reporter_relation: str
    claimed_amount: Decimal
    deductible_applied: Decimal
    approved_amount: Decimal | None
    required_documents: list
    documents: list
    status: str
    query_message: str | None
    rejection_reason: str | None
    settlement_reference: str | None
    settled_at: datetime | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class TrvAnalyticsSummaryResponse(BaseModel):
    active_policies: int
    pending_payment_policies: int
    expired_policies: int
    cancelled_policies: int
    pending_proposals: int
    claims_by_status: dict[str, int]
    settled_claims_total: Decimal
    total_premium_active: Decimal
    commissions_accrued: Decimal
    commissions_paid: Decimal
