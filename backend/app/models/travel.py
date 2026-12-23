"""Travel Insurance models (table prefix: trv_)."""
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


class TrvPlan(SoftDeleteMixin, Base):
    """Travel insurance plan definition."""

    __tablename__ = "trv_plans"
    __table_args__ = (
        CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_plans_trip_type"),
        CheckConstraint(
            "region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')",
            name="ck_trv_plans_region",
        ),
        CheckConstraint("currency IN ('INR', 'USD', 'EUR')", name="ck_trv_plans_currency"),
        CheckConstraint("sum_insured_amount > 0", name="ck_trv_plans_sum_insured"),
        CheckConstraint("deductible_amount >= 0", name="ck_trv_plans_deductible"),
        CheckConstraint("max_trip_days >= 1", name="ck_trv_plans_max_days"),
        CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_trv_plans_gst"),
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_trv_plans_status"),
        Index(
            "uq_trv_plans_tenant_code_active",
            "tenant_id",
            "plan_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_plans_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(60), nullable=False)
    trip_type: Mapped[str] = mapped_column(String(30), nullable=False)
    region: Mapped[str] = mapped_column(String(30), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    sum_insured_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    deductible_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    schengen_compliant: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    max_trip_days: Mapped[int] = mapped_column(Integer, nullable=False, default=180, server_default="180")
    gst_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("18.00"), server_default="18.00"
    )
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvPlanRate(SoftDeleteMixin, Base):
    """Travel plan rating band (per_day or flat)."""

    __tablename__ = "trv_plan_rates"
    __table_args__ = (
        CheckConstraint(
            "region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')",
            name="ck_trv_plan_rates_region",
        ),
        CheckConstraint("min_age >= 0 AND max_age >= min_age", name="ck_trv_plan_rates_age"),
        CheckConstraint("min_days >= 1 AND max_days >= min_days", name="ck_trv_plan_rates_days"),
        CheckConstraint("pricing_type IN ('per_day', 'flat')", name="ck_trv_plan_rates_pricing_type"),
        CheckConstraint("rate_amount >= 0", name="ck_trv_plan_rates_amount"),
        Index("ix_trv_plan_rates_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    region: Mapped[str] = mapped_column(String(30), nullable=False)
    min_age: Mapped[int] = mapped_column(Integer, nullable=False)
    max_age: Mapped[int] = mapped_column(Integer, nullable=False)
    min_days: Mapped[int] = mapped_column(Integer, nullable=False)
    max_days: Mapped[int] = mapped_column(Integer, nullable=False)
    pricing_type: Mapped[str] = mapped_column(String(20), nullable=False)
    rate_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvPlanAddon(SoftDeleteMixin, Base):
    """Optional or mandatory travel add-on cover."""

    __tablename__ = "trv_plan_addons"
    __table_args__ = (
        CheckConstraint("pricing_type IN ('fixed', 'percent_of_base')", name="ck_trv_plan_addons_pricing_type"),
        CheckConstraint("amount >= 0", name="ck_trv_plan_addons_amount"),
        Index("ix_trv_plan_addons_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    addon_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    pricing_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvRequirement(SoftDeleteMixin, Base):
    """Walk-in or Portal travel insurance requirement (TREQ-...)."""

    __tablename__ = "trv_requirements"
    __table_args__ = (
        CheckConstraint("source IN ('walk_in', 'portal')", name="ck_trv_requirements_source"),
        CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_requirements_trip_type"),
        CheckConstraint(
            "region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')",
            name="ck_trv_requirements_region",
        ),
        CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_requirements_dates"),
        CheckConstraint("traveler_count >= 1", name="ck_trv_requirements_travelers"),
        CheckConstraint("expected_sum_insured > 0", name="ck_trv_requirements_sum_insured"),
        CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_trv_requirements_status"),
        Index(
            "uq_trv_requirements_tenant_number_active",
            "tenant_id",
            "requirement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_requirements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="walk_in", server_default="walk_in")
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    trip_type: Mapped[str] = mapped_column(String(30), nullable=False)
    region: Mapped[str] = mapped_column(String(30), nullable=False)
    destination_country: Mapped[str] = mapped_column(String(100), nullable=False)
    trip_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    traveler_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    traveler_ages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    expected_sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new", server_default="new")
    linked_proposal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvPlanSuggestion(SoftDeleteMixin, Base):
    """Travel plan suggestion linked to a TrvRequirement."""

    __tablename__ = "trv_plan_suggestions"
    __table_args__ = (
        CheckConstraint("quoted_base_premium >= 0", name="ck_trv_plan_suggestions_base"),
        CheckConstraint("quoted_gst_amount >= 0", name="ck_trv_plan_suggestions_gst"),
        CheckConstraint("quoted_total_premium >= 0", name="ck_trv_plan_suggestions_total"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_trv_plan_suggestions_score"),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'declined', 'expired')",
            name="ck_trv_plan_suggestions_status",
        ),
        Index("ix_trv_plan_suggestions_tenant_req", "tenant_id", "requirement_id"),
        Index("ix_trv_plan_suggestions_tenant_cust", "tenant_id", "customer_id"),
        Index("ix_trv_plan_suggestions_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False, index=True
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


class TrvProposal(SoftDeleteMixin, Base):
    """Travel insurance underwriting proposal (TRPROP-...)."""

    __tablename__ = "trv_proposals"
    __table_args__ = (
        CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_proposals_trip_type"),
        CheckConstraint(
            "region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')",
            name="ck_trv_proposals_region",
        ),
        CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_proposals_dates"),
        CheckConstraint("trip_days >= 1", name="ck_trv_proposals_days"),
        CheckConstraint("base_premium >= 0", name="ck_trv_proposals_base"),
        CheckConstraint("addons_total >= 0", name="ck_trv_proposals_addons"),
        CheckConstraint("gst_amount >= 0", name="ck_trv_proposals_gst"),
        CheckConstraint("final_premium >= 0", name="ck_trv_proposals_final"),
        CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_trv_proposals_uw_status",
        ),
        CheckConstraint(
            "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
            name="ck_trv_proposals_cust_status",
        ),
        Index(
            "uq_trv_proposals_tenant_number_active",
            "tenant_id",
            "proposal_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_proposals_tenant_status", "tenant_id", "underwriting_status"),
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
        UUID(as_uuid=True), ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    trip_type: Mapped[str] = mapped_column(String(30), nullable=False)
    region: Mapped[str] = mapped_column(String(30), nullable=False)
    destination_country: Mapped[str] = mapped_column(String(100), nullable=False)
    trip_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_days: Mapped[int] = mapped_column(Integer, nullable=False)
    travelers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # masked passport_number_masked only
    selected_addons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    base_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    addons_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    final_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    underwriting_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="draft", server_default="draft"
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_acceptance_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvPolicy(SoftDeleteMixin, Base):
    """Issued travel insurance policy (TRPOL-...)."""

    __tablename__ = "trv_policies"
    __table_args__ = (
        CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_policies_trip_type"),
        CheckConstraint(
            "region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')",
            name="ck_trv_policies_region",
        ),
        CheckConstraint("currency IN ('INR', 'USD', 'EUR')", name="ck_trv_policies_currency"),
        CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_policies_dates"),
        CheckConstraint("sum_insured_amount > 0", name="ck_trv_policies_sum_insured"),
        CheckConstraint("deductible_amount >= 0", name="ck_trv_policies_deductible"),
        CheckConstraint("total_premium >= 0", name="ck_trv_policies_total"),
        CheckConstraint(
            "status IN ('pending_payment', 'active', 'expired', 'cancelled')",
            name="ck_trv_policies_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_trv_policies_payment_status",
        ),
        Index(
            "uq_trv_policies_tenant_number_active",
            "tenant_id",
            "policy_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_trv_policies_proposal_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_policies_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_number: Mapped[str] = mapped_column(String(60), nullable=False)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_proposals.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    trip_type: Mapped[str] = mapped_column(String(30), nullable=False)
    region: Mapped[str] = mapped_column(String(30), nullable=False)
    destination_country: Mapped[str] = mapped_column(String(100), nullable=False)
    trip_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_days: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    sum_insured_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    deductible_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    travelers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    selected_addons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    free_look_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_payment", server_default="pending_payment"
    )
    payment_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", server_default="pending"
    )
    policy_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TrvPolicyPayment(SoftDeleteMixin, Base):
    """Manual payment ledger entry for a Travel policy."""

    __tablename__ = "trv_policy_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_trv_policy_payments_amount"),
        CheckConstraint(
            "payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')",
            name="ck_trv_policy_payments_mode",
        ),
        CheckConstraint(
            "status IN ('under_verification', 'verified', 'rejected')",
            name="ck_trv_policy_payments_status",
        ),
        Index("ix_trv_policy_payments_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_trv_policy_payments_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class TrvPolicyEndorsement(SoftDeleteMixin, Base):
    """Travel policy endorsement (trip extension, traveler detail fix, add-on update)."""

    __tablename__ = "trv_policy_endorsements"
    __table_args__ = (
        CheckConstraint("source IN ('staff', 'portal')", name="ck_trv_policy_endorsements_source"),
        CheckConstraint(
            "endorsement_type IN ('trip_extension', 'traveler_fix', 'addon_update', 'other')",
            name="ck_trv_policy_endorsements_type",
        ),
        CheckConstraint(
            "status IN ('requested', 'approved', 'rejected')",
            name="ck_trv_policy_endorsements_status",
        ),
        Index(
            "uq_trv_policy_endorsements_tenant_number_active",
            "tenant_id",
            "endorsement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_policy_endorsements_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_trv_policy_endorsements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endorsement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class TrvCommission(SoftDeleteMixin, Base):
    """Travel agency/staff commission accrual (ex-GST) and payout ledger."""

    __tablename__ = "trv_commissions"
    __table_args__ = (
        CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_trv_comm_rate"),
        CheckConstraint("base_ex_gst_amount >= 0", name="ck_trv_comm_base"),
        CheckConstraint("commission_amount >= 0", name="ck_trv_comm_amount"),
        CheckConstraint("status IN ('pending', 'paid')", name="ck_trv_comm_status"),
        Index("ix_trv_comm_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_trv_comm_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_policy_payments.id", ondelete="SET NULL"), nullable=True, index=True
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


class TrvClaim(SoftDeleteMixin, Base):
    """Travel insurance claim (TRCLM-...)."""

    __tablename__ = "trv_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('medical', 'evacuation', 'trip_cancellation', 'flight_delay', "
            "'baggage_loss', 'baggage_delay', 'passport_loss', 'personal_liability')",
            name="ck_trv_claims_type",
        ),
        CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_trv_claims_reported_via"),
        CheckConstraint("claimed_amount >= 0", name="ck_trv_claims_claimed"),
        CheckConstraint("deductible_applied >= 0", name="ck_trv_claims_deductible"),
        CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_trv_claims_approved"),
        CheckConstraint(
            "status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')",
            name="ck_trv_claims_status",
        ),
        Index(
            "uq_trv_claims_tenant_number_active",
            "tenant_id",
            "claim_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_trv_claims_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trv_policies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    claim_type: Mapped[str] = mapped_column(String(30), nullable=False)
    incident_date: Mapped[date] = mapped_column(Date, nullable=False)
    incident_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reported_via: Mapped[str] = mapped_column(String(20), nullable=False, default="walk_in", server_default="walk_in")
    reporter_name: Mapped[str] = mapped_column(String(200), nullable=False)
    reporter_relation: Mapped[str] = mapped_column(String(60), nullable=False)
    claimed_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    deductible_applied: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    required_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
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


class TrvAuditLog(Base):
    """Append-only audit trail for Travel insurance actions."""

    __tablename__ = "trv_audit_logs"
    __table_args__ = (Index("ix_trv_audit_logs_tenant_entity", "tenant_id", "entity_type", "entity_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
