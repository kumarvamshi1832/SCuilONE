"""Personal Accident (PA) Insurance foundation models (pa_* prefix, SoftDeleteMixin, Decimal money/percentages)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.timeutils import utcnow_naive
from app.database.connection import Base
from app.models.mixins import SoftDeleteMixin


class PaPlan(SoftDeleteMixin, Base):
    """Personal Accident insurance plan offered by the insurer tenant."""

    __tablename__ = "pa_plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_pa_plans_status"),
        CheckConstraint("min_entry_age >= 0 AND max_entry_age >= min_entry_age", name="ck_pa_plans_entry_age"),
        CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_pa_plans_gst_pct"),
        CheckConstraint("ptd_payout_percent > 0 AND ptd_payout_percent <= 200", name="ck_pa_plans_ptd_pct"),
        CheckConstraint("ttd_weekly_percent > 0 AND ttd_weekly_percent <= 100", name="ck_pa_plans_ttd_pct"),
        CheckConstraint("ttd_max_weeks >= 1", name="ck_pa_plans_ttd_weeks"),
        Index(
            "uq_pa_plans_tenant_code_active",
            "tenant_id",
            "plan_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_plans_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    min_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18, server_default="18")
    max_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=65, server_default="65")
    sum_insured_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    gst_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("18.00"), server_default="18.00"
    )
    ptd_payout_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("100.00"), server_default="100.00"
    )
    ttd_weekly_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("1.00"), server_default="1.00"
    )
    ttd_max_weeks: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    ppd_schedule: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPlanRate(SoftDeleteMixin, Base):
    """PA premium rate by occupation class, age band, and sum insured."""

    __tablename__ = "pa_plan_rates"
    __table_args__ = (
        CheckConstraint(
            "occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')",
            name="ck_pa_plan_rates_occ_class",
        ),
        CheckConstraint("age_min >= 0 AND age_max >= age_min", name="ck_pa_plan_rates_age"),
        CheckConstraint("sum_insured > 0", name="ck_pa_plan_rates_sum_insured"),
        CheckConstraint("annual_premium > 0", name="ck_pa_plan_rates_annual_premium"),
        Index(
            "uq_pa_plan_rates_natural_active",
            "plan_id",
            "occupation_class",
            "age_min",
            "age_max",
            "sum_insured",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    occupation_class: Mapped[str] = mapped_column(String(20), nullable=False)
    age_min: Mapped[int] = mapped_column(Integer, nullable=False)
    age_max: Mapped[int] = mapped_column(Integer, nullable=False)
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaProposal(SoftDeleteMixin, Base):
    """Personal Accident insurance proposal."""

    __tablename__ = "pa_proposals"
    __table_args__ = (
        CheckConstraint(
            "occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')",
            name="ck_pa_proposals_occ_class",
        ),
        CheckConstraint("sum_insured > 0", name="ck_pa_proposals_sum_insured"),
        CheckConstraint("base_annual_premium >= 0 AND final_annual_premium >= 0", name="ck_pa_proposals_amounts"),
        CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_pa_proposals_uw_status",
        ),
        CheckConstraint(
            "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
            name="ck_pa_proposals_cust_accept",
        ),
        Index(
            "uq_pa_proposals_tenant_number_active",
            "tenant_id",
            "proposal_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_proposals_tenant_uw_status", "tenant_id", "underwriting_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    proposal_number: Mapped[str] = mapped_column(String(60), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    occupation_class: Mapped[str] = mapped_column(String(20), nullable=False)
    occupation_description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    base_annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    final_annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    underwriting_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="draft", server_default="draft"
    )
    customer_acceptance_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPolicy(SoftDeleteMixin, Base):
    """Issued Personal Accident insurance policy."""

    __tablename__ = "pa_policies"
    __table_args__ = (
        CheckConstraint(
            "occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')",
            name="ck_pa_policies_occ_class",
        ),
        CheckConstraint("sum_insured > 0", name="ck_pa_policies_sum_insured"),
        CheckConstraint("annual_premium >= 0", name="ck_pa_policies_annual_premium"),
        CheckConstraint("end_date >= start_date", name="ck_pa_policies_dates"),
        CheckConstraint(
            "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled', 'claimed')",
            name="ck_pa_policies_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_pa_policies_payment_status",
        ),
        Index(
            "uq_pa_policies_tenant_number_active",
            "tenant_id",
            "policy_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_pa_policies_proposal_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_policies_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_number: Mapped[str] = mapped_column(String(60), nullable=False)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_proposals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    occupation_class: Mapped[str] = mapped_column(String(20), nullable=False)
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    ptd_payout_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("100.00"), server_default="100.00"
    )
    ttd_weekly_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("1.00"), server_default="1.00"
    )
    ttd_max_weeks: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    ppd_schedule: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    free_look_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    grace_period_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_payment", server_default="pending_payment"
    )
    payment_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    policy_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPolicyNominee(SoftDeleteMixin, Base):
    """Beneficiary / nominee registered on a PA policy."""

    __tablename__ = "pa_policy_nominees"
    __table_args__ = (
        CheckConstraint("share_percent > 0 AND share_percent <= 100", name="ck_pa_policy_nominees_share_pct"),
        Index("ix_pa_policy_nominees_tenant_policy", "tenant_id", "policy_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    relation: Mapped[str] = mapped_column(String(60), nullable=False)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    share_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    appointee_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    appointee_relation: Mapped[str | None] = mapped_column(String(60), nullable=True)
    bank_account_masked: Mapped[str | None] = mapped_column(String(30), nullable=True)
    bank_ifsc: Mapped[str | None] = mapped_column(String(20), nullable=True)
    bank_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaClaim(SoftDeleteMixin, Base):
    """Personal Accident claim (accidental_death, ptd, ppd, ttd)."""

    __tablename__ = "pa_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('accidental_death', 'ptd', 'ppd', 'ttd')",
            name="ck_pa_claims_type",
        ),
        CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_pa_claims_reported_via"),
        CheckConstraint("disability_weeks IS NULL OR disability_weeks >= 1", name="ck_pa_claims_weeks"),
        CheckConstraint("payout_amount IS NULL OR payout_amount >= 0", name="ck_pa_claims_payout_amt"),
        CheckConstraint(
            "status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')",
            name="ck_pa_claims_status",
        ),
        Index(
            "uq_pa_claims_tenant_number_active",
            "tenant_id",
            "claim_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_claims_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    claim_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reported_via: Mapped[str] = mapped_column(String(20), nullable=False)
    reporter_name: Mapped[str] = mapped_column(String(200), nullable=False)
    reporter_relation: Mapped[str] = mapped_column(String(60), nullable=False)
    reporter_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accident_date: Mapped[date] = mapped_column(Date, nullable=False)
    accident_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accident_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    injury_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    disability_weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    required_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    payout_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    payout_split: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="intimated", server_default="intimated")
    query_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    settlement_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaClaimHistory(SoftDeleteMixin, Base):
    """Append-only status timeline for a PA claim."""

    __tablename__ = "pa_claim_history"
    __table_args__ = (Index("ix_pa_claim_history_tenant_claim", "tenant_id", "claim_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPolicyPayment(SoftDeleteMixin, Base):
    """Manual payment entry & finance verification for a PA policy."""

    __tablename__ = "pa_policy_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_pa_policy_payments_amount"),
        CheckConstraint(
            "payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')",
            name="ck_pa_policy_payments_mode",
        ),
        CheckConstraint(
            "status IN ('under_verification', 'verified', 'rejected')",
            name="ck_pa_policy_payments_status",
        ),
        Index("ix_pa_policy_payments_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_pa_policy_payments_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    transaction_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    receipt_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="under_verification", server_default="under_verification"
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaRequirement(SoftDeleteMixin, Base):
    """Walk-in or Portal PA coverage requirement."""

    __tablename__ = "pa_requirements"
    __table_args__ = (
        CheckConstraint("source IN ('walk_in', 'portal')", name="ck_pa_requirements_source"),
        CheckConstraint("requested_cover_amount > 0", name="ck_pa_requirements_cover"),
        CheckConstraint(
            "occupation_class IS NULL OR occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')",
            name="ck_pa_requirements_occ_class",
        ),
        CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_pa_requirements_status"),
        Index(
            "uq_pa_requirements_tenant_number_active",
            "tenant_id",
            "requirement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_requirements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="walk_in", server_default="walk_in")
    requested_cover_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    occupation_class: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new", server_default="new")
    linked_proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_proposals.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPlanSuggestion(SoftDeleteMixin, Base):
    """Personal Accident plan suggestion linked to a PaRequirement."""

    __tablename__ = "pa_plan_suggestions"
    __table_args__ = (
        CheckConstraint("quoted_base_premium >= 0", name="ck_pa_plan_suggestions_base"),
        CheckConstraint("quoted_gst_amount >= 0", name="ck_pa_plan_suggestions_gst"),
        CheckConstraint("quoted_total_premium >= 0", name="ck_pa_plan_suggestions_total"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_pa_plan_suggestions_score"),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'declined', 'expired')",
            name="ck_pa_plan_suggestions_status",
        ),
        Index("ix_pa_plan_suggestions_tenant_req", "tenant_id", "requirement_id"),
        Index("ix_pa_plan_suggestions_tenant_cust", "tenant_id", "customer_id"),
        Index("ix_pa_plan_suggestions_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quoted_base_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    quoted_gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    quoted_total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    match_reasons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="suggested", server_default="suggested")
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    suggested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaPolicyEndorsement(SoftDeleteMixin, Base):
    """Personal Accident policy endorsement request (staff or portal)."""

    __tablename__ = "pa_policy_endorsements"
    __table_args__ = (
        CheckConstraint("source IN ('staff', 'portal')", name="ck_pa_policy_endorsements_source"),
        CheckConstraint(
            "endorsement_type IN ('nominee_update', 'contact_update', 'occupation_change', 'other')",
            name="ck_pa_policy_endorsements_type",
        ),
        CheckConstraint(
            "status IN ('requested', 'approved', 'rejected')",
            name="ck_pa_policy_endorsements_status",
        ),
        Index(
            "uq_pa_policy_endorsements_tenant_number_active",
            "tenant_id",
            "endorsement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_pa_policy_endorsements_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_pa_policy_endorsements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endorsement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="staff", server_default="staff")
    endorsement_type: Mapped[str] = mapped_column(String(30), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="requested", server_default="requested")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class PaCommissionLedger(SoftDeleteMixin, Base):
    """Personal Accident agency commission accrual and payout ledger."""

    __tablename__ = "pa_commission_ledger"
    __table_args__ = (
        CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_pa_comm_ledger_rate"),
        CheckConstraint("base_ex_gst_amount >= 0", name="ck_pa_comm_ledger_base"),
        CheckConstraint("commission_amount >= 0", name="ck_pa_comm_ledger_amount"),
        CheckConstraint("status IN ('pending', 'paid')", name="ck_pa_comm_ledger_status"),
        Index("ix_pa_comm_ledger_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_pa_comm_ledger_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pa_policy_payments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    commission_rate_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    base_ex_gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    payout_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )
