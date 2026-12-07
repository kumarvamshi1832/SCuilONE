import type { SoftwareBillingType, SoftwareRetainerTerms } from "./softwareEstimate";

/**
 * Software requirement lifecycle contracts (revisions, compare, approval workflow, attachments, convert-to-estimate).
 * Mirrors backend/app/schemas/software_crm_lifecycle.py and the response dicts in
 * backend/app/routes/software_delivery_lifecycle.py (requirements section).
 */

export interface RequirementDiffEntry {
  old: unknown;
  new: unknown;
}

export type RequirementDiff = Record<string, RequirementDiffEntry>;

export interface RequirementRevision {
  id: string;
  revision_number: number;
  status_at_revision: string | null;
  change_summary: string | null;
  /** null for the baseline revision */
  changes_diff: RequirementDiff | null;
  internal_notes: string | null;
  customer_visible_notes: string | null;
  snapshot: Record<string, unknown>;
  created_by: string | null;
  created_at: string;
}

/**
 * Priorities accepted by the revision endpoint (RequirementRevisionUpdate.priority): Low | Medium | High | Urgent.
 * The standard requirement form uses Low | Medium | High | Critical, so a requirement revised to "Urgent" keeps that value
 * and the standard form leaves it untouched unless the user picks another priority (see SoftwareRequirements.tsx).
 */
export const REVISION_PRIORITIES = ["Low", "Medium", "High", "Urgent"] as const;
export type RevisionPriority = (typeof REVISION_PRIORITIES)[number];

export interface RequirementRevisionUpdate {
  title?: string;
  description?: string;
  software_type?: string;
  platforms?: string[];
  integrations?: string[];
  min_budget?: number | null;
  max_budget?: number | null;
  currency?: string;
  target_date?: string | null;
  priority?: RevisionPriority;
  assigned_to?: string | null;
  internal_notes?: string | null;
  customer_visible_notes?: string | null;
  change_summary?: string | null;
}

export interface RequirementRevisionResult {
  requirement_id: string;
  revision_number: number;
  approval_status: string;
  changes_diff: RequirementDiff | null;
  snapshot: Record<string, unknown>;
  created_at: string;
}

export interface RequirementCompareResult {
  requirement_id: string;
  from_revision: number;
  to_revision: number;
  diff: RequirementDiff;
}

export const REQUIREMENT_WORKFLOW_STATUSES = ["Draft", "Internal Review", "Customer Review", "Approved", "Rejected"] as const;
export type RequirementWorkflowStatus = (typeof REQUIREMENT_WORKFLOW_STATUSES)[number];

/**
 * Allowed transitions, copied from transition_requirement_workflow in the backend. Used only to offer sensible
 * buttons; the server remains the authority and answers 409 for anything else.
 */
export const REQUIREMENT_TRANSITIONS: Record<string, RequirementWorkflowStatus[]> = {
  Draft: ["Internal Review", "Customer Review"],
  "Internal Review": ["Draft", "Customer Review", "Approved", "Rejected"],
  "Customer Review": ["Approved", "Rejected", "Internal Review"],
  Rejected: ["Draft", "Internal Review"],
  Approved: ["Customer Review"],
};

export interface RequirementWorkflowAction {
  target_status: RequirementWorkflowStatus;
  notes?: string | null;
  /** required when target_status is "Rejected" */
  rejection_reason?: string | null;
}

export interface RequirementWorkflowResult {
  id: string;
  approval_status: string;
  current_revision: number;
  approved_at: string | null;
}

export interface RequirementAttachmentCreate {
  file_name: string;
  file_url: string;
  mime_type?: string | null;
  file_size?: number | null;
  is_customer_visible?: boolean;
}

export interface RequirementAttachmentResult {
  id: string;
  requirement_id: string;
  revision_number: number;
  file_name: string;
  file_url: string;
  is_customer_visible: boolean;
  created_at: string;
}

export type EstimateBillingType = SoftwareBillingType;

export interface RequirementConvertToEstimateRequest extends Partial<SoftwareRetainerTerms> {
  title?: string | null;
  billing_type: EstimateBillingType;
  hourly_rate?: number | null;
  currency?: string | null;
  expiry_date?: string | null;
  terms_and_conditions?: string | null;
}

export interface RequirementConvertResult {
  requirement_id: string;
  estimate_id: string;
  estimate_number: string;
  status: string;
  total_amount: number;
}
