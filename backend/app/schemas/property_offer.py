from decimal import Decimal
from typing import Literal
from datetime import datetime, timezone
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.core.timeutils import utcnow_naive


class PropertyOfferCreate(BaseModel):
    property_match_id: UUID
    offered_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    terms: str | None = Field(default=None, max_length=5000)
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def expiry_must_be_future(self):
        if self.expires_at is not None:
            if self.expires_at.tzinfo is not None:
                self.expires_at = self.expires_at.astimezone(timezone.utc).replace(tzinfo=None)
            if self.expires_at <= utcnow_naive():
                raise ValueError("Offer expiry must be in the future.")
        return self


class PropertyOfferResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: UUID
    # Offers an agency submits are not tied to a property match, so this can be empty.
    property_match_id: UUID | None = None
    parent_offer_id: UUID | None
    offered_price: Decimal
    price_frequency: str
    status: str
    offer_type: str
    terms: str | None
    response_notes: str | None
    created_by: UUID | None
    responded_by: UUID | None
    responded_at: object | None
    created_at: object
    updated_at: object
    expires_at: datetime | None = None
    owner_approved_by: UUID | None = None
    owner_approved_at: datetime | None = None
    hold_expires_at: datetime | None = None


class CompanyPropertyOfferResponse(PropertyOfferResponse):
    """An offer as the owning company sees it, including where it came from.

    Only used by company-side routes: the agency fields are never part of what customers receive.
    """

    property_id: UUID | None = None
    source_agency_id: UUID | None = None
    agency_connection_id: UUID | None = None
    agency_lead_id: UUID | None = None
    submitted_by_side: str | None = None
    version_number: int | None = None
    customer_name: str | None = None


class PropertyOfferDecision(BaseModel):
    decision: Literal["Accepted", "Rejected", "Countered", "Withdrawn"]
    response_notes: str | None = Field(default=None, max_length=5000)
    counter_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    counter_terms: str | None = Field(default=None, max_length=5000)


class WalkInOfferResponseIn(BaseModel):
    """Staff-recorded response from a walk-in customer to a Seller offer or counteroffer."""
    decision: Literal["Accepted", "Rejected", "Countered"]
    response_notes: str | None = Field(default=None, max_length=5000)
    counter_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    counter_terms: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def require_counter_price(self):
        if self.decision == "Countered" and self.counter_price is None:
            raise ValueError("counter_price is required when recording a walk-in customer counteroffer.")
        return self
