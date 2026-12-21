from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

T = TypeVar("T")

PlanTypeLiteral = Literal["individual", "family_floater", "senior_citizen", "top_up"]
PlanStatusLiteral = Literal["draft", "active", "retired"]
RiderPremiumTypeLiteral = Literal["flat", "percent"]


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# ─── Insurer Profile ────────────────────────────────────────────────────────
class InsurerProfileUpsert(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=200)
    irdai_registration_no: str = Field(..., min_length=2, max_length=80)
    claims_phone: str | None = Field(default=None, max_length=30)
    claims_email: str | None = Field(default=None, max_length=255)
    grievance_email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    gst_number: str | None = Field(default=None, max_length=40)


class InsurerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    company_name: str
    irdai_registration_no: str
    claims_phone: str | None
    claims_email: str | None
    grievance_email: str | None
    address: str | None
    gst_number: str | None
    created_at: datetime
    updated_at: datetime


# ─── Plans ──────────────────────────────────────────────────────────────────
class InsPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plan_code: str = Field(..., min_length=2, max_length=60)
    plan_type: PlanTypeLiteral
    min_entry_age: int = Field(default=18, ge=0, le=120)
    max_entry_age: int = Field(default=65, ge=0, le=120)
    sum_insured_options: list[Decimal] = Field(default_factory=list)
    tenure_options: list[int] = Field(default_factory=lambda: [1])
    initial_waiting_days: int = Field(default=30, ge=0)
    ped_waiting_months: int = Field(default=36, ge=0)
    specific_disease_waiting_months: int = Field(default=24, ge=0)
    copay_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    copay_from_age: int | None = Field(default=None, ge=0, le=120)
    room_rent_cap_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    icu_cap_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    proportionate_deduction: bool = True
    proportionate_categories: list[str] | None = None
    floater_discount_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    gst_percent: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("100"))
    deductible_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    sub_limits: dict | None = None
    exclusions: list[str] | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_ages_and_dates(self):
        if self.min_entry_age > self.max_entry_age:
            raise ValueError("min_entry_age must be <= max_entry_age")
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("effective_from must be <= effective_to")
        return self


class InsPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    plan_code: str | None = Field(default=None, min_length=2, max_length=60)
    plan_type: PlanTypeLiteral | None = None
    min_entry_age: int | None = Field(default=None, ge=0, le=120)
    max_entry_age: int | None = Field(default=None, ge=0, le=120)
    sum_insured_options: list[Decimal] | None = None
    tenure_options: list[int] | None = None
    initial_waiting_days: int | None = Field(default=None, ge=0)
    ped_waiting_months: int | None = Field(default=None, ge=0)
    specific_disease_waiting_months: int | None = Field(default=None, ge=0)
    copay_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    copay_from_age: int | None = Field(default=None, ge=0, le=120)
    room_rent_cap_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    icu_cap_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    proportionate_deduction: bool | None = None
    proportionate_categories: list[str] | None = None
    floater_discount_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    gst_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    deductible_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    sub_limits: dict | None = None
    exclusions: list[str] | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    is_active: bool | None = None


class InsPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    plan_code: str
    plan_type: str
    status: str
    min_entry_age: int
    max_entry_age: int
    sum_insured_options: list
    tenure_options: list
    initial_waiting_days: int
    ped_waiting_months: int
    specific_disease_waiting_months: int
    copay_percent: Decimal
    copay_from_age: int | None
    room_rent_cap_percent: Decimal | None
    icu_cap_percent: Decimal | None
    proportionate_deduction: bool
    proportionate_categories: list | None
    floater_discount_percent: Decimal
    gst_percent: Decimal
    deductible_amount: Decimal
    sub_limits: dict | None
    exclusions: list | None
    effective_from: date | None
    effective_to: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Riders ─────────────────────────────────────────────────────────────────
class InsPlanRiderCreate(BaseModel):
    plan_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    premium_type: RiderPremiumTypeLiteral = "flat"
    premium_value: Decimal = Field(..., ge=Decimal("0"))
    min_age: int | None = Field(default=None, ge=0, le=120)
    max_age: int | None = Field(default=None, ge=0, le=120)
    is_mandatory: bool = False
    is_active: bool = True

    @model_validator(mode="after")
    def _validate(self):
        if self.min_age is not None and self.max_age is not None and self.min_age > self.max_age:
            raise ValueError("min_age must be <= max_age")
        if self.premium_type == "percent" and self.premium_value > Decimal("100"):
            raise ValueError("Percentage rider premium_value must be <= 100")
        return self


class InsPlanRiderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    premium_type: RiderPremiumTypeLiteral | None = None
    premium_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    min_age: int | None = Field(default=None, ge=0, le=120)
    max_age: int | None = Field(default=None, ge=0, le=120)
    is_mandatory: bool | None = None
    is_active: bool | None = None


class InsPlanRiderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    name: str
    premium_type: str
    premium_value: Decimal
    min_age: int | None
    max_age: int | None
    is_mandatory: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Premium Rates ──────────────────────────────────────────────────────────
class InsPremiumRateCreate(BaseModel):
    plan_id: UUID
    age_min: int = Field(..., ge=0, le=120)
    age_max: int = Field(..., ge=0, le=120)
    city_tier: int = Field(..., ge=1, le=3)
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    tenure_years: int = Field(..., ge=1, le=10)
    base_premium: Decimal = Field(..., ge=Decimal("0"))
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_ages(self):
        if self.age_min > self.age_max:
            raise ValueError("age_min must be <= age_max")
        return self


class InsPremiumRateUpdate(BaseModel):
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    city_tier: int | None = Field(default=None, ge=1, le=3)
    sum_insured: Decimal | None = Field(default=None, gt=Decimal("0"))
    tenure_years: int | None = Field(default=None, ge=1, le=10)
    base_premium: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_active: bool | None = None


class InsPremiumRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    plan_id: UUID
    age_min: int
    age_max: int
    city_tier: int
    sum_insured: Decimal
    tenure_years: int
    base_premium: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Hospital Network ───────────────────────────────────────────────────────
class InsHospitalCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    hospital_code: str = Field(..., min_length=2, max_length=60)
    city: str = Field(..., min_length=1, max_length=100)
    state: str = Field(..., min_length=1, max_length=100)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    is_cashless: bool = True
    specialties: list[str] | None = None
    empanelled_from: date | None = None
    is_active: bool = True


class InsHospitalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    hospital_code: str | None = Field(default=None, min_length=2, max_length=60)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    is_cashless: bool | None = None
    specialties: list[str] | None = None
    empanelled_from: date | None = None
    is_active: bool | None = None


class InsHospitalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    hospital_code: str
    city: str
    state: str
    address: str | None
    phone: str | None
    is_cashless: bool
    specialties: list | None
    empanelled_from: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Agency Plan Commissions ────────────────────────────────────────────────
class InsCommissionCreate(BaseModel):
    company_agency_connection_id: UUID
    plan_id: UUID
    first_year_percent: Decimal = Field(..., ge=Decimal("0"), le=Decimal("100"))
    renewal_percent: Decimal = Field(..., ge=Decimal("0"), le=Decimal("100"))
    effective_from: date
    effective_to: date | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_dates(self):
        if self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("effective_from must be <= effective_to")
        return self


class InsCommissionUpdate(BaseModel):
    first_year_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    renewal_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    effective_from: date | None = None
    effective_to: date | None = None
    is_active: bool | None = None


class InsCommissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    company_agency_connection_id: UUID
    plan_id: UUID
    first_year_percent: Decimal
    renewal_percent: Decimal
    effective_from: date
    effective_to: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ─── Side-by-Side Plan Comparison ──────────────────────────────────────────
class PlanCompareRequest(BaseModel):
    plan_ids: list[UUID] = Field(..., min_length=2, max_length=3)
    member_ids: list[UUID] = Field(..., min_length=1)
    city_tier: int = Field(..., ge=1, le=3)
    sum_insured: Decimal = Field(..., gt=Decimal("0"))
    tenure_years: int = Field(..., ge=1, le=10)
    selected_rider_ids: list[UUID] | None = None
    city: str | None = Field(default=None, max_length=100)
    as_of: date | None = None


class PlanCompareItem(BaseModel):
    plan_id: UUID
    plan_code: str | None = None
    plan_name: str | None = None
    plan_type: str | None = None
    status: str | None = None
    estimated_base_premium: Decimal | None = None
    floater_discount: Decimal | None = None
    riders_total: Decimal | None = None
    gst_amount: Decimal | None = None
    total_payable: Decimal | None = None
    breakdown_json: dict | None = None
    room_rent_cap_percent: Decimal | None = None
    icu_cap_percent: Decimal | None = None
    copay_percent: Decimal | None = None
    copay_from_age: int | None = None
    deductible_amount: Decimal | None = None
    initial_waiting_days: int | None = None
    ped_waiting_months: int | None = None
    specific_disease_waiting_months: int | None = None
    cashless_hospital_count: int = 0
    error: str | None = None


class PlanCompareResponse(BaseModel):
    city: str | None = None
    city_tier: int
    sum_insured: Decimal
    tenure_years: int
    items: list[PlanCompareItem]


# ─── Plan Subscribers / Customers List ──────────────────────────────────────
class PlanCustomerItem(BaseModel):
    policy_id: UUID
    policy_number: str
    policy_status: str
    payment_status: str
    customer_id: UUID
    customer_name: str
    customer_email: str | None = None
    agency_id: UUID | None = None
    sum_insured: Decimal
    total_premium: Decimal
    start_date: date
    end_date: date
