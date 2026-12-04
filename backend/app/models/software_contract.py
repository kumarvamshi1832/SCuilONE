import uuid
from datetime import date, datetime

from sqlalchemy import (
    Integer,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.models.software_contract_milestone import SoftwareContractMilestone
from app.core.timeutils import utcnow_naive


class SoftwareContract(Base):
    __tablename__ = "software_contracts"
    __table_args__ = (
        CheckConstraint(
            "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
            "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL) "
            "OR (billing_type = 'Monthly Retainer' AND hourly_rate IS NULL AND retainer_amount IS NOT NULL AND retainer_amount > 0 AND billing_cycle IS NOT NULL)",
            name="ck_software_contracts_hourly_rate_matches_billing_type",
        ),
        CheckConstraint(
            "(billing_cycle IS NULL OR billing_cycle IN ('Monthly', 'Quarterly', 'Annual')) "
            "AND (unused_hours_policy IS NULL OR unused_hours_policy IN ('Expire', 'Carry Forward')) "
            "AND (included_hours IS NULL OR included_hours >= 0) "
            "AND (overage_hourly_rate IS NULL OR overage_hourly_rate > 0)",
            name="ck_software_contracts_retainer_fields",
        ),
        CheckConstraint(
            "milestone_billing_mode IN ('Sequential', 'Parallel')",
            name="ck_software_contracts_milestone_billing_mode",
        ),
        CheckConstraint(
            "billing_type IN ('Fixed Price', 'Time & Material', 'Monthly Retainer')",
            name="ck_software_contracts_billing_type",
        ),
    )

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

    software_estimate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("software_estimates.id"),
        nullable=False,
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

    contract_number: Mapped[str] = mapped_column(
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

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="INR",
    )

    billing_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Fixed Price", server_default="Fixed Price")

    hourly_rate: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    retainer_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    included_hours: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    overage_hourly_rate: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    billing_cycle: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unused_hours_policy: Mapped[str | None] = mapped_column(String(20), nullable=True)
    next_invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    auto_send_recurring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    supplier_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    customer_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    place_of_supply: Mapped[str | None] = mapped_column(String(2), nullable=True)
    tax_regime: Mapped[str | None] = mapped_column(String(20), nullable=True)

    contract_value: Mapped[float] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    issue_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=date.today,
    )

    start_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    signed_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Draft",
    )

    # Statement of Work
    scope_of_work: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    deliverables: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    exclusions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    assumptions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    acceptance_criteria: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    payment_terms: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Sequential: a milestone can only become Ready once the previous one is
    # paid. Parallel: milestones can be triggered independently.
    milestone_billing_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="Sequential",
        server_default="Sequential",
    )

    terms_and_conditions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Snapshot of the accepted estimate's line items
    estimate_snapshot: Mapped[dict | None] = mapped_column(
    JSON,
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


    payment_milestones: Mapped[list["SoftwareContractMilestone"]] = relationship(
        "SoftwareContractMilestone",
        cascade="all, delete-orphan",
        order_by="SoftwareContractMilestone.sequence",
    )

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "contract_number",
            name="uq_software_contracts_tenant_number",
        ),
        UniqueConstraint(
            "tenant_id",
            "software_estimate_id",
            name="uq_software_contracts_tenant_estimate",
        ),
        Index(
            "ix_software_contracts_tenant_status",
            "tenant_id",
            "status",
        ),
        Index(
            "ix_software_contracts_tenant_account",
            "tenant_id",
            "account_id",
        ),
        Index(
            "ix_software_contracts_tenant_estimate",
            "tenant_id",
            "software_estimate_id",
        ),
    )

    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    warranty_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_ownership_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidentiality_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    support_maintenance_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    renewal_of_contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True)
    termination_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    termination_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    terminated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    signer_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    signer_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    signed_document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_document_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signed_consent_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
