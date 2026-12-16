from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PlanTypeLiteral = Literal["individual", "family_floater", "senior_citizen", "top_up"]
RequirementStatusLiteral = Literal["submitted", "matched", "quoted", "closed"]
SuggestionDecisionLiteral = Literal["pending", "interested", "declined"]
PortalDecisionLiteral = Literal["interested", "declined"]
RelationLiteral = Literal["self", "spouse", "son", "daughter", "father", "mother"]


class InsPlanRequirementCreate(BaseModel):
    customer_id: UUID
    plan_type: PlanTypeLiteral
    sum_insured_wanted: Decimal = Field(..., gt=Decimal("0"))
    tenure_years: int = Field(default=1, ge=1, le=10)
    city_tier: int = Field(..., ge=1, le=3)
    budget_max: Decimal | None = Field(default=None, ge=Decimal("0"))
    member_ids: list[UUID] = Field(default_factory=list)
    notes: str | None = None


class InsPlanRequirementUpdate(BaseModel):
    plan_type: PlanTypeLiteral | None = None
    sum_insured_wanted: Decimal | None = Field(default=None, gt=Decimal("0"))
    tenure_years: int | None = Field(default=None, ge=1, le=10)
    city_tier: int | None = Field(default=None, ge=1, le=3)
    budget_max: Decimal | None = Field(default=None, ge=Decimal("0"))
    member_ids: list[UUID] | None = None
    notes: str | None = None


class InsPlanRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    contact_id: UUID | None
    customer_id: UUID
    deal_id: UUID | None
    portal_user_id: UUID | None
    plan_type: str
    sum_insured_wanted: Decimal
    tenure_years: int
    city_tier: int
    budget_max: Decimal | None
    member_ids: list[UUID]
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class InsPlanMatchPreviewRequest(BaseModel):
    rider_ids: list[UUID] = Field(default_factory=list)


class InsPlanMatchPreviewItem(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    plan_type: str
    estimated_base_premium: Decimal
    floater_discount: Decimal
    riders_total: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    breakdown_json: dict


class InsPlanSuggestRequest(BaseModel):
    plan_id: UUID
    rider_ids: list[UUID] = Field(default_factory=list)
    staff_note: str | None = None


class InsPlanSuggestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    requirement_id: UUID
    plan_id: UUID
    suggested_by_user_id: UUID | None
    estimated_base_premium: Decimal
    riders_total: Decimal
    floater_discount: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    breakdown_json: dict
    staff_note: str | None
    customer_decision: str
    valid_until: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ─── Checkpoint 2.4: Customer Portal Schemas ─────────────────────────────────
class PortalInsRequirementCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    plan_type: PlanTypeLiteral
    sum_insured_wanted: Decimal = Field(..., gt=Decimal("0"))
    tenure_years: int = Field(default=1, ge=1, le=10)
    city_tier: int = Field(..., ge=1, le=3)
    budget_max: Decimal | None = Field(default=None, ge=Decimal("0"))
    member_ids: list[UUID] = Field(default_factory=list)
    notes: str | None = None


class PortalInsMemberCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    full_name: str = Field(..., min_length=2, max_length=200)
    relation: RelationLiteral
    dob: date
    gender: str | None = Field(default=None, max_length=20)
    height_cm: int | None = Field(default=None, ge=30, le=260)
    weight_kg: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("400"))
    is_smoker: bool = False

    @model_validator(mode="after")
    def _validate_dob(self):
        if self.dob > date.today():
            raise ValueError("dob cannot be in the future")
        return self


class PortalInsConditionCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    condition_name: str = Field(..., min_length=2, max_length=200)
    since_year: int | None = Field(default=None, ge=1900, le=2100)
    on_medication: bool = False
    notes: str | None = None


class PortalInsConditionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    member_id: UUID
    condition_name: str
    since_year: int | None
    on_medication: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PortalInsMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID
    full_name: str
    relation: str
    dob: date
    gender: str | None
    height_cm: int | None
    weight_kg: Decimal | None
    is_smoker: bool
    conditions: list[PortalInsConditionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PortalCashlessHospitalSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    hospital_code: str
    city: str
    state: str
    address: str | None
    phone: str | None
    specialties: list | None


class PortalInsSuggestionPlanDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    plan_code: str
    plan_type: str
    initial_waiting_days: int
    ped_waiting_months: int
    specific_disease_waiting_months: int
    copay_percent: Decimal
    copay_from_age: int | None
    sub_limits: dict | None
    exclusions: list | None


class PortalInsSuggestionResponse(BaseModel):
    id: UUID
    requirement_id: UUID
    plan_id: UUID
    estimated_base_premium: Decimal
    riders_total: Decimal
    floater_discount: Decimal
    gst_amount: Decimal
    total_payable: Decimal
    breakdown_json: dict
    staff_note: str | None
    customer_decision: str
    valid_until: datetime | None = None
    plan: PortalInsSuggestionPlanDetails
    cashless_hospitals: list[PortalCashlessHospitalSummary] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PortalInsSuggestionRespondRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    decision: PortalDecisionLiteral
