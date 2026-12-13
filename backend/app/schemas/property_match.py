from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PropertyMatchCreate(BaseModel):
    buyer_requirement_id: UUID
    property_id: UUID
    assigned_to: UUID | None = None


class PropertyMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    buyer_requirement_id: UUID
    property_id: UUID
    assigned_to: UUID | None
    created_by: UUID | None
    status: str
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
    property_primary_image_url: str | None = None
    created_at: datetime
    updated_at: datetime
