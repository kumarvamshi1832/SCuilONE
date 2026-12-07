/** Mirrors backend/app/routes/software_meetings.py (`/api/v1/software-meetings`). */

export const MEETING_TYPES = ["Call", "Meeting", "Demo", "Workshop"] as const;
export type MeetingType = (typeof MEETING_TYPES)[number];

/** "No Show" exists in the data model, but no route sets it. */
export const MEETING_STATUSES = ["Scheduled", "Completed", "Cancelled", "No Show"] as const;
export type MeetingStatus = (typeof MEETING_STATUSES)[number];

export type AttendeeType = "internal_user" | "external_contact";

export interface MeetingAttendeeInput {
  attendee_type: AttendeeType;
  user_id?: string | null;
  contact_id?: string | null;
}

export interface MeetingAttendee extends MeetingAttendeeInput {
  id: string;
}

/** Optional records a meeting can be linked to. Only the create routes accept them. */
export interface MeetingLinks {
  lead_id?: string | null;
  contact_id?: string | null;
  account_id?: string | null;
  deal_id?: string | null;
  software_requirement_id?: string | null;
  project_id?: string | null;
  contract_id?: string | null;
}

export type MeetingLinkKey = keyof MeetingLinks;

export interface SoftwareMeeting extends MeetingLinks {
  id: string;
  tenant_id: string;
  meeting_type: MeetingType | string;
  subject: string;
  /** Naive UTC timestamps: read them with `parseServerDate`. */
  scheduled_start: string;
  scheduled_end: string | null;
  actual_duration_minutes: number | null;
  location_or_link: string | null;
  status: MeetingStatus | string;
  outcome: string | null;
  notes: string | null;
  next_step: string | null;
  visible_to_customer: boolean;
  owner_id: string | null;
  created_by: string | null;
  attendees: MeetingAttendee[];
  created_at: string | null;
  /** Present on quick-call and complete responses when a follow-up task was created. */
  follow_up_task_id?: string;
}

/** `MeetingCreateIn`. */
export interface MeetingCreateInput extends MeetingLinks {
  meeting_type: MeetingType;
  subject: string;
  scheduled_start: string;
  scheduled_end?: string | null;
  location_or_link?: string | null;
  notes?: string | null;
  next_step?: string | null;
  visible_to_customer: boolean;
  owner_id?: string | null;
  attendees?: MeetingAttendeeInput[];
}

/** `MeetingUpdateIn`: only the fields sent are changed. */
export interface MeetingUpdateInput {
  meeting_type?: MeetingType;
  subject?: string;
  scheduled_start?: string;
  scheduled_end?: string | null;
  location_or_link?: string | null;
  notes?: string | null;
  next_step?: string | null;
  visible_to_customer?: boolean;
  owner_id?: string;
}

/** `MeetingCompleteIn`. */
export interface MeetingCompleteInput {
  outcome: string;
  actual_duration_minutes?: number | null;
  notes?: string | null;
  next_step?: string | null;
  create_follow_up_task: boolean;
  follow_up_due_date?: string | null;
}

/** `QuickCallLogIn`: a call that has already happened. */
export interface QuickCallInput {
  subject: string;
  outcome: string;
  actual_duration_minutes: number;
  notes?: string | null;
  next_step?: string | null;
  create_follow_up_task: boolean;
  lead_id?: string | null;
  contact_id?: string | null;
  account_id?: string | null;
  deal_id?: string | null;
  project_id?: string | null;
}

export interface MeetingListFilters {
  from_date?: string;
  to_date?: string;
  status?: MeetingStatus;
  meeting_type?: MeetingType;
  owner_id?: string;
  project_id?: string;
  lead_id?: string;
}

export interface WeeklyMeetingRow {
  user_id: string;
  user_name: string;
  /** ISO week, for example 2026-W49. */
  week: string;
  calls: number;
  meetings: number;
  total: number;
}

export interface WeeklyMeetingReport {
  weeks: number;
  items: WeeklyMeetingRow[];
}

export interface MeetingOutcomeReport {
  by_status: Record<string, number>;
  by_outcome: Record<string, number>;
}

export interface InactiveLead {
  id: string;
  full_name: string;
  email: string | null;
  status: string;
}

export interface InactiveLeadReport {
  days: number;
  count: number;
  items: InactiveLead[];
}
