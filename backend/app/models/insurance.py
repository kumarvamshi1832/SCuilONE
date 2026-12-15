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
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)
