"""Phases 5, 6 & 7: Software meetings/calls, sales targets, outgoing/Slack/inbound webhooks, and external task links.

Revision ID: s3t4u5v6w7x8
Revises: r2s3t4u5v6w7
Create Date: 2026-12-02 12:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "s3t4u5v6w7x8"
down_revision = "r2s3t4u5v6w7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # =========================================================================
    # PHASE 5: Software Meetings & Calls
    # =========================================================================
    op.create_table(
        "software_meetings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("meeting_type", sa.String(length=30), nullable=False, server_default="Meeting"),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("scheduled_start", sa.DateTime(), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(), nullable=True),
        sa.Column("actual_duration_minutes", sa.Integer(), nullable=True),
        sa.Column("location_or_link", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Scheduled"),
        sa.Column("outcome", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("next_step", sa.String(length=500), nullable=True),
        sa.Column("visible_to_customer", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reminder_sent_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("software_requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_requirements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_contracts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("meeting_type IN ('Call', 'Meeting', 'Demo', 'Workshop')", name="ck_sw_meetings_type"),
        sa.CheckConstraint("status IN ('Scheduled', 'Completed', 'Cancelled', 'No Show')", name="ck_sw_meetings_status"),
    )
    op.create_index("ix_sw_meetings_tenant_start", "software_meetings", ["tenant_id", "scheduled_start"])
    op.create_index("ix_sw_meetings_tenant_project", "software_meetings", ["tenant_id", "project_id"])
    op.create_index("ix_sw_meetings_tenant_owner", "software_meetings", ["tenant_id", "owner_id"])

    op.create_table(
        "software_meeting_attendees",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_meetings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attendee_type", sa.String(length=25), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("attendee_type IN ('internal_user', 'external_contact')", name="ck_sw_meeting_attendee_type"),
    )
    op.create_index("ix_sw_meeting_attendees_meeting", "software_meeting_attendees", ["tenant_id", "meeting_id"])

    # =========================================================================
    # PHASE 6: Sales Targets
    # =========================================================================
    op.create_table(
        "sales_targets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_type", sa.String(length=20), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("metric", sa.String(length=40), nullable=False, server_default="closed_won_value"),
        sa.Column("target_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", "metric", "period_start", "period_end", name="uq_sales_targets_user_metric_period"),
        sa.CheckConstraint("period_type IN ('Month', 'Quarter', 'Year')", name="ck_sales_targets_period_type"),
        sa.CheckConstraint("metric IN ('closed_won_value', 'new_leads', 'meetings_held')", name="ck_sales_targets_metric"),
        sa.CheckConstraint("period_end >= period_start", name="ck_sales_targets_dates"),
        sa.CheckConstraint("target_value >= 0", name="ck_sales_targets_nonnegative"),
    )
    op.create_index("ix_sales_targets_tenant_user", "sales_targets", ["tenant_id", "user_id"])

    # =========================================================================
    # PHASE 7: Webhooks (Outgoing, Slack, Inbound GitHub/Jira) & Task external refs
    # =========================================================================
    op.create_table(
        "webhook_endpoints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("channel_type", sa.String(length=20), nullable=False, server_default="generic"),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("secret_encrypted", sa.Text(), nullable=False),
        sa.Column("subscribed_events", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("channel_type IN ('generic', 'slack')", name="ck_webhook_endpoints_channel_type"),
    )
    op.create_index("ix_webhook_endpoints_tenant_active", "webhook_endpoints", ["tenant_id", "is_active"])

    op.create_table(
        "webhook_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endpoint_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False, unique=True),
        sa.Column("event_name", sa.String(length=80), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("last_response_code", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('Pending', 'Delivered', 'Failed', 'Dead')", name="ck_webhook_deliveries_status"),
    )
    op.create_index("ix_webhook_deliveries_tenant_endpoint", "webhook_deliveries", ["tenant_id", "endpoint_id"])
    op.create_index("ix_webhook_deliveries_status_retry", "webhook_deliveries", ["status", "next_retry_at"])

    op.create_table(
        "project_inbound_webhooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("software_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("secret_encrypted", sa.Text(), nullable=False),
        sa.Column("target_status", sa.String(length=20), nullable=False, server_default="Completed"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", "project_id", "provider", name="uq_proj_inbound_webhook_provider"),
        sa.CheckConstraint("provider IN ('github', 'jira')", name="ck_proj_inbound_webhook_provider"),
    )

    op.add_column("software_project_tasks", sa.Column("external_system", sa.String(length=30), nullable=True))
    op.add_column("software_project_tasks", sa.Column("external_id", sa.String(length=120), nullable=True))
    op.add_column("software_project_tasks", sa.Column("external_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("software_project_tasks", "external_url")
    op.drop_column("software_project_tasks", "external_id")
    op.drop_column("software_project_tasks", "external_system")
    op.drop_table("project_inbound_webhooks")
    op.drop_index("ix_webhook_deliveries_status_retry", table_name="webhook_deliveries")
    op.drop_index("ix_webhook_deliveries_tenant_endpoint", table_name="webhook_deliveries")
    op.drop_table("webhook_deliveries")
    op.drop_index("ix_webhook_endpoints_tenant_active", table_name="webhook_endpoints")
    op.drop_table("webhook_endpoints")
    op.drop_index("ix_sales_targets_tenant_user", table_name="sales_targets")
    op.drop_table("sales_targets")
    op.drop_index("ix_sw_meeting_attendees_meeting", table_name="software_meeting_attendees")
    op.drop_table("software_meeting_attendees")
    op.drop_index("ix_sw_meetings_tenant_owner", table_name="software_meetings")
    op.drop_index("ix_sw_meetings_tenant_project", table_name="software_meetings")
    op.drop_index("ix_sw_meetings_tenant_start", table_name="software_meetings")
    op.drop_table("software_meetings")
