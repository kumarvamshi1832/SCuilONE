"""Motor / Vehicle Insurance models (table prefix: motor_)."""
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


class MotorPlan(SoftDeleteMixin, Base):
    """Motor insurance product / plan definition."""

    __tablename__ = "motor_plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_motor_plans_status"),
        CheckConstraint(
            "vehicle_type IN ('two_wheeler', 'private_car', 'commercial')",
            name="ck_motor_plans_vehicle_type",
        ),
        CheckConstraint(
            "cover_type IN ('third_party', 'own_damage', 'comprehensive')",
            name="ck_motor_plans_cover_type",
        ),
        CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_motor_plans_gst"),
        CheckConstraint("compulsory_deductible >= 0", name="ck_motor_plans_deductible"),
        CheckConstraint("pa_owner_driver_cover >= 0", name="ck_motor_plans_pa_cover"),
        Index(
            "uq_motor_plans_tenant_code_active",
            "tenant_id",
            "plan_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_plans_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    cover_type: Mapped[str] = mapped_column(String(20), nullable=False)
    gst_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("18.00"), server_default="18.00"
    )
    compulsory_deductible: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("1000.00"), server_default="1000.00"
    )
    zero_dep_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    pa_owner_driver_cover: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("1500000.00"), server_default="1500000.00"
    )
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class MotorPlanRate(SoftDeleteMixin, Base):
    """Rating matrix row for a motor plan (TP fixed + OD % of IDV)."""

    __tablename__ = "motor_plan_rates"
    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('two_wheeler', 'private_car', 'commercial')",
            name="ck_motor_plan_rates_vehicle_type",
        ),
        CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')",
            name="ck_motor_plan_rates_fuel_type",
        ),
        CheckConstraint("cc_min >= 0 AND cc_max >= cc_min", name="ck_motor_plan_rates_cc"),
        CheckConstraint(
            "vehicle_age_min >= 0 AND vehicle_age_max >= vehicle_age_min",
            name="ck_motor_plan_rates_age",
        ),
        CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_plan_rates_zone"),
        CheckConstraint("tp_base_premium >= 0", name="ck_motor_plan_rates_tp"),
        CheckConstraint("od_rate_percent >= 0 AND od_rate_percent <= 100", name="ck_motor_plan_rates_od"),
        Index("ix_motor_plan_rates_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(20), nullable=False)
    cc_min: Mapped[int] = mapped_column(Integer, nullable=False)
    cc_max: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_age_min: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_age_max: Mapped[int] = mapped_column(Integer, nullable=False)
    zone: Mapped[str] = mapped_column(String(10), nullable=False)
    tp_base_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    od_rate_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class MotorPlanAddon(SoftDeleteMixin, Base):
    """Optional or mandatory add-on cover for a motor plan."""

    __tablename__ = "motor_plan_addons"
    __table_args__ = (
        CheckConstraint(
            "addon_code IN ('zero_dep', 'engine_protect', 'rsa', 'consumables', 'return_to_invoice', 'pa_owner_driver')",
            name="ck_motor_plan_addons_code",
        ),
        CheckConstraint(
            "pricing_type IN ('fixed', 'percent_of_idv')",
            name="ck_motor_plan_addons_pricing_type",
        ),
        CheckConstraint("pricing_value >= 0", name="ck_motor_plan_addons_value"),
        Index("ix_motor_plan_addons_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    addon_code: Mapped[str] = mapped_column(String(30), nullable=False)
    pricing_type: Mapped[str] = mapped_column(String(20), nullable=False)
    pricing_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )


class MotorRequirement(SoftDeleteMixin, Base):
    """Walk-in or Portal motor insurance coverage requirement."""

    __tablename__ = "motor_requirements"
    __table_args__ = (
        CheckConstraint("source IN ('walk_in', 'portal')", name="ck_motor_requirements_source"),
        CheckConstraint(
            "vehicle_type IN ('two_wheeler', 'private_car', 'commercial')",
            name="ck_motor_requirements_vehicle_type",
        ),
        CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')",
            name="ck_motor_requirements_fuel_type",
        ),
        CheckConstraint(
            "cover_type IN ('third_party', 'own_damage', 'comprehensive')",
            name="ck_motor_requirements_cover_type",
        ),
        CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_requirements_zone"),
        CheckConstraint("expected_idv >= 0", name="ck_motor_requirements_idv"),
        CheckConstraint("previous_ncb_percent >= 0 AND previous_ncb_percent <= 50", name="ck_motor_requirements_ncb"),
        CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_motor_requirements_status"),
        Index(
            "uq_motor_requirements_tenant_number_active",
            "tenant_id",
            "requirement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_requirements_tenant_status", "tenant_id", "status"),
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
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(20), nullable=False)
    cover_type: Mapped[str] = mapped_column(String(20), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    make_model: Mapped[str] = mapped_column(String(200), nullable=False)
    manufacturing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    engine_cc: Mapped[int] = mapped_column(Integer, nullable=False)
    zone: Mapped[str] = mapped_column(String(10), nullable=False)
    expected_idv: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    previous_ncb_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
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


class MotorPlanSuggestion(SoftDeleteMixin, Base):
    """Motor plan suggestion linked to a MotorRequirement."""

    __tablename__ = "motor_plan_suggestions"
    __table_args__ = (
        CheckConstraint("quoted_base_premium >= 0", name="ck_motor_plan_suggestions_base"),
        CheckConstraint("quoted_gst_amount >= 0", name="ck_motor_plan_suggestions_gst"),
        CheckConstraint("quoted_total_premium >= 0", name="ck_motor_plan_suggestions_total"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_motor_plan_suggestions_score"),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'declined', 'expired')",
            name="ck_motor_plan_suggestions_status",
        ),
        Index("ix_motor_plan_suggestions_tenant_req", "tenant_id", "requirement_id"),
        Index("ix_motor_plan_suggestions_tenant_cust", "tenant_id", "customer_id"),
        Index("ix_motor_plan_suggestions_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False, index=True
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


class MotorProposal(SoftDeleteMixin, Base):
    """Motor insurance underwriting proposal."""

    __tablename__ = "motor_proposals"
    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('two_wheeler', 'private_car', 'commercial')",
            name="ck_motor_proposals_vehicle_type",
        ),
        CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')",
            name="ck_motor_proposals_fuel_type",
        ),
        CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_proposals_zone"),
        CheckConstraint("idv_amount >= 0", name="ck_motor_proposals_idv"),
        CheckConstraint("ncb_percent >= 0 AND ncb_percent <= 50", name="ck_motor_proposals_ncb"),
        CheckConstraint("tp_premium >= 0", name="ck_motor_proposals_tp"),
        CheckConstraint("od_premium >= 0", name="ck_motor_proposals_od"),
        CheckConstraint("ncb_discount_amount >= 0", name="ck_motor_proposals_ncb_disc"),
        CheckConstraint("addons_total >= 0", name="ck_motor_proposals_addons"),
        CheckConstraint("gst_amount >= 0", name="ck_motor_proposals_gst"),
        CheckConstraint("final_annual_premium >= 0", name="ck_motor_proposals_final"),
        CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_motor_proposals_uw_status",
        ),
        CheckConstraint(
            "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
            name="ck_motor_proposals_cust_status",
        ),
        Index(
            "uq_motor_proposals_tenant_number_active",
            "tenant_id",
            "proposal_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_proposals_tenant_status", "tenant_id", "underwriting_status"),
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
        UUID(as_uuid=True), ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(20), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(40), nullable=False)
    chassis_number_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    engine_number_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    make_model: Mapped[str] = mapped_column(String(200), nullable=False)
    manufacturing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    engine_cc: Mapped[int] = mapped_column(Integer, nullable=False)
    zone: Mapped[str] = mapped_column(String(10), nullable=False)
    idv_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    ncb_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    selected_addons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    tp_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    od_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    ncb_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    addons_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    final_annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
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


