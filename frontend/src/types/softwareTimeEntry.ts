export type BillingStatus = "Unreviewed" | "Approved" | "Rejected" | "Invoiced";
export type TimeEntrySource = "manual" | "timer";

export interface SoftwareTimeEntry {
  id: string;
  tenant_id: string;
  /** An entry is linked to an Activity task, a Software Project task, or both. */
  activity_id: string | null;
  project_task_id: string | null;
  user_id: string;
  duration_minutes: number | null;
  work_date: string;
  notes: string | null;
  is_billable: boolean;
  billing_status: BillingStatus;
  invoice_id: string | null;
  source: TimeEntrySource;
  started_at: string | null;
  stopped_at: string | null;
  activity_title?: string;
  user_name?: string;
  created_at: string;
  updated_at: string;
}

/** The API needs at least one of the two targets. */
export type TimeEntryTarget =
  | { activity_id: string; project_task_id?: string | null }
  | { activity_id?: string | null; project_task_id: string };

export type ManualTimeEntryCreate = TimeEntryTarget & {
  duration_minutes: number;
  work_date?: string | null;
  notes?: string | null;
  is_billable?: boolean;
};

export type TimerStartRequest = TimeEntryTarget & {
  notes?: string | null;
  is_billable?: boolean;
};

export interface SoftwareTimeEntryFilterParams {
  activity_id?: string;
  project_task_id?: string;
  project_id?: string;
  sprint_id?: string;
  user_id?: string;
  from_date?: string;
  to_date?: string;
}

/** Body of PATCH /software-time-entries/{id}. Only the fields that are sent change; the server cannot clear them to null. */
export interface SoftwareTimeEntryUpdate {
  duration_minutes?: number;
  work_date?: string;
  notes?: string;
  is_billable?: boolean;
}
