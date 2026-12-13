import type { Activity } from "../types/activity";
import type { BuyerRequirement } from "../types/buyerRequirement";
import type { Lead, LeadConversionAuditItem } from "../types/lead";
import type { SiteVisit } from "../types/siteVisit";
import type { SoftwareMeeting } from "../types/softwareMeeting";
import type { SoftwareRequirement } from "../types/softwareRequirement";
import { getLeadStatusLabel } from "./leadStatus.ts";
import { parseServerDate } from "./serverDate.ts";

/**
 * Pure logic behind the Lead workspace.
 *
 * The activities API stores only a title, description, type, status, priority and one date, and
 * there is no notes API. Call, meeting and follow-up details are therefore written as readable
 * "Label: value" lines in the description, and notes are appended to the lead's own notes field.
 * Both formats stay legible on the Activities page and in the lead edit form.
 */

export const CALL_DIRECTIONS = ["Outgoing", "Incoming"] as const;
export const CALL_STATUSES = ["Connected", "Not Answered", "Busy", "Failed"] as const;
export const CALL_OUTCOMES = [
  "Interested",
  "Not Interested",
  "Call Back Later",
  "Requested Brochure",
  "Requested Site Visit",
  "Budget Discussion",
  "Negotiation",
  "No Response",
] as const;
export const MEETING_TYPES = ["Office Meeting", "Online Meeting", "Client Meeting", "Property Discussion"] as const;
export const FOLLOW_UP_TYPES = ["Call", "Meeting", "WhatsApp", "Email", "Other"] as const;
export const NOTE_CATEGORIES = ["General", "Requirement", "Budget", "Objection", "Negotiation"] as const;

/** The API stores naive UTC and rejects zone-suffixed values on some routes, so send neither "Z" nor an offset. */
export const toNaiveUtc = (value: Date): string => value.toISOString().slice(0, -1);

const pad = (n: number) => String(n).padStart(2, "0");
export const toDateInput = (d: Date): string => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const toTimeInput = (d: Date): string => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

/* ───────────── structured activity descriptions ───────────── */

export interface ActivityDetails {
  fields: Record<string, string>;
  sections: Record<string, string>;
}

const SECTION_LABELS = ["Summary", "Agenda", "Description", "Outcome notes", "Notes"];
const FIELD_LABELS = [
  "Direction",
  "Phone",
  "Call status",
  "Outcome",
  "Duration",
  "Meeting type",
  "Location",
  "Ends",
  "Follow-up type",
];

export function encodeDetails(fields: [string, string][], sections: [string, string][] = []): string {
  const head = fields
    .filter(([, value]) => value.trim())
    .map(([label, value]) => `${label}: ${value.trim().replace(/\s+/g, " ")}`)
    .join("\n");
  const body = sections
    .filter(([, text]) => text.trim())
    .map(([label, text]) => `${label}:\n${text.trim()}`);
  return [head, ...body].filter(Boolean).join("\n\n");
}

/** Reads a description written by encodeDetails. Free text from elsewhere is returned as "Description". */
export function decodeDetails(description?: string | null): ActivityDetails {
  const fields: Record<string, string> = {};
  const sections: Record<string, string> = {};
  const text = (description || "").replace(/\r\n/g, "\n").trim();
  if (!text) return { fields, sections };

  const free: string[] = [];
  let section: string | null = null;
  for (const line of text.split("\n")) {
    const heading = SECTION_LABELS.find((label) => line === `${label}:`);
    if (heading) {
      section = heading;
      sections[heading] = "";
      continue;
    }
    if (section) {
      sections[section] += `${line}\n`;
      continue;
    }
    const label = FIELD_LABELS.find((candidate) => line.startsWith(`${candidate}: `));
    if (label) fields[label] = line.slice(label.length + 2).trim();
    else free.push(line);
  }

  for (const [key, value] of Object.entries(sections)) sections[key] = value.trim();
  const leftover = free.join("\n").trim();
  if (leftover) sections.Description = [leftover, sections.Description].filter(Boolean).join("\n");
  return { fields, sections };
}

/* ───────────── notes kept in lead.notes ───────────── */

