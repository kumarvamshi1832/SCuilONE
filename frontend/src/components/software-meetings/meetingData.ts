/** Records a meeting can point at, plus date helpers shared by the meeting screens. */
import { getLookupAccounts as getAccounts } from "../../services/softwareLookupCache";
import { getLookupContacts as getContacts } from "../../services/softwareLookupCache";
import { getLookupDeals as getDeals } from "../../services/softwareLookupCache";
import { getLookupLeads as getLeads } from "../../services/softwareLookupCache";
import { getSoftwareContracts } from "../../services/softwareContractService";
import { getSoftwareProjects } from "../../services/softwareProjectService";
import { getSoftwareRequirements } from "../../services/softwareRequirementService";
import { getLookupUsers as getUsers } from "../../services/softwareLookupCache";
import type { MeetingLinkKey, SoftwareMeeting } from "../../types/softwareMeeting";
import { parseServerDate } from "../../utils/serverDate";
import { localDateKey } from "../software-growth/growthShared";

export interface Option {
  id: string;
  label: string;
}

export interface MeetingLookups {
  records: Record<MeetingLinkKey, Option[]>;
  /** Empty when the signed-in user may not list users. */
  users: Option[];
}

export const LINK_LABELS: Record<MeetingLinkKey, string> = {
  lead_id: "Lead",
  contact_id: "Contact",
  account_id: "Account",
  deal_id: "Deal",
  software_requirement_id: "Requirement",
  project_id: "Project",
  contract_id: "Contract",
};

export const LINK_KEYS = Object.keys(LINK_LABELS) as MeetingLinkKey[];

export const EMPTY_LOOKUPS: MeetingLookups = {
  records: {
    lead_id: [],
    contact_id: [],
    account_id: [],
    deal_id: [],
    software_requirement_id: [],
    project_id: [],
    contract_id: [],
  },
  users: [],
};

/** Each list is optional: a role that cannot read one of them simply gets no choices for it. */
export async function loadMeetingLookups(): Promise<MeetingLookups> {
  const options = async <T>(request: Promise<T[]>, map: (item: T) => Option): Promise<Option[]> => {
    try {
      return (await request).map(map);
    } catch {
      return [];
    }
  };
  const [lead_id, contact_id, account_id, deal_id, software_requirement_id, project_id, contract_id, users] = await Promise.all([
    options(getLeads(), (r) => ({ id: r.id, label: r.full_name })),
    options(getContacts(), (r) => ({ id: r.id, label: r.full_name })),
    options(getAccounts(), (r) => ({ id: r.id, label: r.name })),
    options(getDeals(), (r) => ({ id: r.id, label: r.name })),
    options(getSoftwareRequirements({ limit: 100 }), (r) => ({ id: r.id, label: r.title })),
    options(getSoftwareProjects({ limit: 100 }), (r) => ({ id: r.id, label: `${r.project_number} — ${r.name}` })),
    options(getSoftwareContracts({ limit: 100 }), (r) => ({ id: r.id, label: `${r.contract_number} — ${r.title}` })),
    options(getUsers(), (r) => ({ id: r.id, label: r.full_name || r.email })),
  ]);
  return {
    records: { lead_id, contact_id, account_id, deal_id, software_requirement_id, project_id, contract_id },
    users,
  };
}

/** "Lead: Asha Rao" style labels for the records linked to a meeting. */
export function linkedLabels(meeting: SoftwareMeeting, lookups: MeetingLookups): string[] {
  return LINK_KEYS.flatMap((key) => {
    const id = meeting[key];
    if (!id) return [];
    const match = lookups.records[key].find((option) => option.id === id);
    return [`${LINK_LABELS[key]}: ${match ? match.label : "linked record"}`];
  });
}

export function ownerLabel(meeting: SoftwareMeeting, lookups: MeetingLookups, currentUserId: string | null): string {
  if (!meeting.owner_id) return "Unassigned";
  if (meeting.owner_id === currentUserId) return "You";
  return lookups.users.find((user) => user.id === meeting.owner_id)?.label ?? "Another user";
}

/** The viewer's local calendar day of a meeting. */
export function meetingDayKey(meeting: SoftwareMeeting): string {
  const start = parseServerDate(meeting.scheduled_start);
  return start ? localDateKey(start) : "";
}

export function shiftDateKey(key: string, days: number): string {
  const date = new Date(`${key}T00:00:00`);
  date.setDate(date.getDate() + days);
  return localDateKey(date);
}

/** Server timestamp to the local value of `<input type="datetime-local">`. */
export function toLocalInput(value: string | null | undefined): string {
  const date = parseServerDate(value);
  if (!date) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${localDateKey(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Local input value to the UTC timestamp the API stores. */
export const fromLocalInput = (value: string): string => new Date(value).toISOString();
