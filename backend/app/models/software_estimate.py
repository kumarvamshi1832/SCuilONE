from typing import TYPE_CHECKING
from app.core.timeutils import utcnow_naive

if TYPE_CHECKING:
    from app.models.software_estimate_item import SoftwareEstimateItem
import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base


class SoftwareEstimate(Base):


    items: Mapped[list["SoftwareEstimateItem"]] = relationship(
    "SoftwareEstimateItem",
    back_populates="estimate",
    cascade="all, delete-orphan",
    order_by="SoftwareEstimateItem.sort_order",
)
    
    __tablename__ = "software_estimates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id"),
        nullable=False,
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )

    software_requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("software_requirements.id", use_alter=True, name="fk_sw_est_requirement"),
        nullable=False,
    )

    revision_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    parent_estimate_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("software_estimates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("deals.id"),
        nullable=True,
        index=True,
    )

    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id"),
        nullable=True,
    )

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id"),
        nullable=True,
    )

    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("contacts.id"),
        nullable=True,
    )

    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )

    estimate_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    billing_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Fixed Price", server_default="Fixed Price")

    hourly_rate: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    retainer_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    included_hours: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    overage_hourly_rate: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    billing_cycle: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unused_hours_policy: Mapped[str | None] = mapped_column(String(20), nullable=True)

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="INR",
    )

    issue_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=date.today,
    )

    expiry_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    subtotal: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    discount_amount: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    tax_amount: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    total_amount: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Draft",
    )

    terms_and_conditions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utcnow_naive,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utcnow_naive,
        onupdate=utcnow_naive,
    )

    

    __table_args__ = (
        CheckConstraint(
            "billing_type IN ('Fixed Price', 'Time & Material', 'Monthly Retainer')",
            name="ck_software_estimates_billing_type_valid",
        ),
        CheckConstraint(
            "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
            "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL) "
            "OR (billing_type = 'Monthly Retainer' AND hourly_rate IS NULL AND retainer_amount IS NOT NULL AND retainer_amount > 0 AND billing_cycle IS NOT NULL)",
            name="ck_software_estimates_hourly_rate_matches_billing_type",
        ),
        CheckConstraint(
            "(billing_cycle IS NULL OR billing_cycle IN ('Monthly', 'Quarterly', 'Annual')) "
            "AND (unused_hours_policy IS NULL OR unused_hours_policy IN ('Expire', 'Carry Forward')) "
            "AND (included_hours IS NULL OR included_hours >= 0) "
            "AND (overage_hourly_rate IS NULL OR overage_hourly_rate > 0)",
            name="ck_software_estimates_retainer_fields",
        ),
        UniqueConstraint(
            "tenant_id",
            "estimate_number",
            name="uq_software_estimates_tenant_number",
        ),
        Index(
            "ix_software_estimates_tenant_status",
            "tenant_id",
            "status",
        ),
        Index(
            "ix_software_estimates_tenant_requirement",
            "tenant_id",
            "software_requirement_id",
        ),
        Index(
            "ix_software_estimates_tenant_account",
            "tenant_id",
            "account_id",
        ),
        
    )