export interface LeadNote {
  title: string;
  body: string;
  category: string;
  author: string;
  /** Local "YYYY-MM-DD HH:mm" of whoever wrote it. */
  createdAt: string;
}

const NOTE_HEADER = /^\[Note (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) \| ([^|\]]*) \| ([^|\]]*)\] (.*)$/;

const cleanHeaderPart = (value: string) => value.replace(/[|\]\n\r]/g, " ").replace(/\s+/g, " ").trim();

export function appendNote(
  existing: string | null | undefined,
  note: { title: string; body: string; category: string; author: string },
  now: Date = new Date()
): string {
  const header = `[Note ${toDateInput(now)} ${toTimeInput(now)} | ${cleanHeaderPart(note.category)} | ${cleanHeaderPart(
    note.author
  )}] ${note.title.replace(/[\n\r]+/g, " ").trim()}`;
  return [(existing || "").trim(), `${header}\n${note.body.trim()}`].filter(Boolean).join("\n\n");
}

/** Splits lead.notes into the free text typed on the lead form and the notes added in the workspace (newest first). */
export function parseNotes(text?: string | null): { original: string; notes: LeadNote[] } {
  const original: string[] = [];
  const notes: LeadNote[] = [];
  let current: LeadNote | null = null;

  for (const line of (text || "").replace(/\r\n/g, "\n").split("\n")) {
    const match = NOTE_HEADER.exec(line);
    if (match) {
      const [, createdAt = "", category = "", author = "", title = ""] = match;
      current = { createdAt, category: category.trim(), author: author.trim(), title: title.trim(), body: "" };
      notes.push(current);
    } else if (current) current.body += `${line}\n`;
    else original.push(line);
  }

  notes.forEach((note) => (note.body = note.body.trim()));
  notes.reverse();
  return { original: original.join("\n").trim(), notes };
}

/* ───────────── follow-ups and meetings ───────────── */

export type FollowUpBucket = "upcoming" | "overdue" | "completed" | "cancelled";

export function followUpBucket(activity: Pick<Activity, "status" | "due_date">, now: Date = new Date()): FollowUpBucket {
  if (activity.status === "Completed") return "completed";
  if (activity.status === "Cancelled") return "cancelled";
  const due = parseServerDate(activity.due_date);
  return due && due.getTime() < now.getTime() ? "overdue" : "upcoming";
}

export function isUpcomingMeeting(activity: Pick<Activity, "status" | "due_date">, now: Date = new Date()): boolean {
  if (activity.status === "Completed" || activity.status === "Cancelled") return false;
  const start = parseServerDate(activity.due_date);
  return !start || start.getTime() >= now.getTime();
}

export function meetingStatusLabel(activity: Pick<Activity, "status" | "due_date">, now: Date = new Date()): string {
  if (activity.status === "Pending") return isUpcomingMeeting(activity, now) ? "Scheduled" : "Not marked complete";
  return activity.status;
}

/* ───────────── lifecycle stages ───────────── */

export interface Stage {
  key: "new" | "contacted" | "qualified" | "requirement" | "converted";
  label: string;
  done: boolean;
  current: boolean;
  completedAt: Date | null;
  /** Milliseconds since the previous completed stage that has a date. */
  elapsedMs: number | null;
}

/** Date of the earliest audit entry that moved the lead to this status. */
export function statusReachedAt(audit: LeadConversionAuditItem[], status: string): Date | null {
  const wanted = status.toLowerCase();
  const dates = audit
    .filter((item) => String(item.after_data?.status ?? "").trim().toLowerCase() === wanted)
    .map((item) => parseServerDate(item.created_at))
    .filter((date): date is Date => date !== null);
  return dates.length ? new Date(Math.min(...dates.map((d) => d.getTime()))) : null;
}

