

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "n8g4d1h5e761"
down_revision = "m7f3c9h4d650"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. Extend existing software_requirements (Phase 1)
    # -------------------------------------------------------------------------
    op.add_column("software_requirements", sa.Column("current_revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("software_requirements", sa.Column("internal_notes", sa.Text(), nullable=True))
    op.add_column("software_requirements", sa.Column("customer_visible_notes", sa.Text(), nullable=True))
    op.add_column("software_requirements", sa.Column("approval_status", sa.String(length=40), nullable=False, server_default="Draft"))
    op.add_column("software_requirements", sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_requirements", sa.Column("approved_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_requirements", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("software_requirements", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column("software_requirements", sa.Column("modified_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_requirements", sa.Column("linked_estimate_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_estimates.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_requirements", sa.Column("linked_contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_requirements", sa.Column("linked_project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="SET NULL"), nullable=True))

    op.create_table(
        "software_requirement_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("changes_diff", sa.JSON(), nullable=True),
        sa.Column("change_summary", sa.String(length=500), nullable=True),
        sa.Column("internal_notes", sa.Text(), nullable=True),
        sa.Column("customer_visible_notes", sa.Text(), nullable=True),
        sa.Column("status_at_revision", sa.String(length=40), nullable=False, server_default="Draft"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("requirement_id", "revision_number", name="uq_sw_req_revision_num"),
    )
    op.create_index("ix_sw_req_revisions_tenant_req", "software_requirement_revisions", ["tenant_id", "requirement_id", "revision_number"])

    op.create_table(
        "software_requirement_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_url", sa.Text(), nullable=False),
        sa.Column("file_public_id", sa.String(length=255), nullable=True),
        sa.Column("mime_type", sa.String(length=120), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sw_req_attachments_tenant_req", "software_requirement_attachments", ["tenant_id", "requirement_id"])

    # -------------------------------------------------------------------------
    # 2. Change Requests (Phase 3 — created before tasks so tasks can FK to it)
    # -------------------------------------------------------------------------
    op.create_table(
        "software_change_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("request_number", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("request_date", sa.Date(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="Medium"),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="Submitted"),
        sa.Column("attachments", sa.JSON(), nullable=True),
        sa.Column("technical_impact", sa.Text(), nullable=True),
        sa.Column("additional_cost", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("additional_estimated_hours", sa.Numeric(8, 2), nullable=False, server_default="0.00"),
        sa.Column("timeline_impact_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_target_end_date", sa.Date(), nullable=True),
        sa.Column("customer_decision_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("contract_amendment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "request_number", name="uq_sw_cr_tenant_number"),
        sa.UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_cr_id_tenant_proj"),
        sa.CheckConstraint(
            "status IN ('Draft', 'Submitted', 'Under Review', 'Impact Assessment', "
            "'Awaiting Customer Approval', 'Approved', 'Rejected', 'In Progress', 'Completed', 'Cancelled')",
            name="ck_sw_cr_status",
        ),
        sa.CheckConstraint("priority IN ('Low', 'Medium', 'High', 'Urgent')", name="ck_sw_cr_priority"),
        sa.CheckConstraint("additional_cost >= 0", name="ck_sw_cr_cost_nonneg"),
        sa.CheckConstraint("additional_estimated_hours >= 0", name="ck_sw_cr_hours_nonneg"),
    )
    op.create_index("ix_sw_cr_tenant_proj_status", "software_change_requests", ["tenant_id", "project_id", "status"])

    # -------------------------------------------------------------------------
    # 3. Project Phases, Technical Milestones, Tasks, Handover & Feedback (Phase 2)
    # -------------------------------------------------------------------------
    op.create_table(
        "software_project_phases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("planned_start_date", sa.Date(), nullable=True),
        sa.Column("planned_end_date", sa.Date(), nullable=True),
        sa.Column("planned_duration_days", sa.Integer(), nullable=True),
        sa.Column("actual_start_date", sa.Date(), nullable=True),
        sa.Column("actual_completion_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="Not Started"),
        sa.Column("progress_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("completion_notes", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("project_id", "sequence", name="uq_sw_project_phase_seq"),
        sa.UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_phase_id_tenant_proj"),
        sa.CheckConstraint("status IN ('Not Started', 'In Progress', 'Completed', 'Delayed', 'On Hold')", name="ck_sw_project_phase_status"),
        sa.CheckConstraint("progress_percent >= 0 AND progress_percent <= 100", name="ck_sw_project_phase_progress"),
    )
    op.create_index("ix_sw_project_phases_tenant_proj", "software_project_phases", ["tenant_id", "project_id", "sequence"])

    op.create_table(
        "software_technical_milestones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phase_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_phases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("completion_condition", sa.Text(), nullable=True),
        sa.Column("deliverables", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("completion_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="Pending"),
        sa.Column("responsible_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requires_customer_approval", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("customer_approved_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("delay_reason", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('Pending', 'In Progress', 'Awaiting Approval', 'Approved', 'Completed', 'Delayed')", name="ck_sw_tech_milestone_status"),
        sa.ForeignKeyConstraint(["phase_id", "tenant_id", "project_id"], ["software_project_phases.id", "software_project_phases.tenant_id", "software_project_phases.project_id"], name="fk_sw_ms_phase_tenant_proj", ondelete="SET NULL"),
    )
    op.create_index("ix_sw_tech_milestones_tenant_proj", "software_technical_milestones", ["tenant_id", "project_id", "due_date"])

    op.create_table(
        "software_project_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phase_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_phases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sprint_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_sprints.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("change_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_change_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("activity_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("activities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="Medium"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Todo"),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_hours", sa.Numeric(8, 2), nullable=False, server_default="0.00"),
        sa.Column("is_billable", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("completion_evidence", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('Todo', 'In Progress', 'Blocked', 'In Review', 'Completed', 'Cancelled')", name="ck_sw_project_task_status"),
        sa.CheckConstraint("priority IN ('Low', 'Medium', 'High', 'Urgent')", name="ck_sw_project_task_priority"),
        sa.UniqueConstraint("id", "tenant_id", "project_id", name="uq_sw_task_id_tenant_proj"),
        sa.ForeignKeyConstraint(["phase_id", "tenant_id", "project_id"], ["software_project_phases.id", "software_project_phases.tenant_id", "software_project_phases.project_id"], name="fk_sw_task_phase_tenant_proj", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["change_request_id", "tenant_id", "project_id"], ["software_change_requests.id", "software_change_requests.tenant_id", "software_change_requests.project_id"], name="fk_sw_task_cr_tenant_proj", ondelete="SET NULL"),
    )
    op.create_index("ix_sw_project_tasks_tenant_proj_status", "software_project_tasks", ["tenant_id", "project_id", "status"])
    op.create_index("ix_sw_project_tasks_phase", "software_project_tasks", ["tenant_id", "phase_id"])
    op.create_index("ix_sw_project_tasks_cr", "software_project_tasks", ["tenant_id", "change_request_id"])

    op.create_table(
        "software_project_task_dependencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("depends_on_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dependency_type", sa.String(length=30), nullable=False, server_default="finish_to_start"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("task_id", "depends_on_task_id", name="uq_sw_task_dep_pair"),
        sa.CheckConstraint("task_id <> depends_on_task_id", name="ck_sw_task_dep_not_self"),
    )
    op.create_index("ix_sw_task_deps_tenant_task", "software_project_task_dependencies", ["tenant_id", "task_id"])

    op.create_table(
        "software_project_task_comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sw_task_comments_tenant_task", "software_project_task_comments", ["tenant_id", "task_id", "created_at"])

    op.create_table(
        "software_project_task_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_project_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_url", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sw_task_attachments_tenant_task", "software_project_task_attachments", ["tenant_id", "task_id"])

    op.create_table(
        "software_project_handovers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="Draft"),
        sa.Column("final_deliverables_summary", sa.Text(), nullable=True),
        sa.Column("deliverable_urls", sa.JSON(), nullable=True),
        sa.Column("deployment_url", sa.String(length=500), nullable=True),
        sa.Column("deployment_environment", sa.String(length=100), nullable=True),
        sa.Column("deployment_notes", sa.Text(), nullable=True),
        sa.Column("source_code_repo_ref", sa.String(length=500), nullable=True),
        sa.Column("documentation_ref", sa.String(length=500), nullable=True),
        sa.Column("credentials_handover_status", sa.String(length=40), nullable=False, server_default="Not Started"),
        sa.Column("warranty_start_date", sa.Date(), nullable=True),
        sa.Column("warranty_end_date", sa.Date(), nullable=True),
        sa.Column("customer_accepted_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acceptance_notes", sa.Text(), nullable=True),
        sa.Column("completed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("project_id", name="uq_sw_project_handover_project"),
        sa.CheckConstraint("status IN ('Draft', 'Submitted', 'Customer Accepted', 'Completed')", name="ck_sw_project_handover_status"),
        sa.CheckConstraint("credentials_handover_status IN ('Not Started', 'Prepared', 'Handed Over Out-of-Band', 'Verified')", name="ck_sw_project_handover_creds_status"),
    )
    op.create_index("ix_sw_project_handovers_tenant", "software_project_handovers", ["tenant_id", "status"])

    op.create_table(
        "software_project_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False, server_default="General"),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating IS NULL OR (rating >= 1 AND rating <= 5)", name="ck_sw_project_feedback_rating"),
    )
    op.create_index("ix_sw_project_feedback_tenant_proj", "software_project_feedback", ["tenant_id", "project_id"])

    # -------------------------------------------------------------------------
    # 4. Project Expenses (Phase 5)
    # -------------------------------------------------------------------------
    op.create_table(
        "software_project_expenses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("vendor_reference", sa.String(length=180), nullable=True),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("approval_status", sa.String(length=20), nullable=False, server_default="Pending"),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("category IN ('Third-Party API', 'Cloud Hosting', 'Software License', 'Domain', 'External Vendor', 'Other')", name="ck_sw_expense_category"),
        sa.CheckConstraint("approval_status IN ('Pending', 'Approved', 'Rejected')", name="ck_sw_expense_approval_status"),
        sa.CheckConstraint("amount > 0", name="ck_sw_expense_amount_pos"),
    )
    op.create_index("ix_sw_expenses_tenant_proj_status", "software_project_expenses", ["tenant_id", "project_id", "approval_status"])

    # -------------------------------------------------------------------------
    # 5. Contract Legal Fields & Versioning (Phase 7)
    # -------------------------------------------------------------------------
    op.add_column("software_contracts", sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("software_contracts", sa.Column("warranty_terms", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("ip_ownership_terms", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("confidentiality_terms", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("support_maintenance_terms", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("renewal_of_contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_contracts", sa.Column("termination_date", sa.Date(), nullable=True))
    op.add_column("software_contracts", sa.Column("termination_reason", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("terminated_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("software_contracts", sa.Column("signer_name", sa.String(length=180), nullable=True))
    op.add_column("software_contracts", sa.Column("signer_reference", sa.String(length=255), nullable=True))
    op.add_column("software_contracts", sa.Column("signed_document_url", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("signed_document_sha256", sa.String(length=64), nullable=True))
    op.add_column("software_contracts", sa.Column("signed_consent_text", sa.Text(), nullable=True))
    op.add_column("software_contracts", sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "software_contract_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("change_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_change_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_amendment", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("amendment_reason", sa.Text(), nullable=True),
        sa.Column("additional_cost", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("additional_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("document_url", sa.Text(), nullable=True),
        sa.Column("document_sha256", sa.String(length=64), nullable=True),
        sa.Column("contract_snapshot", sa.JSON(), nullable=False),
        sa.Column("warranty_terms", sa.Text(), nullable=True),
        sa.Column("ip_ownership_terms", sa.Text(), nullable=True),
        sa.Column("confidentiality_terms", sa.Text(), nullable=True),
        sa.Column("support_maintenance_terms", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Draft"),
        sa.Column("signer_name", sa.String(length=180), nullable=True),
        sa.Column("signer_reference", sa.String(length=255), nullable=True),
        sa.Column("signed_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_text", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("contract_id", "version_number", name="uq_sw_contract_version_num"),
        sa.CheckConstraint("status IN ('Draft', 'Sent', 'Signed', 'Superseded', 'Terminated')", name="ck_sw_contract_version_status"),
    )
    op.create_index("ix_sw_contract_versions_tenant_contract", "software_contract_versions", ["tenant_id", "contract_id", "version_number"])

    # -------------------------------------------------------------------------
    # 6. Warranty, AMC, SLA Policies & SupportTicket Extensions (Phase 8)
    # -------------------------------------------------------------------------
    op.create_table(
        "software_warranties",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("covered_services", sa.Text(), nullable=True),
        sa.Column("excluded_services", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Active"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('Active', 'Expiring Soon', 'Expired', 'Void')", name="ck_sw_warranty_status"),
        sa.CheckConstraint("end_date >= start_date", name="ck_sw_warranty_dates"),
    )
    op.create_index("ix_sw_warranties_tenant_proj", "software_warranties", ["tenant_id", "project_id", "end_date"])

    op.create_table(
        "software_amcs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amc_number", sa.String(length=40), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("covered_services", sa.Text(), nullable=True),
        sa.Column("maintenance_frequency", sa.String(length=20), nullable=False, server_default="Quarterly"),
        sa.Column("contract_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=35), nullable=False, server_default="Draft"),
        sa.Column("parent_amc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_amcs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_accepted_by_portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "amc_number", name="uq_sw_amc_tenant_number"),
        sa.CheckConstraint("maintenance_frequency IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Yearly')", name="ck_sw_amc_freq"),
        sa.CheckConstraint("status IN ('Draft', 'Pending Customer Acceptance', 'Active', 'Renewal Due', 'Renewed', 'Expired', 'Cancelled')", name="ck_sw_amc_status"),
        sa.CheckConstraint("end_date >= start_date", name="ck_sw_amc_dates"),
        sa.CheckConstraint("contract_amount >= 0", name="ck_sw_amc_amount"),
    )
    op.create_index("ix_sw_amcs_tenant_proj_status", "software_amcs", ["tenant_id", "project_id", "status"])

    op.create_table(
        "software_sla_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("severity", sa.String(length=10), nullable=False, server_default="S3"),
        sa.Column("first_response_minutes", sa.Integer(), nullable=False),
        sa.Column("resolution_minutes", sa.Integer(), nullable=False),
        sa.Column("business_hours_start", sa.Integer(), nullable=False, server_default="9"),
        sa.Column("business_hours_end", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("business_days", sa.JSON(), nullable=False),
        sa.Column("escalation_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "priority", "severity", name="uq_sw_sla_tenant_prio_sev"),
        sa.CheckConstraint("priority IN ('Low', 'Medium', 'High', 'Urgent')", name="ck_sw_sla_priority"),
        sa.CheckConstraint("severity IN ('S1', 'S2', 'S3', 'S4')", name="ck_sw_sla_severity"),
        sa.CheckConstraint("first_response_minutes > 0 AND resolution_minutes > 0", name="ck_sw_sla_positive_mins"),
    )
    op.create_index("ix_sw_sla_policies_tenant_active", "software_sla_policies", ["tenant_id", "is_active"])

    # Extend support_tickets
    op.add_column("support_tickets", sa.Column("ticket_type", sa.String(length=40), nullable=False, server_default="General Query"))
    op.add_column("support_tickets", sa.Column("severity", sa.String(length=10), nullable=False, server_default="S3"))
    op.add_column("support_tickets", sa.Column("software_contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True))
    op.add_column("support_tickets", sa.Column("warranty_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_warranties.id", ondelete="SET NULL"), nullable=True))
    op.add_column("support_tickets", sa.Column("amc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_amcs.id", ondelete="SET NULL"), nullable=True))
    op.add_column("support_tickets", sa.Column("sla_policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_sla_policies.id", ondelete="SET NULL"), nullable=True))
    op.add_column("support_tickets", sa.Column("first_response_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("first_responded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("resolution_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("sla_paused_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("sla_paused_minutes", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("support_tickets", sa.Column("first_response_breached", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("support_tickets", sa.Column("sla_breached", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("support_tickets", sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("escalated_to_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("support_tickets", sa.Column("reopen_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    for col in [
        "reopen_count", "escalated_to_user_id", "escalated_at", "sla_breached", "first_response_breached",
        "sla_paused_minutes", "sla_paused_at", "resolution_due_at", "first_responded_at",
        "first_response_due_at", "sla_policy_id", "amc_id", "warranty_id",
        "software_contract_id", "severity", "ticket_type",
    ]:
        op.drop_column("support_tickets", col)

    op.drop_table("software_sla_policies")
    op.drop_table("software_amcs")
    op.drop_table("software_warranties")
    op.drop_table("software_contract_versions")

    for col in [
        "signed_at", "signed_consent_text", "signed_document_sha256", "signed_document_url",
        "signer_reference", "signer_name", "terminated_by", "termination_reason",
        "termination_date", "renewal_of_contract_id", "support_maintenance_terms",
        "confidentiality_terms", "ip_ownership_terms", "warranty_terms", "current_version",
    ]:
        op.drop_column("software_contracts", col)

    op.drop_table("software_project_expenses")
    op.drop_table("software_project_feedback")
    op.drop_table("software_project_handovers")
    op.drop_table("software_project_task_attachments")
    op.drop_table("software_project_task_comments")
    op.drop_table("software_project_task_dependencies")
    op.drop_table("software_project_tasks")
    op.drop_table("software_technical_milestones")
    op.drop_table("software_project_phases")
    op.drop_table("software_change_requests")
    op.drop_table("software_requirement_attachments")
    op.drop_table("software_requirement_revisions")

    for col in [
        "linked_project_id", "linked_contract_id", "linked_estimate_id", "modified_by",
        "rejection_reason", "approved_at", "approved_by_portal_user_id", "approved_by_user_id",
        "approval_status", "customer_visible_notes", "internal_notes", "current_revision",
    ]:
        op.drop_column("software_requirements", col)
