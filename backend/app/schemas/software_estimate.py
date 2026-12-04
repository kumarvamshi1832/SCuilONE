
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from typing import Annotated


EstimateStatus = Literal[
    "Draft",
    "Sent",
    "Accepted",
    "Rejected",
    "Expired",
    "Withdrawn",
]


CurrencyCode = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Z]{3}$"),
]


class SoftwareEstimateItemCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=200)
    description: str | None = None

    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)

    discount_percent: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    tax_percent: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    sort_order: int = Field(default=0, ge=0)


class SoftwareEstimateItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    estimate_id: UUID
    item_name: str
    description: str | None
    quantity: Decimal
    unit_price: Decimal
    discount_percent: Decimal
    tax_percent: Decimal
    line_subtotal: Decimal
    line_discount: Decimal
    line_tax: Decimal
    line_total: Decimal
    sort_order: int
    created_at: datetime
    updated_at: datetime


class SoftwareEstimateCreate(BaseModel):
    software_requirement_id: UUID

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None

    assigned_to: UUID | None = None

    estimate_number: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
    )

    billing_type: Literal["Fixed Price", "Time & Material", "Monthly Retainer"] = "Fixed Price"
    hourly_rate: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    retainer_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    included_hours: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    overage_hourly_rate: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    billing_cycle: Literal["Monthly", "Quarterly", "Annual"] | None = None
    unused_hours_policy: Literal["Expire", "Carry Forward"] | None = None

    currency: CurrencyCode = "INR"
    issue_date: date = Field(default_factory=date.today)
    expiry_date: date | None = None

    status: EstimateStatus = "Draft"

    discount_amount: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    terms_and_conditions: str | None = None
    notes: str | None = None

    items: list[SoftwareEstimateItemCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.billing_type == "Time & Material":
            if self.hourly_rate is None:
                raise ValueError("hourly_rate is required for Time & Material estimates")
            if self.retainer_amount is not None or self.billing_cycle is not None or self.included_hours is not None or self.overage_hourly_rate is not None or self.unused_hours_policy is not None:
                raise ValueError("Retainer fields are only applicable to Monthly Retainer estimates")
        elif self.billing_type == "Fixed Price":
            if self.hourly_rate is not None:
                raise ValueError("hourly_rate is only applicable to Time & Material estimates")
            if self.retainer_amount is not None or self.billing_cycle is not None or self.included_hours is not None or self.overage_hourly_rate is not None or self.unused_hours_policy is not None:
                raise ValueError("Retainer fields are only applicable to Monthly Retainer estimates")
        elif self.billing_type == "Monthly Retainer":
            if self.hourly_rate is not None:
                raise ValueError("hourly_rate is not used for Monthly Retainer estimates; use overage_hourly_rate instead")
            if self.retainer_amount is None:
                raise ValueError("retainer_amount > 0 is required for Monthly Retainer estimates")
            if self.billing_cycle is None:
                raise ValueError("billing_cycle is required for Monthly Retainer estimates")
            if self.unused_hours_policy is None:
                self.unused_hours_policy = "Expire"
        if self.expiry_date and self.expiry_date < self.issue_date:
            raise ValueError("Expiry date cannot be before issue date")
        return self


class SoftwareEstimateUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    assigned_to: UUID | None = None

    billing_type: Literal["Fixed Price", "Time & Material", "Monthly Retainer"] | None = None
    hourly_rate: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    retainer_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    included_hours: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    overage_hourly_rate: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    billing_cycle: Literal["Monthly", "Quarterly", "Annual"] | None = None
    unused_hours_policy: Literal["Expire", "Carry Forward"] | None = None

    currency: CurrencyCode | None = None
    issue_date: date | None = None
    expiry_date: date | None = None

    status: EstimateStatus | None = None

    discount_amount: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    terms_and_conditions: str | None = None
    notes: str | None = None

    items: list[SoftwareEstimateItemCreate] | None = Field(
        default=None,
        min_length=1,
    )


class SoftwareEstimateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    created_by: UUID | None
    software_requirement_id: UUID
    revision_number: int = 1
    parent_estimate_id: UUID | None = None
    deal_id: UUID | None = None
    lead_id: UUID | None
    account_id: UUID | None
    contact_id: UUID | None
    assigned_to: UUID | None

    estimate_number: str
    title: str
    description: str | None

    currency: str
    billing_type: str
    hourly_rate: Decimal | None
    retainer_amount: Decimal | None = None
    included_hours: Decimal | None = None
    overage_hourly_rate: Decimal | None = None
    billing_cycle: str | None = None
    unused_hours_policy: str | None = None
    issue_date: date
    expiry_date: date | None

    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal

    status: str
    terms_and_conditions: str | None
    notes: str | None

    created_at: datetime
    updated_at: datetime

    items: list[SoftwareEstimateItemResponse] = Field(default_factory=list)
