
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator




class RequirementRevisionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    software_type: str | None = Field(default=None, max_length=100)
    platforms: list[str] | None = None
    integrations: list[str] | None = None
    min_budget: Decimal | None = Field(default=None, ge=0)
    max_budget: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=10)
    target_date: date | None = None
    priority: Literal["Low", "Medium", "High", "Urgent"] | None = None
    assigned_to: UUID | None = None
    internal_notes: str | None = None
    customer_visible_notes: str | None = None
    change_summary: str | None = Field(default=None, max_length=500)


class RequirementWorkflowAction(BaseModel):
    target_status: Literal["Draft", "Internal Review", "Customer Review", "Approved", "Rejected"]
    notes: str | None = None
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def validate_reject(self):
        if self.target_status == "Rejected" and not (self.rejection_reason or "").strip():
            raise ValueError("rejection_reason is required when rejecting a requirement.")
        return self


class RequirementAttachmentCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    file_url: str = Field(min_length=1)
    mime_type: str | None = Field(default=None, max_length=120)
    file_size: int | None = Field(default=None, ge=0)
    is_customer_visible: bool = True


class RequirementConvertToEstimateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    billing_type: Literal["Fixed Price", "Time & Material", "Monthly Retainer"] = "Fixed Price"
    hourly_rate: Decimal | None = Field(default=None, gt=0)
    retainer_amount: Decimal | None = Field(default=None, gt=0)
    included_hours: Decimal | None = Field(default=None, ge=0)
    overage_hourly_rate: Decimal | None = Field(default=None, gt=0)
    billing_cycle: Literal["Monthly", "Quarterly", "Annual"] | None = None
    unused_hours_policy: Literal["Expire", "Carry Forward"] | None = None
    currency: str | None = Field(default=None, max_length=10)
    expiry_date: date | None = None
    terms_and_conditions: str | None = None


# =============================================================================
# PHASE 2 — PROJECT PHASES, TECHNICAL MILESTONES, TASKS & HANDOVER
# =============================================================================


class ProjectPhaseCreate(BaseModel):
    sequence: int = Field(ge=1)
    name: str = Field(min_length=2, max_length=180)
    description: str | None = None
    planned_start_date: date | None = None
    planned_end_date: date | None = None
    planned_duration_days: int | None = Field(default=None, ge=1)
    assigned_user_id: UUID | None = None
    is_customer_visible: bool = True


class ProjectPhaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = None
    planned_start_date: date | None = None
    planned_end_date: date | None = None
    planned_duration_days: int | None = Field(default=None, ge=1)
    actual_start_date: date | None = None
    actual_completion_date: date | None = None
    status: Literal["Not Started", "In Progress", "Completed", "Delayed", "On Hold"] | None = None
    progress_percent: Decimal | None = Field(default=None, ge=0, le=100)
    assigned_user_id: UUID | None = None
    is_customer_visible: bool | None = None
    completion_notes: str | None = None


class TechnicalMilestoneCreate(BaseModel):
    phase_id: UUID | None = None
    sequence: int = Field(default=1, ge=1)
    name: str = Field(min_length=2, max_length=200)
    completion_condition: str | None = None
    deliverables: str | None = None
    due_date: date | None = None
    responsible_user_id: UUID | None = None
    requires_customer_approval: bool = False
    is_customer_visible: bool = True


class TechnicalMilestoneUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    completion_condition: str | None = None
    deliverables: str | None = None
    due_date: date | None = None
    completion_date: date | None = None
    status: Literal["Pending", "In Progress", "Awaiting Approval", "Approved", "Completed", "Delayed"] | None = None
    responsible_user_id: UUID | None = None
    requires_customer_approval: bool | None = None
    is_customer_visible: bool | None = None
    delay_reason: str | None = None


class ProjectTaskCreate(BaseModel):
    phase_id: UUID | None = None
    sprint_id: UUID | None = None
    parent_task_id: UUID | None = None
    change_request_id: UUID | None = None
    activity_id: UUID | None = None
    title: str = Field(min_length=2, max_length=255)
    description: str | None = None
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    assigned_user_id: UUID | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimated_hours: Decimal = Field(default=Decimal("0.00"), ge=0)
    is_billable: bool = True
    is_customer_visible: bool = False


class ProjectTaskUpdate(BaseModel):
    phase_id: UUID | None = None
    sprint_id: UUID | None = None
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    priority: Literal["Low", "Medium", "High", "Urgent"] | None = None
    status: Literal["Todo", "In Progress", "Blocked", "In Review", "Completed", "Cancelled"] | None = None
    assigned_user_id: UUID | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimated_hours: Decimal | None = Field(default=None, ge=0)
    is_billable: bool | None = None
    is_customer_visible: bool | None = None
    completion_evidence: str | None = None


class TaskDependencyCreate(BaseModel):
    depends_on_task_id: UUID
    dependency_type: Literal["finish_to_start"] = "finish_to_start"


class TaskCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    is_internal: bool = True


class TaskAttachmentCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    file_url: str = Field(min_length=1)
    mime_type: str | None = None
    file_size: int | None = Field(default=None, ge=0)
    is_customer_visible: bool = False


class ProjectHandoverUpsert(BaseModel):
    final_deliverables_summary: str | None = None
    deliverable_urls: list[str] | None = None
    deployment_url: str | None = Field(default=None, max_length=500)
    deployment_environment: str | None = Field(default=None, max_length=100)
    deployment_notes: str | None = None
    source_code_repo_ref: str | None = Field(default=None, max_length=500)
    documentation_ref: str | None = Field(default=None, max_length=500)
    credentials_handover_status: Literal["Not Started", "Prepared", "Handed Over Out-of-Band", "Verified"] = "Not Started"
    warranty_start_date: date | None = None
    warranty_end_date: date | None = None
    submit_for_customer_acceptance: bool = False


