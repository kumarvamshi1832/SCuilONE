"""SCuilONE Software CRM Lifecycle Models (Phases 1, 2, 3, 5, 7, 8 — Excluding Phase 4).

Strictly additive, multi-tenant SQLAlchemy models that extend existing SoftwareRequirement,
SoftwareEstimate, SoftwareContract, SoftwareProject, SoftwareSprint, SoftwareTimeEntry,
SoftwareInvoice, and SupportTicket workflows without duplicating them.
"""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# =============================================================================
# PHASE 1 — REQUIREMENT VERSIONING & ATTACHMENTS
# =============================================================================


class SoftwareRequirementRevision(Base):
    __tablename__ = "software_requirement_revisions"
    __table_args__ = (
        UniqueConstraint("requirement_id", "revision_number", name="uq_sw_req_revision_num"),
        Index("ix_sw_req_revisions_tenant_req", "tenant_id", "requirement_id", "revision_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    requirement_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_requirements.id", ondelete="CASCADE"), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    changes_diff: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    change_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_visible_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_at_revision: Mapped[str] = mapped_column(String(40), nullable=False, default="Draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SoftwareRequirementAttachment(Base):
    __tablename__ = "software_requirement_attachments"
    __table_args__ = (
        Index("ix_sw_req_attachments_tenant_req", "tenant_id", "requirement_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    requirement_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_requirements.id", ondelete="CASCADE"), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    file_public_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


# =============================================================================
# PHASE 2 — PROJECT PHASES, TECHNICAL MILESTONES, TASKS, HANDOVER & FEEDBACK
# =============================================================================


class SoftwareProjectPhase(Base):
    __tablename__ = "software_project_phases"
    __table_args__ = (
        UniqueConstraint("project_id", "sequence", name="uq_sw_project_phase_seq"),
        UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_phase_id_tenant_proj"),
        CheckConstraint(
            "status IN ('Not Started', 'In Progress', 'Completed', 'Delayed', 'On Hold')",
            name="ck_sw_project_phase_status",
        ),
        CheckConstraint("progress_percent >= 0 AND progress_percent <= 100", name="ck_sw_project_phase_progress"),
        Index("ix_sw_project_phases_tenant_proj", "tenant_id", "project_id", "sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    planned_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Not Started", server_default="Not Started")
    progress_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareTechnicalMilestone(Base):
    """Technical delivery milestone (explicitly separate from financial SoftwareContractMilestone)."""

    __tablename__ = "software_technical_milestones"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Pending', 'In Progress', 'Awaiting Approval', 'Approved', 'Completed', 'Delayed')",
            name="ck_sw_tech_milestone_status",
        ),
        ForeignKeyConstraint(["phase_id", "tenant_id", "project_id"], ["software_project_phases.id", "software_project_phases.tenant_id", "software_project_phases.project_id"], name="fk_sw_ms_phase_tenant_proj", ondelete="SET NULL"),
        Index("ix_sw_tech_milestones_tenant_proj", "tenant_id", "project_id", "due_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    phase_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_phases.id", ondelete="SET NULL"), nullable=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    completion_condition: Mapped[str | None] = mapped_column(Text, nullable=True)
    deliverables: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending", server_default="Pending")
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requires_customer_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    customer_approved_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    customer_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    delay_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareProjectTask(Base):
    """Enhanced delivery task supporting hierarchy, dependencies, billability, and existing SoftwareTimeEntry link via activity_id."""

    __tablename__ = "software_project_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Todo', 'In Progress', 'Blocked', 'In Review', 'Completed', 'Cancelled')",
            name="ck_sw_project_task_status",
        ),
        CheckConstraint(
            "priority IN ('Low', 'Medium', 'High', 'Urgent')",
            name="ck_sw_project_task_priority",
        ),
        Index("ix_sw_project_tasks_tenant_proj_status", "tenant_id", "project_id", "status"),
        Index("ix_sw_project_tasks_phase", "tenant_id", "phase_id"),
        UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_task_id_tenant_proj"),
        ForeignKeyConstraint(["phase_id", "tenant_id", "project_id"], ["software_project_phases.id", "software_project_phases.tenant_id", "software_project_phases.project_id"], name="fk_sw_task_phase_tenant_proj", ondelete="SET NULL"),
        ForeignKeyConstraint(["change_request_id", "tenant_id", "project_id"], ["software_change_requests.id", "software_change_requests.tenant_id", "software_change_requests.project_id"], name="fk_sw_task_cr_tenant_proj", ondelete="SET NULL"),
        Index("ix_sw_project_tasks_cr", "tenant_id", "change_request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    phase_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_phases.id", ondelete="SET NULL"), nullable=True)
    sprint_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_sprints.id", ondelete="SET NULL"), nullable=True)
    parent_task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_tasks.id", ondelete="SET NULL"), nullable=True)
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_change_requests.id", ondelete="SET NULL"), nullable=True)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("activities.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="Medium", server_default="Medium")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Todo", server_default="Todo")
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    is_billable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    completion_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_system: Mapped[str | None] = mapped_column(String(30), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareProjectTaskDependency(Base):
    __tablename__ = "software_project_task_dependencies"
    __table_args__ = (
        UniqueConstraint("task_id", "depends_on_task_id", name="uq_sw_task_dep_pair"),
        CheckConstraint("task_id <> depends_on_task_id", name="ck_sw_task_dep_not_self"),
        Index("ix_sw_task_deps_tenant_task", "tenant_id", "task_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False)
    depends_on_task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False)
    dependency_type: Mapped[str] = mapped_column(String(30), nullable=False, default="finish_to_start", server_default="finish_to_start")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SoftwareProjectTaskComment(Base):
    __tablename__ = "software_project_task_comments"
    __table_args__ = (
        Index("ix_sw_task_comments_tenant_task", "tenant_id", "task_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False)
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SoftwareProjectTaskAttachment(Base):
    __tablename__ = "software_project_task_attachments"
    __table_args__ = (
        Index("ix_sw_task_attachments_tenant_task", "tenant_id", "task_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SoftwareProjectHandover(Base):
    """Final software project handover, deployment references, and warranty window (never stores raw secrets)."""

    __tablename__ = "software_project_handovers"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_sw_project_handover_project"),
        CheckConstraint(
            "status IN ('Draft', 'Submitted', 'Customer Accepted', 'Completed')",
            name="ck_sw_project_handover_status",
        ),
        CheckConstraint(
            "credentials_handover_status IN ('Not Started', 'Prepared', 'Handed Over Out-of-Band', 'Verified')",
            name="ck_sw_project_handover_creds_status",
        ),
        Index("ix_sw_project_handovers_tenant", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft", server_default="Draft")
    final_deliverables_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    deliverable_urls: Mapped[list | None] = mapped_column(JSON, nullable=True)
    deployment_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    deployment_environment: Mapped[str | None] = mapped_column(String(100), nullable=True)
    deployment_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_code_repo_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    documentation_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    credentials_handover_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Not Started", server_default="Not Started")
    warranty_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_accepted_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    customer_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acceptance_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareProjectFeedback(Base):
    __tablename__ = "software_project_feedback"
    __table_args__ = (
        CheckConstraint("rating IS NULL OR (rating >= 1 AND rating <= 5)", name="ck_sw_project_feedback_rating"),
        Index("ix_sw_project_feedback_tenant_proj", "tenant_id", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    portal_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="General")
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


# =============================================================================
# PHASE 3 — CHANGE REQUEST MANAGEMENT
# =============================================================================


class SoftwareChangeRequest(Base):
    __tablename__ = "software_change_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_number", name="uq_sw_cr_tenant_number"),
        UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_cr_id_tenant_proj"),
        CheckConstraint(
            "status IN ('Draft', 'Submitted', 'Under Review', 'Impact Assessment', "
            "'Awaiting Customer Approval', 'Approved', 'Rejected', 'In Progress', 'Completed', 'Cancelled')",
            name="ck_sw_cr_status",
        ),
        CheckConstraint("priority IN ('Low', 'Medium', 'High', 'Urgent')", name="ck_sw_cr_priority"),
        CheckConstraint("additional_cost >= 0", name="ck_sw_cr_cost_nonneg"),
        CheckConstraint("additional_estimated_hours >= 0", name="ck_sw_cr_hours_nonneg"),
        Index("ix_sw_cr_tenant_proj_status", "tenant_id", "project_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    request_number: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requested_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    request_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="Medium", server_default="Medium")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Submitted", server_default="Submitted")
    attachments: Mapped[list | None] = mapped_column(JSON, nullable=True)
    technical_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    additional_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    additional_estimated_hours: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    timeline_impact_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_target_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_decision_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    customer_decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_amendment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


# =============================================================================
# PHASE 5 — PROJECT EXPENSES
# =============================================================================


class SoftwareProjectExpense(Base):
    __tablename__ = "software_project_expenses"
    __table_args__ = (
        CheckConstraint(
            "category IN ('Third-Party API', 'Cloud Hosting', 'Software License', 'Domain', 'External Vendor', 'Other')",
            name="ck_sw_expense_category",
        ),
        CheckConstraint("approval_status IN ('Pending', 'Approved', 'Rejected')", name="ck_sw_expense_approval_status"),
        CheckConstraint("amount > 0", name="ck_sw_expense_amount_pos"),
        Index("ix_sw_expenses_tenant_proj_status", "tenant_id", "project_id", "approval_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    vendor_reference: Mapped[str | None] = mapped_column(String(180), nullable=True)
    receipt_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending", server_default="Pending")
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


# =============================================================================
# PHASE 7 — CONTRACT VERSIONING & AMENDMENTS
# =============================================================================


class SoftwareContractVersion(Base):
    __tablename__ = "software_contract_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_number", name="uq_sw_contract_version_num"),
        CheckConstraint(
            "status IN ('Draft', 'Sent', 'Signed', 'Superseded', 'Terminated')",
            name="ck_sw_contract_version_status",
        ),
        Index("ix_sw_contract_versions_tenant_contract", "tenant_id", "contract_id", "version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_change_requests.id", ondelete="SET NULL"), nullable=True)
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    amendment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    additional_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    additional_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contract_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    warranty_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_ownership_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidentiality_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    support_maintenance_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Draft", server_default="Draft")
    signer_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    signer_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    signed_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


# =============================================================================
# PHASE 8 — WARRANTY, AMC & SLA POLICIES
# =============================================================================


class SoftwareWarranty(Base):
    __tablename__ = "software_warranties"
    __table_args__ = (
        CheckConstraint("status IN ('Active', 'Expiring Soon', 'Expired', 'Void')", name="ck_sw_warranty_status"),
        CheckConstraint("end_date >= start_date", name="ck_sw_warranty_dates"),
        Index("ix_sw_warranties_tenant_proj", "tenant_id", "project_id", "end_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    covered_services: Mapped[str | None] = mapped_column(Text, nullable=True)
    excluded_services: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active", server_default="Active")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareAMC(Base):
    __tablename__ = "software_amcs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "amc_number", name="uq_sw_amc_tenant_number"),
        CheckConstraint(
            "maintenance_frequency IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Yearly')",
            name="ck_sw_amc_freq",
        ),
        CheckConstraint(
            "status IN ('Draft', 'Pending Customer Acceptance', 'Active', 'Renewal Due', 'Renewed', 'Expired', 'Cancelled')",
            name="ck_sw_amc_status",
        ),
        CheckConstraint("end_date >= start_date", name="ck_sw_amc_dates"),
        CheckConstraint("contract_amount >= 0", name="ck_sw_amc_amount"),
        Index("ix_sw_amcs_tenant_proj_status", "tenant_id", "project_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    amc_number: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    covered_services: Mapped[str | None] = mapped_column(Text, nullable=True)
    maintenance_frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="Quarterly", server_default="Quarterly")
    billing_cycle: Mapped[str | None] = mapped_column(String(20), nullable=True)
    next_invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    recurring_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    auto_send_recurring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    contract_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR", server_default="INR")
    status: Mapped[str] = mapped_column(String(35), nullable=False, default="Draft", server_default="Draft")
    parent_amc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("software_amcs.id", ondelete="SET NULL"), nullable=True)
    customer_accepted_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True)
    customer_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class SoftwareSLAPolicy(Base):
    __tablename__ = "software_sla_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "priority", "severity", name="uq_sw_sla_tenant_prio_sev"),
        CheckConstraint("priority IN ('Low', 'Medium', 'High', 'Urgent')", name="ck_sw_sla_priority"),
        CheckConstraint("severity IN ('S1', 'S2', 'S3', 'S4')", name="ck_sw_sla_severity"),
        CheckConstraint("first_response_minutes > 0 AND resolution_minutes > 0", name="ck_sw_sla_positive_mins"),
        Index("ix_sw_sla_policies_tenant_active", "tenant_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False, default="S3", server_default="S3")
    first_response_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    business_hours_start: Mapped[int] = mapped_column(Integer, nullable=False, default=9, server_default="9")
    business_hours_end: Mapped[int] = mapped_column(Integer, nullable=False, default=18, server_default="18")
    business_days: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: [0, 1, 2, 3, 4])
    escalation_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)