class MotorPolicy(SoftDeleteMixin, Base):
    """Issued motor insurance policy."""

    __tablename__ = "motor_policies"
    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('two_wheeler', 'private_car', 'commercial')",
            name="ck_motor_policies_vehicle_type",
        ),
        CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')",
            name="ck_motor_policies_fuel_type",
        ),
        CheckConstraint(
            "cover_type IN ('third_party', 'own_damage', 'comprehensive')",
            name="ck_motor_policies_cover_type",
        ),
        CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_policies_zone"),
        CheckConstraint("idv_amount >= 0", name="ck_motor_policies_idv"),
        CheckConstraint("ncb_percent >= 0 AND ncb_percent <= 50", name="ck_motor_policies_ncb"),
        CheckConstraint("compulsory_deductible >= 0", name="ck_motor_policies_deductible"),
        CheckConstraint("annual_premium >= 0", name="ck_motor_policies_annual_premium"),
        CheckConstraint("end_date >= start_date", name="ck_motor_policies_dates"),
        CheckConstraint(
            "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled')",
            name="ck_motor_policies_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_motor_policies_payment_status",
        ),
        Index(
            "uq_motor_policies_tenant_number_active",
            "tenant_id",
            "policy_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_motor_policies_proposal_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_policies_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_number: Mapped[str] = mapped_column(String(60), nullable=False)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_proposals.id", ondelete="RESTRICT"), nullable=False
    )
    renewal_of_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policies.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(20), nullable=False)
    cover_type: Mapped[str] = mapped_column(String(20), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(40), nullable=False)
    chassis_number_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    engine_number_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    make_model: Mapped[str] = mapped_column(String(200), nullable=False)
    manufacturing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    engine_cc: Mapped[int] = mapped_column(Integer, nullable=False)
    zone: Mapped[str] = mapped_column(String(10), nullable=False)
    idv_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    ncb_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    compulsory_deductible: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("1000.00"), server_default="1000.00"
    )
    selected_addons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    free_look_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    grace_period_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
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