class ProjectFeedbackCreate(BaseModel):
    category: str = Field(default="General", max_length=50)
    rating: int | None = Field(default=None, ge=1, le=5)
    comments: str = Field(min_length=1, max_length=5000)


# =============================================================================
# PHASE 3 — CHANGE REQUEST MANAGEMENT
# =============================================================================


class ChangeRequestCreate(BaseModel):
    project_id: UUID
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    reason: str | None = None
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    attachments: list[str] | None = None


class ChangeRequestImpactUpdate(BaseModel):
    technical_impact: str = Field(min_length=3)
    additional_cost: Decimal = Field(ge=0)
    currency: str = Field(default="INR", max_length=10)
    additional_estimated_hours: Decimal = Field(ge=0)
    timeline_impact_days: int = Field(ge=0)
    new_target_end_date: date | None = None
    send_for_customer_approval: bool = True


class ChangeRequestDecision(BaseModel):
    decision: Literal["Approved", "Rejected"]
    rejection_reason: str | None = None
    create_contract_amendment: bool = True
    create_project_task: bool = True

    @model_validator(mode="after")
    def validate_reject(self):
        if self.decision == "Rejected" and not (self.rejection_reason or "").strip():
            raise ValueError("rejection_reason is required when rejecting a change request.")
        return self


# =============================================================================
# PHASE 5 — PROJECT EXPENSES
# =============================================================================


class ProjectExpenseCreate(BaseModel):
    category: Literal["Third-Party API", "Cloud Hosting", "Software License", "Domain", "External Vendor", "Other"]
    description: str = Field(min_length=3)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="INR", max_length=10)
    expense_date: date
    vendor_reference: str | None = Field(default=None, max_length=180)
    receipt_url: str | None = None


class ProjectExpenseDecision(BaseModel):
    decision: Literal["Approved", "Rejected"]
    rejection_reason: str | None = None


class ContractAmendmentCreate(BaseModel):
    change_request_id: UUID | None = None
    amendment_reason: str = Field(min_length=3)
    additional_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    additional_days: int = Field(default=0, ge=0)
    document_url: str | None = None
    warranty_terms: str | None = None
    ip_ownership_terms: str | None = None
    confidentiality_terms: str | None = None
    support_maintenance_terms: str | None = None


class ContractSignEvidence(BaseModel):
    signer_name: str = Field(min_length=2, max_length=180)
    signer_reference: str | None = Field(default=None, max_length=255)
    document_url: str | None = None
    consent_accepted: bool
    consent_text: str = Field(default="I accept the terms, scope, and deliverables of this software contract.")

    @model_validator(mode="after")
    def validate_consent(self):
        if not self.consent_accepted:
            raise ValueError("Explicit consent_accepted=true is required to record contract acceptance.")
        return self


class ContractRenewalCreate(BaseModel):
    new_start_date: date
    new_end_date: date
    new_contract_value: Decimal = Field(gt=0)
    warranty_terms: str | None = None
    support_maintenance_terms: str | None = None
    notes: str | None = None


class ContractTerminationRequest(BaseModel):
    termination_date: date
    termination_reason: str = Field(min_length=5)


# =============================================================================
# PHASE 8 — WARRANTY, AMC, SLA POLICIES & TICKET EXTENSIONS
# =============================================================================


class WarrantyCreate(BaseModel):
    project_id: UUID
    contract_id: UUID | None = None
    start_date: date
    end_date: date
    covered_services: str | None = None
    excluded_services: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Warranty end_date cannot be before start_date.")
        return self


class AMCCreate(BaseModel):
    project_id: UUID
    contract_id: UUID | None = None
    start_date: date
    end_date: date
    covered_services: str | None = None
    maintenance_frequency: Literal["Monthly", "Quarterly", "Half-Yearly", "Yearly"] = "Quarterly"
    contract_amount: Decimal = Field(ge=0)
    currency: str = Field(default="INR", max_length=10)
    send_to_customer: bool = True

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("AMC end_date cannot be before start_date.")
        return self


class AMCRenewRequest(BaseModel):
    new_start_date: date
    new_end_date: date
    contract_amount: Decimal = Field(ge=0)
    covered_services: str | None = None


class SLAPolicyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    priority: Literal["Low", "Medium", "High", "Urgent"]
    severity: Literal["S1", "S2", "S3", "S4"] = "S3"
    first_response_minutes: int = Field(gt=0)
    resolution_minutes: int = Field(gt=0)
    business_hours_start: int = Field(default=9, ge=0, le=23)
    business_hours_end: int = Field(default=18, ge=1, le=24)
    business_days: list[int] = Field(default=[0, 1, 2, 3, 4])
    escalation_user_id: UUID | None = None


class SoftwareSupportTicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    ticket_type: Literal["Bug", "Technical Issue", "Feature Request", "Configuration Request", "General Query", "Maintenance Request"] = "Technical Issue"
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    severity: Literal["S1", "S2", "S3", "S4"] = "S3"
    software_project_id: UUID | None = None
    software_contract_id: UUID | None = None
    warranty_id: UUID | None = None
    amc_id: UUID | None = None
    account_id: UUID | None = None
    contact_id: UUID | None = None

class PortalSoftwareRequirementCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=10000)
    software_type: str = Field(default="Web App", min_length=2, max_length=50)
    platforms: str | None = Field(default=None, max_length=1000)
    integrations: str | None = Field(default=None, max_length=1000)
    min_budget: Decimal | None = Field(default=None, ge=0)
    max_budget: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    target_date: date | None = None
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    customer_visible_notes: str | None = Field(default=None, max_length=4000)
