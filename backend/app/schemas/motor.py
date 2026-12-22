"""Pydantic v2 schemas for Motor / Vehicle Insurance."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

MotorVehicleType = Literal["two_wheeler", "private_car", "commercial"]
MotorCoverType = Literal["third_party", "own_damage", "comprehensive"]
MotorFuelType = Literal["petrol", "diesel", "cng", "electric", "hybrid"]
MotorZone = Literal["zone_a", "zone_b"]
MotorAddonCode = Literal[
    "zero_dep",
    "engine_protect",
    "rsa",
    "consumables",
    "return_to_invoice",
    "pa_owner_driver",
]
MotorAddonPricingType = Literal["fixed", "percent_of_idv"]


class MotorPaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# ─── Plans ──────────────────────────────────────────────────────────────────
class MotorPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plan_code: str = Field(..., min_length=2, max_length=60)
    vehicle_type: MotorVehicleType
    cover_type: MotorCoverType
    gst_percent: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("100"))
    compulsory_deductible: Decimal = Field(default=Decimal("1000.00"), ge=Decimal("0"))
    zero_dep_available: bool = False
    pa_owner_driver_cover: Decimal = Field(default=Decimal("1500000.00"), ge=Decimal("0"))
    exclusions: list[str] | None = None


class MotorPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    vehicle_type: MotorVehicleType | None = None
    cover_type: MotorCoverType | None = None
    gst_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    compulsory_deductible: Decimal | None = Field(default=None, ge=Decimal("0"))
    zero_dep_available: bool | None = None
    pa_owner_driver_cover: Decimal | None = Field(default=None, ge=Decimal("0"))
    exclusions: list[str] | None = None
    is_active: bool | None = None


class MotorPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    plan_code: str
    status: str
    vehicle_type: str
    cover_type: str
    gst_percent: Decimal
    compulsory_deductible: Decimal
    zero_dep_available: bool
    pa_owner_driver_cover: Decimal
    exclusions: list | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Rates ──────────────────────────────────────────────────────────────────
class MotorPlanRateCreate(BaseModel):
    plan_id: UUID
    vehicle_type: MotorVehicleType
    fuel_type: MotorFuelType
    cc_min: int = Field(..., ge=0)
    cc_max: int = Field(..., ge=0)
    vehicle_age_min: int = Field(..., ge=0)
    vehicle_age_max: int = Field(..., ge=0)
    zone: MotorZone
    tp_base_premium: Decimal = Field(..., ge=Decimal("0"))
    od_rate_percent: Decimal = Field(..., ge=Decimal("0"), le=Decimal("100"))


class MotorPlanRateUpdate(BaseModel):
    cc_min: int | None = Field(default=None, ge=0)
    cc_max: int | None = Field(default=None, ge=0)
    vehicle_age_min: int | None = Field(default=None, ge=0)
    vehicle_age_max: int | None = Field(default=None, ge=0)
    tp_base_premium: Decimal | None = Field(default=None, ge=Decimal("0"))
    od_rate_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    is_active: bool | None = None


class MotorPlanRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    vehicle_type: str
    fuel_type: str
    cc_min: int
    cc_max: int
    vehicle_age_min: int
    vehicle_age_max: int
    zone: str
    tp_base_premium: Decimal
    od_rate_percent: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Add-ons ────────────────────────────────────────────────────────────────
class MotorPlanAddonCreate(BaseModel):
    plan_id: UUID
    name: str = Field(..., min_length=2, max_length=150)
    addon_code: MotorAddonCode
    pricing_type: MotorAddonPricingType
    pricing_value: Decimal = Field(..., ge=Decimal("0"))
    is_mandatory: bool = False


class MotorPlanAddonUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    pricing_type: MotorAddonPricingType | None = None
    pricing_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_mandatory: bool | None = None
    is_active: bool | None = None


class MotorPlanAddonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    name: str
    addon_code: str
    pricing_type: str
    pricing_value: Decimal
    is_mandatory: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Quote & Compare ────────────────────────────────────────────────────────
class MotorQuoteRequest(BaseModel):
    plan_id: UUID
    vehicle_type: MotorVehicleType
    fuel_type: MotorFuelType
    engine_cc: int = Field(..., ge=0)
    manufacturing_year: int = Field(..., ge=1950, le=2100)
    zone: MotorZone
    idv_amount: Decimal = Field(..., ge=Decimal("0"))
    ncb_percent: int = Field(default=0)
    selected_addon_ids: list[UUID] = Field(default_factory=list)
    as_of: date | None = None


class MotorQuoteResponse(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    vehicle_type: str
    cover_type: str
    fuel_type: str
    zone: str
    engine_cc: int
    vehicle_age: int
    idv_amount: Decimal
    ncb_percent: int
    tp_premium: Decimal
    od_premium: Decimal
    ncb_discount_amount: Decimal
    addons_total: Decimal
    taxable_amount: Decimal
    gst_percent: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    selected_addons: list[dict] = Field(default_factory=list)


class MotorPlanCompareRequest(BaseModel):
    plan_ids: list[UUID] = Field(..., min_length=2, max_length=3)
    vehicle_type: MotorVehicleType
    fuel_type: MotorFuelType
    engine_cc: int = Field(..., ge=0)
    manufacturing_year: int = Field(..., ge=1950, le=2100)
    zone: MotorZone
    idv_amount: Decimal = Field(..., ge=Decimal("0"))
    ncb_percent: int = Field(default=0)
    as_of: date | None = None


class MotorPlanCompareItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    status: str
    vehicle_type: str
    cover_type: str
    compulsory_deductible: Decimal
    zero_dep_available: bool
    pa_owner_driver_cover: Decimal
    addons_count: int
    tp_premium: Decimal | None = None
    od_premium: Decimal | None = None
    ncb_discount_amount: Decimal | None = None
    addons_total: Decimal | None = None
    gst_percent: Decimal | None = None
    gst_amount: Decimal | None = None
    total_payable: Decimal | None = None
    error: str | None = None


class MotorPlanCompareResponse(BaseModel):
    items: list[MotorPlanCompareItem]


# ─── Plan Customers ─────────────────────────────────────────────────────────
class MotorPlanCustomerItem(BaseModel):
    policy_id: UUID
    policy_number: str
    policy_status: str
    payment_status: str
    customer_id: UUID
    customer_name: str
    customer_email: str | None = None
    agency_id: UUID | None = None
    registration_number: str
    idv_amount: Decimal
    annual_premium: Decimal
    start_date: date
    end_date: date


# ─── Requirements, Match Preview & Suggestions ──────────────────────────────
class MotorRequirementCreate(BaseModel):
    customer_id: UUID | None = None
    vehicle_type: MotorVehicleType
    fuel_type: MotorFuelType
    cover_type: MotorCoverType
    registration_number: str | None = Field(default=None, max_length=40)
    make_model: str = Field(..., min_length=2, max_length=200)
    manufacturing_year: int = Field(..., ge=1950, le=2100)
    engine_cc: int = Field(..., ge=0)
    zone: MotorZone
    expected_idv: Decimal = Field(..., ge=Decimal("0"))
    previous_ncb_percent: int = Field(default=0, ge=0, le=50)
    notes: str | None = None


class MotorRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_number: str
    customer_id: UUID
    source: str
    vehicle_type: str
    fuel_type: str
    cover_type: str
    registration_number: str | None
    make_model: str
    manufacturing_year: int
    engine_cc: int
    zone: str
    expected_idv: Decimal
    previous_ncb_percent: int
    notes: str | None
    status: str
    linked_proposal_id: UUID | None
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class MotorMatchCandidateItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    cover_type: str
    match_score: int
    match_reasons: list[str]
    quoted_base_premium: Decimal | None = None
    quoted_gst_amount: Decimal | None = None
    quoted_total_premium: Decimal | None = None
    quote_error: str | None = None


class MotorSuggestionCreateRequest(BaseModel):
    plan_id: UUID
    valid_days: int = Field(default=30, ge=1, le=90)
    selected_addon_ids: list[UUID] = Field(default_factory=list)


class MotorSuggestionDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class MotorSuggestionResponse(BaseModel):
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


# ─── Proposals (Phase 3) ────────────────────────────────────────────────────
class MotorProposalCreate(BaseModel):
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None = None
    vehicle_type: MotorVehicleType
    fuel_type: MotorFuelType
    registration_number: str = Field(..., min_length=2, max_length=40)
    chassis_number: str | None = Field(default=None, max_length=80)
    engine_number: str | None = Field(default=None, max_length=80)
    make_model: str = Field(..., min_length=2, max_length=200)
    manufacturing_year: int = Field(..., ge=1950, le=2100)
    engine_cc: int = Field(..., ge=0)
    zone: MotorZone
    idv_amount: Decimal = Field(..., ge=Decimal("0"))
    ncb_percent: int = Field(default=0)
    selected_addon_ids: list[UUID] = Field(default_factory=list)
    documents: list[dict] = Field(default_factory=list)
    as_of: date | None = None


class MotorProposalUpdate(BaseModel):
    registration_number: str | None = Field(default=None, min_length=2, max_length=40)
    make_model: str | None = Field(default=None, min_length=2, max_length=200)
    documents: list[dict] | None = None


class MotorProposalUnderwritingDecisionRequest(BaseModel):
    decision: Literal["under_review", "more_info_requested", "approved", "rejected"]
    rejection_reason: str | None = None


class MotorProposalCustomerDecisionRequest(BaseModel):
    decision: Literal["accepted", "declined"]
    decline_reason: str | None = None


class MotorProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    proposal_number: str
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    created_by_user_id: UUID | None
    vehicle_type: str
    fuel_type: str
    registration_number: str
    chassis_number_masked: str | None
    engine_number_masked: str | None
    make_model: str
    manufacturing_year: int
    engine_cc: int
    zone: str
    idv_amount: Decimal
    ncb_percent: int
    selected_addons: list
    tp_premium: Decimal
    od_premium: Decimal
    ncb_discount_amount: Decimal
    addons_total: Decimal
    gst_amount: Decimal
    final_annual_premium: Decimal
    documents: list
    underwriting_status: str
    rejection_reason: str | None
    customer_acceptance_status: str
    decline_reason: str | None
    created_at: datetime
    updated_at: datetime


# ─── Policies, Payments, Endorsements & Commissions (Phase 3) ───────────────
class MotorPolicyIssueRequest(BaseModel):
    proposal_id: UUID
    start_date: date | None = None
    exclusions: list[str] | None = None


class MotorPolicyVerifyPaymentRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    rejection_reason: str | None = None


class MotorFreeLookCancelRequest(BaseModel):
    reason: str
    cancel_date: date | None = None


class MotorPolicyRenewRequest(BaseModel):
    renewal_date: date | None = None
    idv_amount: Decimal | None = Field(default=None, ge=Decimal("0"))


class MotorPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    policy_number: str
    proposal_id: UUID
    renewal_of_policy_id: UUID | None
    customer_id: UUID
    plan_id: UUID
    agency_id: UUID | None
    vehicle_type: str
    fuel_type: str
    cover_type: str
    registration_number: str
    chassis_number_masked: str | None
    engine_number_masked: str | None
    make_model: str
    manufacturing_year: int
    engine_cc: int
    zone: str
    idv_amount: Decimal
    ncb_percent: int
    compulsory_deductible: Decimal
    selected_addons: list
    exclusions: list | None
    annual_premium: Decimal
    start_date: date
    end_date: date
    free_look_end_date: date | None
    grace_period_end_date: date | None
    status: str
    payment_status: str
    policy_documents: list
    created_at: datetime
    updated_at: datetime


class MotorPolicyPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(default="INR", max_length=10)
    payment_mode: Literal["upi", "neft", "rtgs", "card", "cash", "cheque", "online"]
    transaction_reference: str = Field(..., min_length=2, max_length=120)
    payment_date: date | None = None
    receipt_url: str | None = None
    notes: str | None = None


class MotorPolicyPaymentVerifyRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    notes: str | None = None


class MotorPolicyPaymentResponse(BaseModel):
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


class MotorEndorsementCreate(BaseModel):
    endorsement_type: Literal["ownership_transfer", "ncb_correction", "addon_update", "contact_update", "other"]
    payload: dict = Field(default_factory=dict)


class MotorEndorsementDecideRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    rejection_reason: str | None = None


class MotorEndorsementResponse(BaseModel):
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


class MotorCommissionLedgerResponse(BaseModel):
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


class MotorCommissionPayoutRequest(BaseModel):
    payout_reference: str = Field(..., min_length=2, max_length=120)


# ─── Claims & KPI Analytics (Phases 4 & 5) ──────────────────────────────────
MotorClaimType = Literal["accident", "theft", "third_party", "natural_calamity"]


class MotorClaimCreate(BaseModel):
    policy_id: UUID
    claim_type: MotorClaimType
    reporter_name: str = Field(..., min_length=2, max_length=200)
    reporter_relation: str = Field(..., min_length=2, max_length=60)
    reporter_email: str | None = Field(default=None, max_length=255)
    incident_date: date
    incident_location: str | None = Field(default=None, max_length=255)
    incident_description: str | None = None
    garage_name: str | None = Field(default=None, max_length=200)
    is_cashless: bool = False
    estimated_repair_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    depreciation_deduction: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class MotorClaimDocVerifyRequest(BaseModel):
    status: Literal["verified", "rejected"]
    rejection_reason: str | None = None
    ocr_summary: dict | None = None


class MotorClaimQueryRequest(BaseModel):
    query_message: str = Field(..., min_length=3)


class MotorClaimAdjudicateRequest(BaseModel):
    decision: Literal["under_review", "approved", "rejected"]
    approved_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    rejection_reason: str | None = None
    note: str | None = None


class MotorClaimSettleRequest(BaseModel):
    settlement_reference: str = Field(..., min_length=2, max_length=120)
    note: str | None = None


class MotorClaimHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_id: UUID
    from_status: str | None
    to_status: str
    changed_by_user_id: UUID | None
    note: str | None
    created_at: datetime


class MotorClaimResponse(BaseModel):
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
    incident_date: date
    incident_location: str | None
    incident_description: str | None
    garage_name: str | None
    is_cashless: bool
    estimated_repair_amount: Decimal
    depreciation_deduction: Decimal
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


class MotorAnalyticsSummaryResponse(BaseModel):
    active_policies: int
    pending_payment_policies: int
    grace_period_policies: int
    lapsed_policies: int
    total_idv_active: Decimal
    total_annual_premium_active: Decimal
    pending_underwriting: int
    open_claims: int
    settled_claims_amount: Decimal
