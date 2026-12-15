"""Pydantic schemas for Health Insurance Customers, Members, Conditions, and Leads (Checkpoint 2B)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RelationLiteral = Literal["self", "spouse", "son", "daughter", "father", "mother"]
KycStatusLiteral = Literal["pending", "verified", "rejected"]
LeadSourceLiteral = Literal["call", "walk_in", "website", "referral", "agency"]
LeadStatusLiteral = Literal[
    "new",
    "contacted",
    "needs_captured",
    "quote_sent",
    "proposal_started",
    "won",
    "lost",
]
OpenLeadStatusLiteral = Literal[
    "new",
    "contacted",
    "needs_captured",
    "quote_sent",
    "proposal_started",
]
LeadPriorityLiteral = Literal["low", "medium", "high", "urgent"]
ActivityTypeLiteral = Literal["call", "whatsapp", "meeting", "note"]


def mask_pan(pan: str | None) -> str | None:
    if not pan:
        return None
    clean = pan.strip()
    if len(clean) <= 4:
        return clean
    return ("*" * (len(clean) - 4)) + clean[-4:]


# ─── Customers ──────────────────────────────────────────────────────────────
class InsCustomerCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    phone: str = Field(..., min_length=6, max_length=30)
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
    source_agency_id: UUID | None = None

    @model_validator(mode="after")
    def _validate_dob(self):
        if self.dob is not None and self.dob > date.today():
            raise ValueError("dob cannot be in the future")
        return self


class InsCustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    dob: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, min_length=6, max_length=30)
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


class InsCustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    contact_id: UUID | None = None
    account_id: UUID | None = None
    deal_id: UUID | None = None
    core_lead_id: UUID | None = None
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


# ─── Members ────────────────────────────────────────────────────────────────
class InsMemberCreate(BaseModel):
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


class InsMemberUpdate(BaseModel):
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


class InsMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    created_at: datetime
    updated_at: datetime


# ─── Member Conditions ──────────────────────────────────────────────────────
class InsMemberConditionCreate(BaseModel):
    member_id: UUID
    condition_name: str = Field(..., min_length=2, max_length=200)
    since_year: int | None = Field(default=None, ge=1900, le=2100)
    on_medication: bool = False
    notes: str | None = None


class InsMemberConditionUpdate(BaseModel):
    condition_name: str | None = Field(default=None, min_length=2, max_length=200)
    since_year: int | None = Field(default=None, ge=1900, le=2100)
    on_medication: bool | None = None
    notes: str | None = None


class InsMemberConditionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    member_id: UUID
    condition_name: str
    since_year: int | None
    on_medication: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


# ─── Leads ──────────────────────────────────────────────────────────────────
class InsLeadCreate(BaseModel):
    customer_id: UUID | None = None
    source: LeadSourceLiteral = "call"
    agency_id: UUID | None = None
    assigned_to: UUID | None = None
    interested_plan_id: UUID | None = None
    sum_insured_wanted: Decimal | None = Field(default=None, gt=Decimal("0"))
    budget: Decimal | None = Field(default=None, ge=Decimal("0"))
    priority: LeadPriorityLiteral = "medium"
    next_followup_at: datetime | None = None
    member_ids: list[UUID] = Field(default_factory=list)


class InsLeadUpdate(BaseModel):
    customer_id: UUID | None = None
    source: LeadSourceLiteral | None = None
    agency_id: UUID | None = None
    assigned_to: UUID | None = None
    interested_plan_id: UUID | None = None
    sum_insured_wanted: Decimal | None = Field(default=None, gt=Decimal("0"))
    budget: Decimal | None = Field(default=None, ge=Decimal("0"))
    priority: LeadPriorityLiteral | None = None
    next_followup_at: datetime | None = None


class InsLeadStatusChange(BaseModel):
    status: LeadStatusLiteral
    lost_reason: str | None = None


class InsLeadReopenRequest(BaseModel):
    target_status: OpenLeadStatusLiteral = "contacted"
    reason: str = Field(..., min_length=3, max_length=500)


class InsLeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    contact_id: UUID | None = None
    account_id: UUID | None = None
    deal_id: UUID | None = None
    core_lead_id: UUID | None = None
    lead_number: str
    customer_id: UUID | None
    source: str
    agency_id: UUID | None
    assigned_to: UUID | None
    interested_plan_id: UUID | None
    sum_insured_wanted: Decimal | None
    budget: Decimal | None
    priority: str
    status: str
    lost_reason: str | None
    next_followup_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ─── Lead Members ───────────────────────────────────────────────────────────
class InsLeadMemberCreate(BaseModel):
    member_id: UUID


class InsLeadMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    lead_id: UUID
    member_id: UUID
    created_at: datetime
    updated_at: datetime


# ─── Lead Activities ────────────────────────────────────────────────────────
class InsLeadActivityCreate(BaseModel):
    type: ActivityTypeLiteral
    notes: str | None = None
    outcome: str | None = Field(default=None, max_length=120)
    done_at: datetime | None = None
    next_followup_at: datetime | None = None


class InsLeadActivityUpdate(BaseModel):
    type: ActivityTypeLiteral | None = None
    notes: str | None = None
    outcome: str | None = Field(default=None, max_length=120)
    done_at: datetime | None = None
    next_followup_at: datetime | None = None


class InsLeadActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    lead_id: UUID
    type: str
    notes: str | None
    outcome: str | None
    done_by: UUID | None
    done_at: datetime
    next_followup_at: datetime | None
    created_at: datetime
    updated_at: datetime
