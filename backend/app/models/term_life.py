"""Term Life / Death Insurance foundation models (tl_* prefix, SoftDeleteMixin, Decimal money/percentages)."""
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


class TlPlan(SoftDeleteMixin, Base):
    """Term life insurance product plan offered by the insurer tenant."""

    __tablename__ = "tl_plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_tl_plans_status"),
        CheckConstraint("term_min_years >= 1 AND term_max_years >= term_min_years", name="ck_tl_plans_term_years"),
        CheckConstraint("min_entry_age >= 18 AND max_entry_age >= min_entry_age", name="ck_tl_plans_entry_age"),
        CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_tl_plans_gst_pct"),
        CheckConstraint("suicide_clause_months >= 0", name="ck_tl_plans_suicide_months"),
        CheckConstraint("contestability_years >= 0", name="ck_tl_plans_contestability_years"),
        Index(
            "uq_tl_plans_tenant_code_active",
            "tenant_id",
            "plan_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_plans_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    term_min_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    term_max_years: Mapped[int] = mapped_column(Integer, nullable=False, default=40, server_default="40")
    min_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18, server_default="18")
    max_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=65, server_default="65")
    sum_assured_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    gst_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("18.00"), server_default="18.00"
    )
    suicide_clause_months: Mapped[int] = mapped_column(Integer, nullable=False, default=12, server_default="12")
    contestability_years: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlPlanRate(SoftDeleteMixin, Base):
    """Term life premium rate table by age band, gender, smoking status, term, and sum assured."""

    __tablename__ = "tl_plan_rates"
    __table_args__ = (
        CheckConstraint("gender IN ('male', 'female', 'other')", name="ck_tl_plan_rates_gender"),
        CheckConstraint("age_min >= 0 AND age_max >= age_min", name="ck_tl_plan_rates_age"),
        CheckConstraint("term_years >= 1", name="ck_tl_plan_rates_term_years"),
        CheckConstraint("sum_assured > 0", name="ck_tl_plan_rates_sum_assured"),
        CheckConstraint("annual_premium > 0", name="ck_tl_plan_rates_annual_premium"),
        Index(
            "uq_tl_plan_rates_natural_active",
            "plan_id",
            "age_min",
            "age_max",
            "gender",
            "is_smoker",
            "term_years",
            "sum_assured",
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
        UUID(as_uuid=True), ForeignKey("tl_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    age_min: Mapped[int] = mapped_column(Integer, nullable=False)
    age_max: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(20), nullable=False)
    is_smoker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    term_years: Mapped[int] = mapped_column(Integer, nullable=False)
    sum_assured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlPlanRider(SoftDeleteMixin, Base):
    """Optional or mandatory rider attached to a term life plan."""

    __tablename__ = "tl_plan_riders"
    __table_args__ = (
        CheckConstraint(
            "rider_code IN ('accidental_death', 'critical_illness', 'terminal_illness', 'waiver_of_premium')",
            name="ck_tl_plan_riders_code",
        ),
        CheckConstraint("payout_type IN ('fixed', 'percent_of_sa')", name="ck_tl_plan_riders_payout_type"),
        CheckConstraint("payout_value >= 0", name="ck_tl_plan_riders_payout_val"),
        CheckConstraint("premium_type IN ('fixed', 'percent_of_base')", name="ck_tl_plan_riders_prem_type"),
        CheckConstraint("premium_value >= 0", name="ck_tl_plan_riders_prem_val"),
        Index(
            "uq_tl_plan_riders_plan_code_active",
            "plan_id",
            "rider_code",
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
        UUID(as_uuid=True), ForeignKey("tl_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    rider_code: Mapped[str] = mapped_column(String(40), nullable=False)
    payout_type: Mapped[str] = mapped_column(String(30), nullable=False)
    payout_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    premium_type: Mapped[str] = mapped_column(String(30), nullable=False)
    premium_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlProposal(SoftDeleteMixin, Base):
    """Term life proposal submitted for underwriting."""

    __tablename__ = "tl_proposals"
    __table_args__ = (
        CheckConstraint("term_years >= 1", name="ck_tl_proposals_term_years"),
        CheckConstraint("sum_assured > 0", name="ck_tl_proposals_sum_assured"),
        CheckConstraint(
            "base_annual_premium >= 0 AND riders_total >= 0 AND loading_amount >= 0 AND final_annual_premium >= 0",
            name="ck_tl_proposals_amounts",
        ),
        CheckConstraint("loading_percent >= 0 AND loading_percent <= 500", name="ck_tl_proposals_loading_pct"),
        CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_tl_proposals_uw_status",
        ),
        CheckConstraint(
            "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
            name="ck_tl_proposals_cust_accept",
        ),
        Index(
            "uq_tl_proposals_tenant_number_active",
            "tenant_id",
            "proposal_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_proposals_tenant_uw_status", "tenant_id", "underwriting_status"),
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
        UUID(as_uuid=True), ForeignKey("tl_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    term_years: Mapped[int] = mapped_column(Integer, nullable=False)
    sum_assured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_smoker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    base_annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    riders_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    loading_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    loading_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    loading_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    selected_riders: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    medical_declaration: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    underwriting_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="draft", server_default="draft"
    )
    customer_acceptance_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlPolicy(SoftDeleteMixin, Base):
    """Issued term life insurance policy."""

    __tablename__ = "tl_policies"
    __table_args__ = (
        CheckConstraint("sum_assured > 0", name="ck_tl_policies_sum_assured"),
        CheckConstraint("term_years >= 1", name="ck_tl_policies_term_years"),
        CheckConstraint("annual_premium >= 0", name="ck_tl_policies_annual_premium"),
        CheckConstraint("loading_percent >= 0 AND loading_percent <= 500", name="ck_tl_policies_loading_pct"),
        CheckConstraint("end_date >= start_date", name="ck_tl_policies_dates"),
        CheckConstraint("suicide_clause_months >= 0", name="ck_tl_policies_suicide_months"),
        CheckConstraint("contestability_years >= 0", name="ck_tl_policies_contestability_years"),
        CheckConstraint(
            "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled', 'claimed', 'closed')",
            name="ck_tl_policies_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_tl_policies_payment_status",
        ),
        Index(
            "uq_tl_policies_tenant_number_active",
            "tenant_id",
            "policy_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_tl_policies_proposal_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_policies_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_number: Mapped[str] = mapped_column(String(60), nullable=False)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_proposals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sum_assured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    term_years: Mapped[int] = mapped_column(Integer, nullable=False)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    loading_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    selected_riders: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    effective_or_revival_date: Mapped[date] = mapped_column(Date, nullable=False)
    free_look_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    grace_period_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    suicide_clause_months: Mapped[int] = mapped_column(Integer, nullable=False, default=12, server_default="12")
    contestability_years: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_payment", server_default="pending_payment"
    )
    payment_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", server_default="pending"
    )
    is_free_look_cancel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    policy_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlPolicyNominee(SoftDeleteMixin, Base):
    """Beneficiary / nominee registered on a term life policy."""

    __tablename__ = "tl_policy_nominees"
    __table_args__ = (
        CheckConstraint("share_percent > 0 AND share_percent <= 100", name="ck_tl_policy_nominees_share_pct"),
        Index("ix_tl_policy_nominees_tenant_policy", "tenant_id", "policy_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class TlDeathClaim(SoftDeleteMixin, Base):
    """Death claim intimated against a term life policy."""

    __tablename__ = "tl_death_claims"
    __table_args__ = (
        CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_tl_death_claims_reported_via"),
        CheckConstraint("cause_of_death IN ('natural', 'accidental', 'suicide')", name="ck_tl_death_claims_cause"),
        CheckConstraint("payout_amount IS NULL OR payout_amount >= 0", name="ck_tl_death_claims_payout_amt"),
        CheckConstraint(
            "status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')",
            name="ck_tl_death_claims_status",
        ),
        Index(
            "uq_tl_death_claims_tenant_number_active",
            "tenant_id",
            "claim_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_death_claims_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reported_via: Mapped[str] = mapped_column(String(20), nullable=False)
    reporter_name: Mapped[str] = mapped_column(String(200), nullable=False)
    reporter_relation: Mapped[str] = mapped_column(String(60), nullable=False)
    reporter_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cause_of_death: Mapped[str] = mapped_column(String(20), nullable=False)
    date_of_death: Mapped[date] = mapped_column(Date, nullable=False)
    place_of_death: Mapped[str | None] = mapped_column(String(255), nullable=True)
    required_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    early_claim_review_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    section_45_protected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    suicide_clause_triggered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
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


class TlDeathClaimHistory(SoftDeleteMixin, Base):
    """Append-only status timeline for a term life death claim."""

    __tablename__ = "tl_death_claim_history"
    __table_args__ = (Index("ix_tl_death_claim_history_tenant_claim", "tenant_id", "claim_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_death_claims.id", ondelete="CASCADE"), nullable=False, index=True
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


class TlPolicyPayment(SoftDeleteMixin, Base):
    """Manual payment entry & finance verification for a Term Life policy."""

    __tablename__ = "tl_policy_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_tl_policy_payments_amount"),
        CheckConstraint(
            "payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')",
            name="ck_tl_policy_payments_mode",
        ),
        CheckConstraint(
            "status IN ('under_verification', 'verified', 'rejected')",
            name="ck_tl_policy_payments_status",
        ),
        Index("ix_tl_policy_payments_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_tl_policy_payments_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class TlRequirement(SoftDeleteMixin, Base):
    """Walk-in or Portal Term Life coverage requirement."""

    __tablename__ = "tl_requirements"
    __table_args__ = (
        CheckConstraint("source IN ('walk_in', 'portal')", name="ck_tl_requirements_source"),
        CheckConstraint("requested_cover_amount > 0", name="ck_tl_requirements_cover"),
        CheckConstraint("term_years IS NULL OR term_years >= 1", name="ck_tl_requirements_term"),
        CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_tl_requirements_status"),
        Index(
            "uq_tl_requirements_tenant_number_active",
            "tenant_id",
            "requirement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_requirements_tenant_status", "tenant_id", "status"),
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
    term_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_smoker: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new", server_default="new")
    linked_proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_proposals.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class TlPlanSuggestion(SoftDeleteMixin, Base):
    """Term Life plan suggestion linked to a TlRequirement."""

    __tablename__ = "tl_plan_suggestions"
    __table_args__ = (
        CheckConstraint("quoted_base_premium >= 0", name="ck_tl_plan_suggestions_base"),
        CheckConstraint("quoted_gst_amount >= 0", name="ck_tl_plan_suggestions_gst"),
        CheckConstraint("quoted_total_premium >= 0", name="ck_tl_plan_suggestions_total"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_tl_plan_suggestions_score"),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'declined', 'expired')",
            name="ck_tl_plan_suggestions_status",
        ),
        Index("ix_tl_plan_suggestions_tenant_req", "tenant_id", "requirement_id"),
        Index("ix_tl_plan_suggestions_tenant_cust", "tenant_id", "customer_id"),
        Index("ix_tl_plan_suggestions_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_plans.id", ondelete="RESTRICT"), nullable=False, index=True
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


class TlPolicyEndorsement(SoftDeleteMixin, Base):
    """Term Life policy endorsement request (staff or portal)."""

    __tablename__ = "tl_policy_endorsements"
    __table_args__ = (
        CheckConstraint("source IN ('staff', 'portal')", name="ck_tl_policy_endorsements_source"),
        CheckConstraint(
            "endorsement_type IN ('nominee_update', 'contact_update', 'occupation_change', 'other')",
            name="ck_tl_policy_endorsements_type",
        ),
        CheckConstraint(
            "status IN ('requested', 'approved', 'rejected')",
            name="ck_tl_policy_endorsements_status",
        ),
        Index(
            "uq_tl_policy_endorsements_tenant_number_active",
            "tenant_id",
            "endorsement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tl_policy_endorsements_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_tl_policy_endorsements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endorsement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class TlCommissionLedger(SoftDeleteMixin, Base):
    """Term Life agency commission accrual and payout ledger."""

    __tablename__ = "tl_commission_ledger"
    __table_args__ = (
        CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_tl_comm_ledger_rate"),
        CheckConstraint("base_ex_gst_amount >= 0", name="ck_tl_comm_ledger_base"),
        CheckConstraint("commission_amount >= 0", name="ck_tl_comm_ledger_amount"),
        CheckConstraint("status IN ('pending', 'paid')", name="ck_tl_comm_ledger_status"),
        Index("ix_tl_comm_ledger_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_tl_comm_ledger_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tl_policy_payments.id", ondelete="SET NULL"), nullable=True, index=True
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