export function buildStages(
  lead: Lead & { first_contacted_at?: string | null },
  requirements: Pick<BuyerRequirement, "created_at">[],
  audit: LeadConversionAuditItem[]
): Stage[] {
  const status = (lead.status || "").trim().toLowerCase();
  const rank = status === "converted" ? 3 : status === "qualified" ? 2 : status === "contacted" ? 1 : 0;

  const requirementDates = requirements
    .map((r) => parseServerDate(r.created_at))
    .filter((d): d is Date => d !== null)
    .map((d) => d.getTime());

  const contactedAt = parseServerDate(lead.first_contacted_at) ?? statusReachedAt(audit, "Contacted");
  const qualifiedAt = statusReachedAt(audit, "Qualified");

  const raw: Omit<Stage, "current" | "elapsedMs">[] = [
    { key: "new", label: "New Lead", done: true, completedAt: parseServerDate(lead.created_at) },
    { key: "contacted", label: "Contacted", done: rank >= 1 || Boolean(contactedAt), completedAt: contactedAt },
    { key: "qualified", label: "Qualified", done: rank >= 2 || Boolean(qualifiedAt), completedAt: qualifiedAt },
    {
      key: "requirement",
      label: "Requirement Created",
      done: requirements.length > 0,
      completedAt: requirementDates.length ? new Date(Math.min(...requirementDates)) : null,
    },
    {
      key: "converted",
      label: "Converted",
      done: status === "converted",
      completedAt: status === "converted" ? statusReachedAt(audit, "Converted") : null,
    },
  ];

  const currentIndex = raw.reduce((last, stage, index) => (stage.done ? index : last), 0);
  let previous: Date | null = null;

  return raw.map((stage, index) => {
    const completedAt = stage.done ? stage.completedAt : null;
    const elapsedMs = completedAt && previous ? completedAt.getTime() - previous.getTime() : null;
    if (completedAt) previous = completedAt;
    return {
      ...stage,
      completedAt,
      current: index === currentIndex,
      elapsedMs: elapsedMs !== null && elapsedMs >= 0 ? elapsedMs : null,
    };
  });
}

export function formatElapsed(ms: number): string {
  const minutes = Math.round(ms / 60000);
  if (minutes < 60) return `${Math.max(minutes, 1)} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} h`;
  return `${Math.round(hours / 24)} days`;
}

/* ───────────── activity timeline ───────────── */

export type TimelineKind = "lead" | "call" | "meeting" | "followup" | "visit" | "note" | "requirement";

export interface TimelineItem {
  id: string;
  kind: TimelineKind;
  title: string;
  at: Date;
  userId?: string | null;
  userName?: string;
  status?: string;
  description?: string;
}

const joinText = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(" · ");

export interface TimelineInput {
  lead: Lead;
  activities: Activity[];
  meetings?: SoftwareMeeting[];
  visits: SiteVisit[];
  requirements: BuyerRequirement[];
  softwareRequirements?: SoftwareRequirement[];
  audit: LeadConversionAuditItem[];
  visitLabel?: (visit: SiteVisit) => string;
}

