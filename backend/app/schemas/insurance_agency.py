"""Pydantic schemas for Partner Agency Health Insurance routes (Checkpoint 2C)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.insurance_crm import (
    ActivityTypeLiteral,
    KycStatusLiteral,
    LeadPriorityLiteral,
    LeadStatusLiteral,
    RelationLiteral,
    mask_pan,
)


# ─── Available Plans ────────────────────────────────────────────────────────
class AgencyInsPlanResponse(BaseModel):
    plan_id: UUID
    company_tenant_id: UUID
    company_name: str
    company_agency_connection_id: UUID
    name: str
    plan_code: str
    plan_type: str
    min_entry_age: int
    max_entry_age: int
    sum_insured_options: list
    tenure_options: list
    copay_percent: Decimal
    gst_percent: Decimal
    first_year_percent: Decimal
    renewal_percent: Decimal
    effective_from: date
    effective_to: date | None


# ─── Agency Customers ───────────────────────────────────────────────────────
class AgencyInsCustomerCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    connection_id: UUID | None = None
    full_name: str = Field(..., min_length=2, max_length=200)
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(..., min_length=6, max_length=30)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=20)
    city_tier: int | None = Field(default=None, ge=1, le=3)
    pan: str | None = Field(default=None, max_length=20)
    id_type: str | None = Field(default=None, max_length=40)
    id_number: str | None = Field(default=None, max_length=40)
    kyc_status: KycStatusLiteral = "pending"

    @model_validator(mode="after")
    def _validate_dob(self):
        if self.dob is not None and self.dob > date.today():
            raise ValueError("dob cannot be in the future")
        return self


class AgencyInsCustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    phone: str | None | None = Field(default=None, min_length=6, max_length=30)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=20)
    city_tier: int | None = Field(default=None, ge=1, le=3)
    pan: str | None = Field(default=None, max_length=20)
    id_type: str | None = Field(default=None, max_length=40)
    id_number: str | None = Field(default=None, max_length=40)
    kyc_status: KycStatusLiteral | None = None

    @model_validator(mode="after")
    def _validate_dob(self):
        if self.dob is not None and self.dob > date.today():
            raise ValueError("dob cannot be in the future")
        return self


class AgencyInsCustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    full_name: str
    dob: date | None
    gender: str | None
    phone: str | None
    email: str | None
    address: str | None
    city: str | None
    state: str | None
    pincode: str | None
    city_tier: int | None
    pan: str | None
    id_type: str | None
    id_number_masked: str | None
    kyc_status: str
    source_agency_id: UUID | None
    source_user_id: UUID | None
    created_at: datetime
    updated_at: datetime

    @field_validator("pan", mode="before")
    @classmethod
    def _mask_pan_field(cls, v: str | None) -> str | None:
        return mask_pan(v)


# ─── Agency Members (NO medical details exposed) ────────────────────────────
class AgencyInsMemberCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_id: UUID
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


class AgencyInsMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    relation: RelationLiteral | None = None
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    height_cm: int | None = Field(default=None, ge=30, le=260)
    weight_kg: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("400"))
    is_smoker: bool | None = None

    @model_validator(mode="after")
    def _validate_dob(self):
        if self.dob is not None and self.dob > date.today():
            raise ValueError("dob cannot be in the future")
        return self


class AgencyInsMemberResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    customer_id: UUID
    full_name: str
    relation: str
    dob: date
    gender: str | None
    height_cm: int | None
    weight_kg: Decimal | None
    is_smoker: bool
    has_declared_conditions: bool
    conditions_count: int
    created_at: datetime
    updated_at: datetime


# ─── Agency Leads ───────────────────────────────────────────────────────────
class AgencyInsLeadCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    connection_id: UUID | None = None
    customer_id: UUID | None = None
    interested_plan_id: UUID
    sum_insured_wanted: Decimal | None = Field(default=None, gt=Decimal("0"))
    budget: Decimal | None = Field(default=None, ge=Decimal("0"))
    priority: LeadPriorityLiteral = "medium"
    next_followup_at: datetime | None = None
    member_ids: list[UUID] = Field(default_factory=list)


class AgencyInsLeadUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sum_insured_wanted: Decimal | None = Field(default=None, gt=Decimal("0"))
    budget: Decimal | None = Field(default=None, ge=Decimal("0"))
    priority: LeadPriorityLiteral | None = None
    next_followup_at: datetime | None = None


class AgencyInsLeadStatusChange(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: LeadStatusLiteral
    lost_reason: str | None = None


class AgencyInsLeadActivityCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: ActivityTypeLiteral
    notes: str | None = None
    outcome: str | None = Field(default=None, max_length=120)
    done_at: datetime | None = None
    next_followup_at: datetime | None = None
