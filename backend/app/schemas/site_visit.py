from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


SiteVisitStatus = Literal[
    "Requested", "Scheduled", "Completed", "Cancelled", "Rescheduled", "No-show"
]
SiteVisitOutcome = Literal[
    "Interested", "Follow-up Required", "Not Interested", "Negotiation", "Other"
]
InterestLevel = Literal["Interested", "Maybe", "Not Interested", "High", "Medium", "Low"]


class SiteVisitCreate(BaseModel):
    property_match_id: UUID
    scheduled_start: datetime
    scheduled_end: datetime
    assigned_to: UUID | None = None
    visit_instructions: str | None = Field(default=None, max_length=3000)
    notify_customer: bool = False

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be after scheduled_start.")
        return self


class SiteVisitUpdate(BaseModel):
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    assigned_to: UUID | None = None
    status: SiteVisitStatus | None = None
    outcome: SiteVisitOutcome | None = None
    buyer_feedback: str | None = Field(default=None, max_length=5000)
    interest_level: InterestLevel | None = None
    follow_up_required: bool | None = None
    follow_up_date: datetime | None = None
    cancellation_reason: str | None = Field(default=None, max_length=2000)
    visit_instructions: str | None = Field(default=None, max_length=3000)

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.scheduled_start is not None and self.scheduled_end is not None:
            if self.scheduled_end <= self.scheduled_start:
                raise ValueError("scheduled_end must be after scheduled_start.")
        return self


class RelatedDealSummary(BaseModel):
    id: UUID
    name: str
    stage: str
    amount: float | None = None


class RelatedTransactionSummary(BaseModel):
    kind: Literal["Booking", "Rental", "Offer"]
    id: UUID
    title: str
    status: str
    amount: float | None = None
    route: str


class SiteVisitResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    property_match_id: UUID | None = None
    property_id: UUID | None = None
    assigned_to: UUID | None = None
    created_by: UUID | None = None
    scheduled_start: datetime
    scheduled_end: datetime
    status: SiteVisitStatus
    outcome: SiteVisitOutcome | None = None
    buyer_feedback: str | None = None
    interest_level: InterestLevel | None = None
    follow_up_required: bool
    follow_up_date: datetime | None = None
    cancellation_reason: str | None = None
    visit_instructions: str | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_email: str | None = None
    customer_lead_status: str | None = None
    customer_source_label: str | None = None
    contact_id: UUID | None = None
    lead_id: UUID | None = None
    account_id: UUID | None = None
    company_approval_status: str | None = None
    agency_feedback: str | None = None
    company_feedback: str | None = None
    customer_rating: int | None = None
    customer_portal_feedback: str | None = None
    customer_decision: str | None = None
    photo_count: int = 0
    property_name: str | None = None
    property_unit_number: str | None = None
    property_address: str | None = None
    property_city: str | None = None
    property_state: str | None = None
    property_postal_code: str | None = None
    property_price: float | None = None
    property_bedrooms: int | None = None
    property_area: float | None = None
    property_area_unit: str | None = None
    property_type: str | None = None
    property_status: str | None = None
    property_primary_image_url: str | None = None
    related_deal: RelatedDealSummary | None = None
    related_transaction: RelatedTransactionSummary | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SiteVisitImageResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    site_visit_id: UUID
    uploaded_by: UUID | None = None
    image_url: str
    public_id: str
    caption: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
