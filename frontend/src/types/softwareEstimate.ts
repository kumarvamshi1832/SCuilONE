export type SoftwareBillingType = "Fixed Price" | "Time & Material" | "Monthly Retainer";
export type SoftwareBillingCycle = "Monthly" | "Quarterly" | "Annual";
export type SoftwareUnusedHoursPolicy = "Expire" | "Carry Forward";

/** Only filled when the billing type is "Monthly Retainer". */
export interface SoftwareRetainerTerms {
  retainer_amount: number | null;
  billing_cycle: SoftwareBillingCycle | null;
  included_hours: number | null;
  overage_hourly_rate: number | null;
  unused_hours_policy: SoftwareUnusedHoursPolicy | null;
}

export type SoftwareEstimateStatus =
  | "Draft"
  | "Sent"
  | "Accepted"
  | "Rejected"
  | "Expired"
  | "Withdrawn";

export interface SoftwareEstimateItem {
  id: string;
  tenant_id?: string;
  estimate_id?: string;
  item_name: string;
  description?: string | null;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  tax_percent: number;
  line_subtotal?: number;
  line_discount?: number;
  line_tax?: number;
  line_total?: number;
  sort_order: number;
  created_at?: string;
  updated_at?: string;
}

export interface SoftwareEstimateItemCreate {
  item_name: string;
  description?: string | null;
  quantity: number;
  unit_price: number;
  discount_percent?: number;
  tax_percent?: number;
  sort_order?: number;
}

export interface SoftwareEstimate extends Partial<SoftwareRetainerTerms> {
  id: string;
  tenant_id: string;
  created_by?: string | null;
  software_requirement_id: string;
  parent_estimate_id?: string | null;
  revision_number?: number;
  deal_id?: string | null;
  lead_id?: string | null;
  account_id?: string | null;
  contact_id?: string | null;
  assigned_to?: string | null;

  estimate_number: string;
  title: string;
  description?: string | null;

  currency: string;
  billing_type: SoftwareBillingType;
  hourly_rate: number | null;
  issue_date: string;
  expiry_date?: string | null;

  subtotal: number;
  discount_amount: number;
  tax_amount: number;
  total_amount: number;

  status: SoftwareEstimateStatus | string;
  terms_and_conditions?: string | null;
  notes?: string | null;

  created_at: string;
  updated_at: string;

  items: SoftwareEstimateItem[];
}

export interface SoftwareEstimateCreate extends Partial<SoftwareRetainerTerms> {
  software_requirement_id: string;
  title: string;
  description?: string | null;
  assigned_to?: string | null;
  estimate_number?: string | null;
  deal_id?: string | null;
  account_id?: string | null;
  lead_id?: string | null;
  contact_id?: string | null;

  billing_type?: SoftwareBillingType;
  hourly_rate?: number | null;
  currency?: string;
  issue_date?: string;
  expiry_date?: string | null;

  status?: SoftwareEstimateStatus;
  discount_amount?: number;

  terms_and_conditions?: string | null;
  notes?: string | null;

  items: SoftwareEstimateItemCreate[];
}

export interface SoftwareEstimateUpdate extends Partial<SoftwareRetainerTerms> {
  title?: string;
  description?: string | null;
  assigned_to?: string | null;

  billing_type?: SoftwareBillingType;
  hourly_rate?: number | null;
  currency?: string;
  issue_date?: string | null;
  expiry_date?: string | null;

  status?: SoftwareEstimateStatus;
  discount_amount?: number;

  terms_and_conditions?: string | null;
  notes?: string | null;

  items?: SoftwareEstimateItemCreate[];
}

export type SoftwareDiscountApprovalStatus = "Pending" | "Approved" | "Rejected" | "Invalidated";

/** One discount approval request, as returned by the discount-approvals endpoints (decimals arrive as strings). */
export interface SoftwareEstimateDiscountApproval {
  id: string;
  tenant_id: string;
  estimate_id: string;
  revision_number: number;
  requested_by: string;
  /** Name of the permission an approver must hold; configured per tenant. */
  required_level: string;
  effective_discount_percent: string;
  status: SoftwareDiscountApprovalStatus | string;
  decided_by: string | null;
  decided_at: string | null;
  comment: string | null;
  created_at: string | null;
}

export interface SoftwareDiscountApprovalPendingResponse {
  items: SoftwareEstimateDiscountApproval[];
}

/** Optional body of the request / approve / reject calls. */
export interface SoftwareDiscountApprovalAction {
  comment?: string | null;
}

export const SOFTWARE_ESTIMATE_STATUSES: SoftwareEstimateStatus[] = [
  "Draft",
  "Sent",
  "Accepted",
  "Rejected",
  "Expired",
  "Withdrawn",
];

export const ESTIMATE_STATUS_TRANSITIONS: Record<SoftwareEstimateStatus, SoftwareEstimateStatus[]> = {
  Draft: ["Sent", "Withdrawn"],
  Sent: ["Accepted", "Rejected", "Expired", "Withdrawn"],
  Accepted: [],
  Rejected: [],
  Expired: [],
  Withdrawn: [],
};

/**
 * Returns the list of permitted next statuses based on the current estimate status.
 * - For new estimates: only "Draft" is allowed.
 * - For existing estimates: includes current status (to allow keeping it) plus valid next transitions.
 */
export function getAvailableEstimateStatuses(
  currentStatus?: SoftwareEstimateStatus | string | null
): SoftwareEstimateStatus[] {
  if (!currentStatus) {
    return ["Draft"];
  }
  const status = currentStatus as SoftwareEstimateStatus;
  const transitions = ESTIMATE_STATUS_TRANSITIONS[status] || [];
  return [status, ...transitions];
}