class MotorPolicyPayment(SoftDeleteMixin, Base):
    """Manual payment ledger entry for a Motor policy."""

    __tablename__ = "motor_policy_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_motor_policy_payments_amount"),
        CheckConstraint(
            "payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')",
            name="ck_motor_policy_payments_mode",
        ),
        CheckConstraint(
            "status IN ('under_verification', 'verified', 'rejected')",
            name="ck_motor_policy_payments_status",
        ),
        Index("ix_motor_policy_payments_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_motor_policy_payments_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class MotorPolicyEndorsement(SoftDeleteMixin, Base):
    """Motor policy endorsement request (staff or portal)."""

    __tablename__ = "motor_policy_endorsements"
    __table_args__ = (
        CheckConstraint("source IN ('staff', 'portal')", name="ck_motor_policy_endorsements_source"),
        CheckConstraint(
            "endorsement_type IN ('ownership_transfer', 'ncb_correction', 'addon_update', 'contact_update', 'other')",
            name="ck_motor_policy_endorsements_type",
        ),
        CheckConstraint(
            "status IN ('requested', 'approved', 'rejected')",
            name="ck_motor_policy_endorsements_status",
        ),
        Index(
            "uq_motor_policy_endorsements_tenant_number_active",
            "tenant_id",
            "endorsement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_policy_endorsements_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_motor_policy_endorsements_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endorsement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False, index=True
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


class MotorCommissionLedger(SoftDeleteMixin, Base):
    """Motor agency commission accrual and payout ledger."""

    __tablename__ = "motor_commission_ledger"
    __table_args__ = (
        CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_motor_comm_ledger_rate"),
        CheckConstraint("base_ex_gst_amount >= 0", name="ck_motor_comm_ledger_base"),
        CheckConstraint("commission_amount >= 0", name="ck_motor_comm_ledger_amount"),
        CheckConstraint("status IN ('pending', 'paid')", name="ck_motor_comm_ledger_status"),
        Index("ix_motor_comm_ledger_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_motor_comm_ledger_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policy_payments.id", ondelete="SET NULL"), nullable=True, index=True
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


class MotorClaim(SoftDeleteMixin, Base):
    """Motor insurance claim (accident, theft, third-party, natural calamity)."""

    __tablename__ = "motor_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('accident', 'theft', 'third_party', 'natural_calamity')",
            name="ck_motor_claims_type",
        ),
        CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_motor_claims_reported_via"),
        CheckConstraint("estimated_repair_amount >= 0", name="ck_motor_claims_estimated"),
        CheckConstraint("depreciation_deduction >= 0", name="ck_motor_claims_depreciation"),
        CheckConstraint("deductible_applied >= 0", name="ck_motor_claims_deductible"),
        CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_motor_claims_approved"),
        CheckConstraint(
            "status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')",
            name="ck_motor_claims_status",
        ),
        Index(
            "uq_motor_claims_tenant_number_active",
            "tenant_id",
            "claim_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_motor_claims_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_policies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    claim_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reported_via: Mapped[str] = mapped_column(String(20), nullable=False, default="walk_in", server_default="walk_in")
    reporter_name: Mapped[str] = mapped_column(String(200), nullable=False)
    reporter_relation: Mapped[str] = mapped_column(String(60), nullable=False)
    reporter_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    incident_date: Mapped[date] = mapped_column(Date, nullable=False)
    incident_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    incident_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    garage_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_cashless: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    estimated_repair_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    depreciation_deduction: Mapped[Decimal] = mapped_column(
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


class MotorClaimHistory(Base):
    """Append-only status timeline for a Motor claim."""

    __tablename__ = "motor_claim_history"
    __table_args__ = (Index("ix_motor_claim_history_tenant_claim", "tenant_id", "claim_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("motor_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
