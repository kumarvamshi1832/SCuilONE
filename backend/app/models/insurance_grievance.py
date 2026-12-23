"""Cross-vertical Insurance Grievance & Customer Appeals model (ins_grievances)."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.timeutils import utcnow_naive
from app.database.connection import Base
from app.models.mixins import SoftDeleteMixin


class InsGrievance(SoftDeleteMixin, Base):
    """Cross-vertical grievance / customer appeal across all 5 insurance verticals."""

    __tablename__ = "ins_grievances"
    __table_args__ = (
        CheckConstraint(
            "vertical IN ('health', 'term_life', 'personal_accident', 'motor', 'travel', 'general')",
            name="ck_ins_grievances_vertical",
        ),
        CheckConstraint(
            "category IN ("
            "'policy_issuance_delay', 'premium_dispute', 'payment_dispute', "
            "'claim_rejection', 'claim_settlement_delay', 'incorrect_policy_details', "
            "'agent_misconduct', 'customer_service', 'refund_delay', 'other'"
            ")",
            name="ck_ins_grievances_category",
        ),
        CheckConstraint(
            "source IN ('walk_in', 'portal', 'email', 'phone')",
            name="ck_ins_grievances_source",
        ),
        CheckConstraint(
            "status IN ("
            "'submitted', 'acknowledged', 'assigned', 'under_review', "
            "'information_requested', 'resolved', 'rejected', 'escalated', 'closed'"
            ")",
            name="ck_ins_grievances_status",
        ),
        CheckConstraint("escalation_level >= 0", name="ck_ins_grievances_escalation_level"),
        Index(
            "uq_ins_grievances_tenant_number_active",
            "tenant_id",
            "complaint_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_grievances_tenant_status", "tenant_id", "status"),
        Index("ix_ins_grievances_tenant_vertical", "tenant_id", "vertical"),
        Index("ix_ins_grievances_tenant_customer", "tenant_id", "customer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    complaint_number: Mapped[str] = mapped_column(String(60), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    vertical: Mapped[str] = mapped_column(String(30), nullable=False, default="general", server_default="general")
    policy_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    claim_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="walk_in", server_default="walk_in")
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    assigned_officer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    escalation_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_resolution_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", server_default="submitted")
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )
