"""Health Insurance foundation models (ins_* prefix, SoftDeleteMixin, Decimal money/percentages)."""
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


class InsInsurerProfile(SoftDeleteMixin, Base):
    """Insurer profile for a tenant (one active profile per tenant)."""

    __tablename__ = "ins_insurer_profiles"
    __table_args__ = (
        Index(
            "uq_ins_insurer_profiles_tenant_active",
            "tenant_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    irdai_registration_no: Mapped[str] = mapped_column(String(80), nullable=False)
    claims_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    claims_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grievance_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    gst_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsPlan(SoftDeleteMixin, Base):
    """Health insurance product plan offered by the insurer tenant."""

    __tablename__ = "ins_plans"
    __table_args__ = (
        CheckConstraint(
            "plan_type IN ('individual', 'family_floater', 'senior_citizen', 'top_up')",
            name="ck_ins_plans_type",
        ),
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_ins_plans_status"),
        CheckConstraint("min_entry_age >= 0 AND max_entry_age >= min_entry_age", name="ck_ins_plans_entry_age"),
        CheckConstraint("copay_percent >= 0 AND copay_percent <= 100", name="ck_ins_plans_copay_pct"),
        CheckConstraint("room_rent_cap_percent IS NULL OR (room_rent_cap_percent >= 0 AND room_rent_cap_percent <= 100)", name="ck_ins_plans_room_cap_pct"),
        CheckConstraint("icu_cap_percent IS NULL OR (icu_cap_percent >= 0 AND icu_cap_percent <= 100)", name="ck_ins_plans_icu_cap_pct"),
        CheckConstraint("floater_discount_percent >= 0 AND floater_discount_percent <= 100", name="ck_ins_plans_floater_pct"),
        CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_ins_plans_gst_pct"),
        CheckConstraint("deductible_amount >= 0", name="ck_ins_plans_deductible"),
        Index(
            "uq_ins_plans_tenant_code_active",
            "tenant_id",
            "plan_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_plans_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(60), nullable=False)
    plan_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    min_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18, server_default="18")
    max_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=65, server_default="65")
    sum_insured_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    tenure_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    initial_waiting_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    ped_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=36, server_default="36")
    specific_disease_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=24, server_default="24")
    copay_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    copay_from_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    room_rent_cap_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    icu_cap_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    proportionate_deduction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    proportionate_categories: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    floater_discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    gst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("18.00"), server_default="18.00")
    sub_limits: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    deductible_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    exclusions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsPlanRider(SoftDeleteMixin, Base):
    """Optional or mandatory add-on rider attached to an insurance plan."""

    __tablename__ = "ins_plan_riders"
    __table_args__ = (
        CheckConstraint("premium_type IN ('flat', 'percent')", name="ck_ins_riders_premium_type"),
        CheckConstraint("premium_value >= 0", name="ck_ins_riders_premium_val"),
        CheckConstraint("min_age IS NULL OR max_age IS NULL OR min_age <= max_age", name="ck_ins_riders_age_range"),
        Index("ix_ins_riders_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    premium_type: Mapped[str] = mapped_column(String(20), nullable=False, default="flat", server_default="flat")
    premium_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    min_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsPremiumRate(SoftDeleteMixin, Base):
    """Age-band, city-tier, sum-insured, and tenure base premium tariff table."""

    __tablename__ = "ins_premium_rates"
    __table_args__ = (
        CheckConstraint("age_min >= 0 AND age_min <= age_max", name="ck_ins_rates_age_range"),
        CheckConstraint("city_tier >= 1 AND city_tier <= 3", name="ck_ins_rates_city_tier"),
        CheckConstraint("tenure_years >= 1", name="ck_ins_rates_tenure"),
        CheckConstraint("sum_insured > 0", name="ck_ins_rates_sum_insured"),
        CheckConstraint("base_premium >= 0", name="ck_ins_rates_base_premium"),
        Index(
            "uq_ins_rates_natural_key_active",
            "plan_id",
            "age_min",
            "age_max",
            "city_tier",
            "sum_insured",
            "tenure_years",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_rates_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    age_min: Mapped[int] = mapped_column(Integer, nullable=False)
    age_max: Mapped[int] = mapped_column(Integer, nullable=False)
    city_tier: Mapped[int] = mapped_column(Integer, nullable=False)
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tenure_years: Mapped[int] = mapped_column(Integer, nullable=False)
    base_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsHospitalNetwork(SoftDeleteMixin, Base):
    """Empanelled network hospital for cashless or reimbursement claims."""

    __tablename__ = "ins_hospital_network"
    __table_args__ = (
        Index(
            "uq_ins_hospitals_tenant_code_active",
            "tenant_id",
            "hospital_code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_hospitals_tenant_city", "tenant_id", "city"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    hospital_code: Mapped[str] = mapped_column(String(60), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_cashless: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    specialties: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    empanelled_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsAgencyPlanCommission(SoftDeleteMixin, Base):
    """Commission percentages per active partner agency connection and insurance plan."""

    __tablename__ = "ins_agency_plan_commissions"
    __table_args__ = (
        CheckConstraint("first_year_percent >= 0 AND first_year_percent <= 100", name="ck_ins_comm_first_yr_pct"),
        CheckConstraint("renewal_percent >= 0 AND renewal_percent <= 100", name="ck_ins_comm_renewal_pct"),
        Index(
            "uq_ins_comm_conn_plan_eff_active",
            "company_agency_connection_id",
            "plan_id",
            "effective_from",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_comm_tenant_plan", "tenant_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_agency_connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("company_agency_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    first_year_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    renewal_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsCustomer(SoftDeleteMixin, Base):
    """Proposer / policyholder customer record with masked KYC identifier."""

    __tablename__ = "ins_customers"
    __table_args__ = (
        CheckConstraint("kyc_status IN ('pending', 'verified', 'rejected')", name="ck_ins_customers_kyc_status"),
        CheckConstraint("city_tier IS NULL OR (city_tier >= 1 AND city_tier <= 3)", name="ck_ins_customers_city_tier"),
        Index(
            "uq_ins_customers_tenant_phone_active",
            "tenant_id",
            "phone",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_ins_customers_tenant_contact_active",
            "tenant_id",
            "contact_id",
            unique=True,
            postgresql_where=text("contact_id IS NOT NULL AND deleted_at IS NULL"),
            sqlite_where=text("contact_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index("ix_ins_customers_tenant_phone", "tenant_id", "phone"),
        Index("ix_ins_customers_tenant_agency", "tenant_id", "source_agency_id"),
        Index("ix_ins_customers_tenant_core_lead", "tenant_id", "core_lead_id"),
        Index("ix_ins_customers_tenant_deal", "tenant_id", "deal_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    core_lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    city_tier: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pan: Mapped[str | None] = mapped_column(String(20), nullable=True)
    id_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    id_number_masked: Mapped[str | None] = mapped_column(String(4), nullable=True)
    kyc_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    source_agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    source_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsMember(SoftDeleteMixin, Base):
    """Insured member belonging to an insurance customer."""

    __tablename__ = "ins_members"
    __table_args__ = (
        CheckConstraint(
            "relation IN ('self', 'spouse', 'son', 'daughter', 'father', 'mother')",
            name="ck_ins_members_relation",
        ),
        Index("ix_ins_members_tenant_customer", "tenant_id", "customer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    relation: Mapped[str] = mapped_column(String(20), nullable=False)
    dob: Mapped[date] = mapped_column(Date, nullable=False)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    height_cm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_smoker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsMemberCondition(SoftDeleteMixin, Base):
    """Medical history / pre-existing condition for an insured member (underwriter/admin restricted)."""

    __tablename__ = "ins_member_conditions"
    __table_args__ = (
        Index("ix_ins_member_cond_tenant_member", "tenant_id", "member_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    condition_name: Mapped[str] = mapped_column(String(200), nullable=False)
    since_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    on_medication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsLead(SoftDeleteMixin, Base):
    """Health insurance sales pipeline lead."""

    __tablename__ = "ins_leads"
    __table_args__ = (
        CheckConstraint(
            "source IN ('call', 'walk_in', 'website', 'referral', 'agency')",
            name="ck_ins_leads_source",
        ),
        CheckConstraint(
            "status IN ('new', 'contacted', 'needs_captured', 'quote_sent', 'proposal_started', 'won', 'lost')",
            name="ck_ins_leads_status",
        ),
        Index(
            "uq_ins_leads_tenant_number_active",
            "tenant_id",
            "lead_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_leads_tenant_status", "tenant_id", "status"),
        Index("ix_ins_leads_tenant_agency", "tenant_id", "agency_id"),
        Index("ix_ins_leads_tenant_assigned", "tenant_id", "assigned_to"),
        Index("ix_ins_leads_tenant_followup", "tenant_id", "next_followup_at"),
        Index("ix_ins_leads_tenant_core_lead", "tenant_id", "core_lead_id"),
        Index("ix_ins_leads_tenant_contact", "tenant_id", "contact_id"),
        Index("ix_ins_leads_tenant_deal", "tenant_id", "deal_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    core_lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_number: Mapped[str] = mapped_column(String(60), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    interested_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="SET NULL"), nullable=True
    )
    sum_insured_wanted: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium", server_default="medium")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", server_default="new")
    lost_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_followup_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsLeadMember(SoftDeleteMixin, Base):
    """Association between an insurance lead and proposed insured members."""

    __tablename__ = "ins_lead_members"
    __table_args__ = (
        Index(
            "uq_ins_lead_members_active",
            "lead_id",
            "member_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_lead_members_tenant_lead", "tenant_id", "lead_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
class InsLeadActivity(SoftDeleteMixin, Base):
    """Sales follow-up activity log on an insurance lead."""

    __tablename__ = "ins_lead_activities"
    __table_args__ = (
        CheckConstraint("type IN ('call', 'whatsapp', 'meeting', 'note')", name="ck_ins_lead_act_type"),
        Index("ix_ins_lead_act_tenant_lead", "tenant_id", "lead_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(120), nullable=True)
    done_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    done_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    next_followup_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)







class InsPlanRequirement(SoftDeleteMixin, Base):
    """Customer/staff health insurance plan requirement for deterministic matching & quoting."""

    __tablename__ = "ins_plan_requirements"
    __table_args__ = (
        CheckConstraint(
            "plan_type IN ('individual', 'family_floater', 'senior_citizen', 'top_up')",
            name="ck_ins_plan_req_type",
        ),
        CheckConstraint("sum_insured_wanted > 0", name="ck_ins_plan_req_sum_insured"),
        CheckConstraint("tenure_years >= 1", name="ck_ins_plan_req_tenure"),
        CheckConstraint("city_tier >= 1 AND city_tier <= 3", name="ck_ins_plan_req_city_tier"),
        CheckConstraint("budget_max IS NULL OR budget_max >= 0", name="ck_ins_plan_req_budget"),
        CheckConstraint(
            "status IN ('submitted', 'matched', 'quoted', 'closed')",
            name="ck_ins_plan_req_status",
        ),
        Index("ix_ins_plan_req_tenant_customer", "tenant_id", "customer_id"),
        Index("ix_ins_plan_req_tenant_status", "tenant_id", "status"),
        Index("ix_ins_plan_req_tenant_contact", "tenant_id", "contact_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="SET NULL"), nullable=True
    )
    portal_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True
    )
    plan_type: Mapped[str] = mapped_column(String(30), nullable=False)
    sum_insured_wanted: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tenure_years: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    city_tier: Mapped[int] = mapped_column(Integer, nullable=False)
    budget_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    member_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="submitted", server_default="submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPlanSuggestion(SoftDeleteMixin, Base):
    """Staff-suggested plan with immutable premium breakdown snapshot and customer decision."""

    __tablename__ = "ins_plan_suggestions"
    __table_args__ = (
        CheckConstraint(
            "customer_decision IN ('pending', 'interested', 'declined')",
            name="ck_ins_plan_sugg_decision",
        ),
        CheckConstraint("estimated_base_premium >= 0", name="ck_ins_plan_sugg_base"),
        CheckConstraint("riders_total >= 0", name="ck_ins_plan_sugg_riders"),
        CheckConstraint("floater_discount >= 0", name="ck_ins_plan_sugg_discount"),
        CheckConstraint("gst_amount >= 0", name="ck_ins_plan_sugg_gst"),
        CheckConstraint("total_payable >= 0", name="ck_ins_plan_sugg_total"),
        Index(
            "uq_ins_plan_sugg_req_plan_active",
            "requirement_id",
            "plan_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_plan_sugg_tenant_req", "tenant_id", "requirement_id"),
        Index("ix_ins_plan_sugg_tenant_decision", "tenant_id", "customer_decision"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plan_requirements.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False
    )
    suggested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    estimated_base_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    riders_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    floater_discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_payable: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    breakdown_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    staff_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_decision: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsProposal(SoftDeleteMixin, Base):
    """Health insurance proposal & underwriting record."""

    __tablename__ = "ins_proposals"
    __table_args__ = (
        CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_ins_proposals_uw_status",
        ),
        CheckConstraint("base_payable >= 0", name="ck_ins_proposals_base_payable"),
        CheckConstraint("loading_percent >= 0 AND loading_percent <= 100", name="ck_ins_proposals_loading_pct"),
        CheckConstraint("loading_amount >= 0", name="ck_ins_proposals_loading_amt"),
        CheckConstraint("final_payable >= 0", name="ck_ins_proposals_final_payable"),
        CheckConstraint("customer_acceptance_status IN ('pending', 'accepted', 'declined')", name="ck_ins_proposals_cust_accept"),
        Index(
            "uq_ins_proposals_tenant_number_active",
            "tenant_id",
            "proposal_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_proposals_tenant_status", "tenant_id", "underwriting_status"),
        Index("ix_ins_proposals_tenant_customer", "tenant_id", "customer_id"),
        Index("ix_ins_proposals_tenant_agency", "tenant_id", "agency_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    proposal_number: Mapped[str] = mapped_column(String(60), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False
    )
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plan_requirements.id", ondelete="SET NULL"), nullable=True
    )
    suggestion_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plan_suggestions.id", ondelete="SET NULL"), nullable=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="SET NULL"), nullable=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    underwriter_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    base_payable: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    loading_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    loading_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    final_payable: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    form_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    medical_declaration: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    exclusions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    selected_riders: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    underwriting_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="draft", server_default="draft"
    )
    loading_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    underwriter_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_acceptance_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    customer_accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    more_info_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPolicy(SoftDeleteMixin, Base):
    """Issued or pending-payment health insurance policy."""

    __tablename__ = "ins_policies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'expired', 'cancelled')",
            name="ck_ins_policies_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_ins_policies_payment_status",
        ),
        CheckConstraint("sum_insured > 0", name="ck_ins_policies_sum_insured"),
        CheckConstraint("remaining_sum_insured >= 0", name="ck_ins_policies_rem_si"),
        CheckConstraint("total_premium >= 0", name="ck_ins_policies_total_prem"),
        CheckConstraint("loading_percent >= 0 AND loading_percent <= 100", name="ck_ins_policies_loading_pct"),
        CheckConstraint("copay_percent >= 0 AND copay_percent <= 100", name="ck_ins_policies_copay_pct"),
        CheckConstraint("deductible_amount >= 0", name="ck_ins_policies_deductible"),
        CheckConstraint("refund_status IN ('not_applicable', 'pending', 'processed')", name="ck_ins_policies_refund_status"),
        CheckConstraint("refund_amount IS NULL OR refund_amount >= 0", name="ck_ins_policies_refund_amt"),
        CheckConstraint("cumulative_bonus_percent >= 0 AND cumulative_bonus_percent <= 100", name="ck_ins_policies_cb_pct"),
        Index(
            "uq_ins_policies_tenant_number_active",
            "tenant_id",
            "policy_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_ins_policies_proposal_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_policies_tenant_status", "tenant_id", "status"),
        Index("ix_ins_policies_tenant_payment", "tenant_id", "payment_status"),
        Index("ix_ins_policies_tenant_customer", "tenant_id", "customer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_number: Mapped[str] = mapped_column(String(60), nullable=False)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_proposals.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="SET NULL"), nullable=True
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    renewal_of_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="SET NULL"), nullable=True
    )
    cumulative_bonus_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    remaining_sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    loading_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    exclusions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    selected_riders: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    sub_limits: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    deductible_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    copay_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    copay_from_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    room_rent_cap_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    icu_cap_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    proportionate_deduction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    initial_waiting_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    ped_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=36, server_default="36")
    specific_disease_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=24, server_default="24")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    free_look_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    grace_period_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    nominee_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    nominee_relation: Mapped[str | None] = mapped_column(String(50), nullable=True)
    nominee_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    policy_documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_payment", server_default="pending_payment"
    )
    payment_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", server_default="pending"
    )
    is_free_look_cancel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    refund_status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_applicable", server_default="not_applicable")
    refund_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    refund_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    refund_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPolicyMember(SoftDeleteMixin, Base):
    """Immutable snapshot of covered members and medical conditions on a policy."""

    __tablename__ = "ins_policy_members"
    __table_args__ = (
        CheckConstraint(
            "relation IN ('self', 'spouse', 'son', 'daughter', 'father', 'mother')",
            name="ck_ins_policy_members_relation",
        ),
        Index("ix_ins_policy_members_tenant_policy", "tenant_id", "policy_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_members.id", ondelete="SET NULL"), nullable=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    relation: Mapped[str] = mapped_column(String(20), nullable=False)
    dob: Mapped[date] = mapped_column(Date, nullable=False)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_smoker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    conditions_snapshot: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPolicyPayment(SoftDeleteMixin, Base):
    """Manual policy payment entry and finance verification."""

    __tablename__ = "ins_policy_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_ins_policy_pay_amount"),
        CheckConstraint(
            "verification_status IN ('under_verification', 'verified', 'rejected')",
            name="ck_ins_policy_pay_verif_status",
        ),
        Index("ix_ins_policy_pay_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_ins_policy_pay_tenant_status", "tenant_id", "verification_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False
    )
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_number: Mapped[str] = mapped_column(String(120), nullable=False)
    receipt_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="under_verification", server_default="under_verification"
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsClaim(SoftDeleteMixin, Base):
    """Health insurance cashless or reimbursement claim."""

    __tablename__ = "ins_claims"
    __table_args__ = (
        CheckConstraint("claim_type IN ('cashless', 'reimbursement')", name="ck_ins_claims_type"),
        CheckConstraint(
            "status IN ('submitted', 'under_review', 'query_raised', 'preauth_approved', 'approved', 'rejected', 'settled')",
            name="ck_ins_claims_status",
        ),
        CheckConstraint("claimed_amount >= 0", name="ck_ins_claims_claimed_amt"),
        CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_ins_claims_approved_amt"),
        CheckConstraint("settled_amount IS NULL OR settled_amount >= 0", name="ck_ins_claims_settled_amt"),
        Index(
            "uq_ins_claims_tenant_number_active",
            "tenant_id",
            "claim_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_claims_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_ins_claims_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_number: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False
    )
    policy_member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policy_members.id", ondelete="RESTRICT"), nullable=False
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_hospital_network.id", ondelete="SET NULL"), nullable=True
    )
    claim_type: Mapped[str] = mapped_column(String(20), nullable=False)
    diagnosis: Mapped[str] = mapped_column(String(300), nullable=False)
    procedure_category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_ped_related: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_specific_disease: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    admission_date: Mapped[date] = mapped_column(Date, nullable=False)
    discharge_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    room_rent_per_day: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    eligible_room_rent_per_day: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    preauth_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    settled_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    breakdown_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    documents: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", server_default="submitted")
    query_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    settlement_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsClaimStatusHistory(SoftDeleteMixin, Base):
    """Append-only status timeline for health insurance claims."""

    __tablename__ = "ins_claim_status_history"
    __table_args__ = (
        Index("ix_ins_claim_hist_tenant_claim", "tenant_id", "claim_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_claims.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsCommissionLedger(SoftDeleteMixin, Base):
    """Earned commission ledger entry created when a policy payment is verified."""

    __tablename__ = "ins_commission_ledger"
    __table_args__ = (
        CheckConstraint("commission_type IN ('new', 'renewal')", name="ck_ins_comm_ledger_type"),
        CheckConstraint("premium_amount >= 0", name="ck_ins_comm_ledger_prem"),
        CheckConstraint("commission_percent >= 0 AND commission_percent <= 100", name="ck_ins_comm_ledger_pct"),
        CheckConstraint("commission_amount >= 0", name="ck_ins_comm_ledger_amt"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'paid', 'rejected')",
            name="ck_ins_comm_ledger_status",
        ),
        Index(
            "uq_ins_comm_ledger_payment_active",
            "payment_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_comm_ledger_tenant_status", "tenant_id", "status"),
        Index("ix_ins_comm_ledger_tenant_agency", "tenant_id", "agency_id"),
        Index("ix_ins_comm_ledger_tenant_policy", "tenant_id", "policy_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policy_payments.id", ondelete="CASCADE"), nullable=False
    )
    agency_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    agent_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    commission_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_agency_plan_commissions.id", ondelete="SET NULL"), nullable=True
    )
    commission_type: Mapped[str] = mapped_column(String(20), nullable=False, default="new", server_default="new")
    premium_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    payout_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payout_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPolicyEndorsement(SoftDeleteMixin, Base):
    """Mid-term policy endorsement request (nominee update, add member, contact update)."""

    __tablename__ = "ins_policy_endorsements"
    __table_args__ = (
        CheckConstraint(
            "endorsement_type IN ('update_nominee', 'add_member', 'contact_update')",
            name="ck_ins_endorsement_type",
        ),
        CheckConstraint("pro_rata_premium >= 0", name="ck_ins_endorsement_prorata"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_ins_endorsement_status",
        ),
        Index(
            "uq_ins_endorsement_tenant_number_active",
            "tenant_id",
            "endorsement_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ins_endorsement_tenant_policy", "tenant_id", "policy_id"),
        Index("ix_ins_endorsement_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False
    )
    endorsement_number: Mapped[str] = mapped_column(String(60), nullable=False)
    endorsement_type: Mapped[str] = mapped_column(String(30), nullable=False)
    request_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    pro_rata_premium: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class InsPreauthEnhancement(SoftDeleteMixin, Base):
    """Additional pre-auth amount request on an approved Health cashless claim."""

    __tablename__ = "ins_preauth_enhancements"
    __table_args__ = (
        CheckConstraint("previous_approved_amount >= 0", name="ck_ins_preauth_enh_prev_amt"),
        CheckConstraint("additional_requested_amount > 0", name="ck_ins_preauth_enh_req_amt"),
        CheckConstraint(
            "approved_additional_amount IS NULL OR approved_additional_amount >= 0",
            name="ck_ins_preauth_enh_appr_amt",
        ),
        CheckConstraint(
            "status IN ('submitted', 'approved', 'partially_approved', 'rejected')",
            name="ck_ins_preauth_enh_status",
        ),
        Index("ix_ins_preauth_enh_tenant_claim", "tenant_id", "claim_id"),
        Index("ix_ins_preauth_enh_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ins_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_approved_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    additional_requested_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    medical_justification: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", server_default="submitted")
    approved_additional_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )
