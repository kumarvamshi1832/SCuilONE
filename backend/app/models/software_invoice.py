import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.core.timeutils import utcnow_naive


class SoftwareInvoice(Base):
    __tablename__ = "software_invoices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_software_invoices_tenant_number"),
        Index("ix_software_invoices_tenant_status", "tenant_id", "status"),
        Index("ix_software_invoices_tenant_project", "tenant_id", "project_id"),
        CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND total_amount >= 0", name="ck_software_invoices_amounts_nonnegative"),
        CheckConstraint("status IN ('Draft', 'Sent', 'Partially Paid', 'Paid', 'Credited', 'Void')", name="ck_software_invoices_status"),
        CheckConstraint("billing_period_start IS NULL OR billing_period_end IS NULL OR billing_period_end >= billing_period_start", name="ck_software_invoices_billing_period_valid"),
        CheckConstraint("tax_regime IS NULL OR tax_regime IN ('CGST_SGST', 'IGST', 'ZERO_RATED', 'NONE')", name="ck_software_invoices_tax_regime"),
        Index(
            "uq_software_invoices_active_contract_period",
            "tenant_id",
            "software_contract_id",
            "billing_period_start",
            "billing_period_end",
            unique=True,
            postgresql_where=text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NULL"),
            sqlite_where=text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NULL"),
        ),
        Index(
            "uq_software_invoices_active_amc_period",
            "tenant_id",
            "amc_id",
            "billing_period_start",
            "billing_period_end",
            unique=True,
            postgresql_where=text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NOT NULL"),
            sqlite_where=text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id"), nullable=False)
    software_contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id"), nullable=False)
    amc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_amcs.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    issue_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    supplier_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    customer_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    place_of_supply: Mapped[str | None] = mapped_column(String(2), nullable=True)
    tax_regime: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    sgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    igst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    irn: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ack_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)

    items: Mapped[list["SoftwareInvoiceItem"]] = relationship("SoftwareInvoiceItem", back_populates="invoice", cascade="all, delete-orphan", order_by="SoftwareInvoiceItem.created_at")
    credit_notes: Mapped[list["SoftwareCreditNote"]] = relationship(
        "SoftwareCreditNote", order_by="SoftwareCreditNote.created_at"
    )
    payments: Mapped[list["SoftwareInvoicePayment"]] = relationship("SoftwareInvoicePayment", back_populates="invoice", cascade="all, delete-orphan", order_by="SoftwareInvoicePayment.payment_date")


class SoftwareInvoiceItem(Base):
    __tablename__ = "software_invoice_items"
    __table_args__ = (
        Index(
            "uq_software_invoice_items_active_time_entry",
            "time_entry_id",
            unique=True,
            postgresql_where=text("time_entry_id IS NOT NULL AND is_voided = false"),
            sqlite_where=text("time_entry_id IS NOT NULL AND is_voided = 0"),
        ),
        CheckConstraint("quantity > 0 AND unit_price >= 0 AND tax_percent >= 0 AND tax_percent <= 100", name="ck_software_invoice_items_values"),
        Index("ix_software_invoice_items_tenant_invoice", "tenant_id", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_invoices.id", ondelete="CASCADE"), nullable=False)
    time_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_time_entries.id", ondelete="RESTRICT"), nullable=True)
    is_voided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tax_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_tax: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sac_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    sgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    igst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)

    invoice: Mapped["SoftwareInvoice"] = relationship("SoftwareInvoice", back_populates="items")


class SoftwareInvoicePayment(Base):
    __tablename__ = "software_invoice_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_software_invoice_payments_amount_positive"),
        Index("ix_software_invoice_payments_tenant_invoice", "tenant_id", "invoice_id"),
        CheckConstraint("status IN ('Under Verification', 'Received', 'Rejected', 'Reversed')", name="ck_software_invoice_payments_status"),
        # The same method + transaction reference cannot be recorded twice for
        # a tenant while the payment is still counted (reversed ones free it).
        Index(
            "uq_software_invoice_payments_tenant_method_reference",
            "tenant_id",
            text("lower(btrim(payment_method))"),
            text("lower(btrim(transaction_reference))"),
            unique=True,
            postgresql_where=text(
                "transaction_reference IS NOT NULL "
                "AND btrim(transaction_reference) <> '' "
                "AND status IN ('Under Verification', 'Received')"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_invoices.id", ondelete="CASCADE"), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    transaction_reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Received", server_default="Received")
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reversed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    reversal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    proof_document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    submitted_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    invoice: Mapped["SoftwareInvoice"] = relationship("SoftwareInvoice", back_populates="payments")


class SoftwareCreditNote(Base):
    __tablename__ = "software_credit_notes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "credit_note_number", name="uq_software_credit_notes_tenant_number"),
        CheckConstraint("amount > 0", name="ck_software_credit_notes_amount_positive"),
        Index("ix_software_credit_notes_tenant_invoice", "tenant_id", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_invoices.id"), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    credit_note_number: Mapped[str] = mapped_column(String(40), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    tax_regime: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    sgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    igst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)


class SoftwareRetainerPeriodLedger(Base):
    __tablename__ = "software_retainer_period_ledgers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "contract_id", "period_start", name="uq_retainer_ledger_contract_period_start"),
        UniqueConstraint("invoice_id", name="uq_retainer_ledger_invoice"),
        CheckConstraint("period_end >= period_start", name="ck_retainer_ledger_period_valid"),
        Index("ix_retainer_ledger_tenant_contract_period", "tenant_id", "contract_id", "period_start", "period_end"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_invoices.id", ondelete="CASCADE"), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    included_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    carried_in_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    used_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    overage_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    carried_out_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