/** Every dated event on the lead, newest first. Only records returned by the API are listed. */
export function buildTimeline({
  lead,
  activities,
  meetings = [],
  visits,
  requirements,
  softwareRequirements = [],
  audit,
  visitLabel,
}: TimelineInput): TimelineItem[] {
  const items: TimelineItem[] = [];
  const push = (item: Omit<TimelineItem, "at"> & { at: Date | null }) => {
    if (item.at) items.push({ ...item, at: item.at });
  };

  const createdEntry = audit.find((a) => a.action.toLowerCase() === "create");
  push({
    id: `lead-${lead.id}`,
    kind: "lead",
    title: "Lead created",
    at: parseServerDate(lead.created_at),
    userId: createdEntry?.user_id,
    description: lead.source ? `Source: ${lead.source}` : "",
  });

  for (const entry of audit) {
    const next = String(entry.after_data?.status ?? "").trim();
    if (!next || entry.action.toLowerCase() === "create") continue;
    const converted = next.toLowerCase() === "converted";
    push({
      id: `audit-${entry.id}`,
      kind: "lead",
      title: converted ? "Lead converted" : `Status changed to ${getLeadStatusLabel(next)}`,
      at: parseServerDate(entry.created_at),
      userId: entry.user_id,
    });
  }

  for (const activity of activities) {
    const { fields, sections } = decodeDetails(activity.description);
    const created = parseServerDate(activity.created_at);
    const when = parseServerDate(activity.due_date);
    const base = { userId: activity.assigned_to };

    if (activity.activity_type === "Call") {
      push({
        ...base,
        id: `call-${activity.id}`,
        kind: "call",
        title: fields.Direction ? `${fields.Direction} call` : activity.title,
        at: when ?? created,
        status: fields["Call status"] || activity.status,
        description: joinText(fields.Outcome, fields.Duration, sections.Summary || sections.Description),
      });
      continue;
    }

    const kind = activity.activity_type === "Meeting" ? "meeting" : "followup";
    const noun = kind === "meeting" ? "Meeting" : "Follow-up";
    push({
      ...base,
      id: `${kind}-${activity.id}`,
      kind,
      title: `${noun} ${kind === "meeting" ? "scheduled" : "created"}: ${activity.title}`,
      at: created,
      status: kind === "meeting" ? meetingStatusLabel(activity) : activity.status,
      description: joinText(
        fields["Meeting type"] || fields["Follow-up type"],
        fields.Location,
        sections.Agenda || sections.Description
      ),
    });

    if (activity.status === "Completed") {
      push({
        ...base,
        id: `${kind}-done-${activity.id}`,
        kind,
        title: `${noun} completed: ${activity.title}`,
        // A meeting recorded after the fact happened at its own date, not when it was typed in.
        at: kind === "meeting" ? when ?? created : parseServerDate(activity.updated_at),
        status: "Completed",
        description: sections["Outcome notes"] || "",
      });
    }
  }

  for (const meeting of meetings) {
    const at = parseServerDate(meeting.scheduled_start) ?? parseServerDate(meeting.created_at);
    const isCall = meeting.meeting_type === "Call";
    const duration = meeting.actual_duration_minutes ? `${meeting.actual_duration_minutes} min` : "";
    const nextStep = meeting.next_step ? `Next: ${meeting.next_step}` : "";
    if (isCall) {
      push({
        id: `sw-call-${meeting.id}`,
        kind: "call",
        title: meeting.subject || "Call",
        at,
        userId: meeting.owner_id ?? meeting.created_by,
        status: meeting.outcome || meeting.status,
        description: joinText(duration, meeting.notes, nextStep),
      });
    } else {
      push({
        id: `sw-mtg-${meeting.id}`,
        kind: "meeting",
        title: `${meeting.meeting_type}: ${meeting.subject}`,
        at,
        userId: meeting.owner_id ?? meeting.created_by,
        status: meeting.status,
        description: joinText(meeting.location_or_link, meeting.outcome, meeting.notes, nextStep),
      });
    }
  }

  for (const visit of visits) {
    const label = visitLabel?.(visit) ?? "Site visit";
    push({
      id: `visit-${visit.id}`,
      kind: "visit",
      title: `Site visit booked: ${label}`,
      at: parseServerDate(visit.created_at),
      userId: visit.assigned_to,
      status: visit.status,
    });
    if (visit.status === "Completed") {
      push({
        id: `visit-done-${visit.id}`,
        kind: "visit",
        title: `Site visit completed: ${label}`,
        at: parseServerDate(visit.updated_at),
        userId: visit.assigned_to,
        status: "Completed",
        description: joinText(visit.outcome, visit.buyer_feedback),
      });
    }
  }

  parseNotes(lead.notes).notes.forEach((note, index) => {
    const at = new Date(note.createdAt.replace(" ", "T"));
    push({
      id: `note-${index}-${note.createdAt}`,
      kind: "note",
      title: `Note added: ${note.title}`,
      at: Number.isNaN(at.getTime()) ? null : at,
      userName: note.author,
      status: note.category,
      description: note.body,
    });
  });

  for (const requirement of requirements) {
    push({
      id: `requirement-${requirement.id}`,
      kind: "requirement",
      title: "Buyer requirement created",
      at: parseServerDate(requirement.created_at),
      userId: requirement.created_by,
      status: requirement.status,
      description: joinText(requirement.requirement_type, requirement.property_type, requirement.preferred_location),
    });
  }

  for (const sr of softwareRequirements) {
    push({
      id: `sw-requirement-${sr.id}`,
      kind: "requirement",
      title: `Software requirement: ${sr.title}`,
      at: parseServerDate(sr.created_at),
      userId: sr.created_by,
      status: sr.status,
      description: joinText(sr.software_type, sr.priority),
    });
  }

  return items.sort((a, b) => b.at.getTime() - a.at.getTime());
}
