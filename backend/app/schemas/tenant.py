import uuid

from pydantic import BaseModel, Field


class TenantCreate(BaseModel):
    name: str


class TenantResponse(BaseModel):
    id: uuid.UUID
    name: str

    class Config:
        from_attributes = True


class TenantCompanyUpdate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)


class TenantCompanyResponse(BaseModel):
    id: str
    name: str
    industry: str
    business_type: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    address: str | None = None
    logo_url: str | None = None
