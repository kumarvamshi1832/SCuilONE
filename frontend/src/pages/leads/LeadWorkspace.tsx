import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import CrmFormModal from "../../components/common/CrmFormModal";
import CustomFieldsPanel from "../../components/custom-fields/CustomFieldsPanel";
import EmailTimeline from "../../components/emails/EmailTimeline";
import ManualMatchPropertiesModal from "../../components/buyer-requirements/ManualMatchPropertiesModal";
import UpdateSiteVisitModal from "../../components/site-visits/UpdateSiteVisitModal";
import LeadConvertModal from "../../components/leads/LeadConvertModal";
import LeadFormModal from "../../components/leads/LeadFormModal";
import {
  CallLogModal,
  CompleteMeetingModal,
  FollowUpModal,
  MeetingModal,
  NoteModal,
} from "../../components/leads/workspace/LeadActionModals";
import ScheduleVisitModal from "../../components/leads/workspace/ScheduleVisitModal";
import { deleteActivity, getActivities, updateActivity } from "../../services/activityService";
import { getAccountById } from "../../services/accountService";
import { getBuyerRequirements } from "../../services/buyerRequirementService";
import { getLead, getLeadConversionHistory } from "../../services/leadService";
import { getLeadScoreDetail } from "../../services/leadScoringService";
import { getMatchesForRequirement } from "../../services/propertyMatchService";
import { getProperty } from "../../services/propertyService";
import { getSiteVisits } from "../../services/siteVisitService";
import { cancelMeeting, listMeetings } from "../../services/softwareMeetingService";
import { getSoftwareRequirements } from "../../services/softwareRequirementService";
import { getUsers } from "../../services/userService";
import type { Activity } from "../../types/activity";
import type { BuyerRequirement } from "../../types/buyerRequirement";
import type { Lead, LeadConversionAuditItem } from "../../types/lead";
import type { LeadScoreDetail } from "../../types/leadScoring";
import type { Property } from "../../types/property";
import type { PropertyMatch } from "../../types/propertyMatch";
import type { SiteVisit } from "../../types/siteVisit";
import type { SoftwareMeeting } from "../../types/softwareMeeting";
import type { SoftwareRequirement } from "../../types/softwareRequirement";
import type { User } from "../../types/user";
import { getActivityUserContext, isActivityVisibleToUser } from "../../utils/activityPermissions";
import { getApiErrorMessage } from "../../utils/apiError";
import { normalizeIndustrySlug } from "../../config/industryConfig";
import { canonicalLeadStatus, getLeadStatusLabel } from "../../utils/leadStatus";
import {
  buildStages,
  buildTimeline,
  decodeDetails,
  followUpBucket,
  formatElapsed,
  isUpcomingMeeting,
  meetingStatusLabel,
  parseNotes,
  type FollowUpBucket,
  type TimelineKind,
} from "../../utils/leadWorkspace";
import { hasFeaturePermission, resolveModulePermissions } from "../../utils/modulePermissions";
import { formatMoney, formatServerDate, formatServerDateTime, formatServerTime, parseServerDate } from "../../utils/serverDate";
import "../users/Users.css";
import "./Leads.css";
import "./LeadWorkspace.css";

type Tab = "all" | "calls" | "meetings" | "visits" | "notes" | "followups";
type ModalName = "call" | "meeting" | "visit" | "note" | "followup" | "edit" | "convert" | "requirement";

const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "All activity" },
  { id: "calls", label: "Calls" },
  { id: "meetings", label: "Meetings" },
  { id: "visits", label: "Site visits" },
  { id: "notes", label: "Notes" },
  { id: "followups", label: "Follow-ups" },
];

const ICONS: Record<TimelineKind, ReactNode> = {
  lead: <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" />,
  call: <path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.8 2z" />,
  meeting: <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" />,
  followup: <path d="M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2" />,
  visit: <path d="M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z" />,
  note: <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M16 13H8M16 17H8" />,
  requirement: <path d="M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />,
};

function Icon({ kind }: { kind: TimelineKind }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[kind]}
    </svg>
  );
}

function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: string }) {
  return <span className={`lw-badge lw-badge-${tone}`}>{children}</span>;
}

const TONES: Record<string, string> = {
  new: "info",
  contacted: "warning",
  qualified: "primary",
  converted: "success",
  lost: "danger",
  hot: "danger",
  warm: "warning",
  cold: "info",
  completed: "success",
  connected: "success",
  scheduled: "info",
  rescheduled: "warning",
  requested: "warning",
  cancelled: "neutral",
  "no-show": "danger",
  high: "danger",
  medium: "warning",
};
const toneOf = (value?: string | null) => TONES[(value || "").toLowerCase()] || "neutral";

function Info({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="lw-info">
      <dt>{label}</dt>
      <dd>{children || "—"}</dd>
    </div>
  );
}

function Card({ title, meta, children }: { title: string; meta?: ReactNode; children: ReactNode }) {
  return (
    <section className="ui-card">
      <div className="ui-card-head">
        <h2 className="ui-card-title">{title}</h2>
        {meta && <span className="ui-card-meta">{meta}</span>}
      </div>
      <div className="lw-card-body">{children}</div>
    </section>
  );
}

/** Short, readable form of a record id; the full id is in the tooltip. */
const RecordId = ({ id }: { id: string }) => (
  <code className="lw-id" title={id}>
    #{id.slice(0, 8).toUpperCase()}
  </code>
);

const Empty = ({ children }: { children: ReactNode }) => <p className="lw-empty">{children}</p>;

const budgetText = (r: BuyerRequirement) => {
  const min = r.min_budget ?? null;
  const max = r.max_budget ?? null;
  const money = (value: number | string) => `₹${formatMoney(value)}`;
  if (min !== null && max !== null) return `${money(min)} – ${money(max)}`;
  if (max !== null) return `Up to ${money(max)}`;
  if (min !== null) return `From ${money(min)}`;
  return "";
};

interface WorkspaceData {
  lead: Lead & { first_contacted_at?: string | null };
  activities: Activity[];
  softwareMeetings: SoftwareMeeting[];
  requirements: BuyerRequirement[];
  softwareRequirements: SoftwareRequirement[];
  matches: PropertyMatch[];
  properties: Record<string, Property>;
  visits: SiteVisit[];
  users: User[];
  audit: LeadConversionAuditItem[];
  score: LeadScoreDetail | null;
  accountName: string;
  /** Sections that failed to load, so an empty list is never mistaken for "nothing there". */
  failures: string[];
}

export default function LeadWorkspace() {
  const { industry = "real-estate", leadId = "" } = useParams();
  // Keyed so that moving to another lead never shows the previous lead's records.
  return <Workspace key={`${industry}-${leadId}`} industry={industry} leadId={leadId} />;
}

function Workspace({ industry, leadId }: { industry: string; leadId: string }) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const createdRequirementId = searchParams.get("requirement");
  const industrySlug = normalizeIndustrySlug(industry);
  const isRealEstate = industrySlug === "real-estate";
  const isSoftware = industrySlug === "software-company";

  const activityUser = useMemo(() => getActivityUserContext(), []);
  const me = useMemo(() => ({ userId: activityUser.userId, fullName: activityUser.fullName }), [activityUser]);
  const can = useMemo(() => {
    const visit = resolveModulePermissions("site_visit");
    return {
      editLead: hasFeaturePermission("lead.update"),
      addActivity: activityUser.create,
      updateActivity: activityUser.update,
      deleteActivity: activityUser.delete,
      viewRequirements: isRealEstate && hasFeaturePermission("buyer_requirement.view"),
      createRequirement: isRealEstate && hasFeaturePermission("buyer_requirement.create"),
      viewSoftwareRequirements: isSoftware && hasFeaturePermission("software_requirement.view"),
      match: isRealEstate && hasFeaturePermission("property_match.create"),
      viewVisits: isRealEstate && visit.view,
      createVisit: isRealEstate && visit.create,
      updateVisit: isRealEstate && visit.update,
      viewAudit: hasFeaturePermission("audit.view"),
    };
  }, [activityUser, isRealEstate, isSoftware]);

  const [data, setData] = useState<WorkspaceData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("all");
  const [modal, setModal] = useState<ModalName | null>(null);
  const [matching, setMatching] = useState<BuyerRequirement | null>(null);
  const [editingVisit, setEditingVisit] = useState<SiteVisit | null>(null);
  const [completingMeeting, setCompletingMeeting] = useState<SoftwareMeeting | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [toast, setToast] = useState<{ text: string; type: "success" | "error" } | null>(null);
  const sequence = useRef(0);

  const load = useCallback(async () => {
    const mine = ++sequence.current;
    try {
      const lead = await getLead(leadId);
      const failures: string[] = [];
      const attempt = async <T,>(allowed: boolean, label: string, request: () => Promise<T>, fallback: T) => {
        if (!allowed) return fallback;
        try {
          return await request();
        } catch (err) {
          failures.push(`${label}: ${getApiErrorMessage(err)}`);
          return fallback;
        }
      };

      const [activities, softwareMeetings, requirements, softwareRequirements, users, audit, score, account] = await Promise.all([
        attempt(activityUser.view, "Calls, meetings and follow-ups", getActivities, [] as Activity[]),
        attempt(activityUser.view, "Quick call logs and meetings", () => listMeetings({ lead_id: leadId }), [] as SoftwareMeeting[]),
        attempt(can.viewRequirements, "Buyer requirements", getBuyerRequirements, [] as BuyerRequirement[]),
        attempt(can.viewSoftwareRequirements, "Software requirements", () => getSoftwareRequirements({ lead_id: leadId }), [] as SoftwareRequirement[]),
        attempt(true, "Employee names", getUsers, [] as User[]),
        attempt(can.viewAudit, "Status history", () => getLeadConversionHistory(leadId), [] as LeadConversionAuditItem[]),
        attempt(true, "Lead score", () => getLeadScoreDetail(leadId), null as LeadScoreDetail | null),
        attempt(Boolean(lead.account_id), "Linked account", () => getAccountById(lead.account_id as string), null),
      ]);

      const mineRequirements = requirements.filter((r) => r.lead_id === lead.id);
      const matches = (
        await attempt(
          can.viewVisits && mineRequirements.length > 0,
          "Property matches",
          () => Promise.all(mineRequirements.map((r) => getMatchesForRequirement(r.id))),
          [] as PropertyMatch[][]
        )
      ).flat();
      const visits = (
        await attempt(
          can.viewVisits && matches.length > 0,
          "Site visits",
          () => Promise.all(matches.map((m) => getSiteVisits({ property_match_id: m.id, limit: 500 }))),
          [] as SiteVisit[][]
        )
      ).flat();
      const found = await attempt(
        matches.length > 0,
        "Property names",
        () => Promise.all([...new Set(matches.map((m) => m.property_id))].map((id) => getProperty(id))),
        [] as Property[]
      );

      if (mine !== sequence.current) return;
      setData({
        lead,
        activities: activities.filter((a) => a.lead_id === lead.id && isActivityVisibleToUser(a, activityUser)),
        softwareMeetings,
        requirements: mineRequirements,
        softwareRequirements,
        matches,
        properties: Object.fromEntries(found.map((p) => [p.id, p])),
        visits,
        users,
        audit,
        score,
        accountName: account?.name || "",
        failures,
      });
      setLoadError(null);
    } catch (err: any) {
      if (mine !== sequence.current) return;
      const status = err?.response?.status;
      setLoadError(
        status === 404 || status === 422 ? "This lead was not found. It may have been deleted." : getApiErrorMessage(err, "Unable to load this lead.")
      );
    } finally {
      if (mine === sequence.current) setLoading(false);
    }
  }, [leadId, activityUser, can]);

  useEffect(() => {
    void load();
  }, [load]);

  const toastTimer = useRef<number | undefined>(undefined);
  const notify = (text: string, type: "success" | "error" = "success") => {
    window.clearTimeout(toastTimer.current);
    setToast({ text, type });
    toastTimer.current = window.setTimeout(() => setToast(null), type === "error" ? 8000 : 3500);
  };

  const saved = (message: string, warning?: string) => {
    setModal(null);
    notify(warning || message, warning ? "error" : "success");
    void load();
  };

  const changeFollowUp = async (activity: Activity, next: "Completed" | "Cancelled") => {
    if (busyId) return;
    setBusyId(activity.id);
    try {
      // The API only allows Pending -> In Progress -> Completed.
      if (next === "Completed" && activity.status === "Pending") await updateActivity(activity.id, { status: "In Progress" });
      await updateActivity(activity.id, { status: next });
      notify(next === "Completed" ? "Follow-up completed" : "Follow-up cancelled");
    } catch (err) {
      notify(getApiErrorMessage(err, "The follow-up could not be updated."), "error");
    } finally {
      await load();
      setBusyId(null);
    }
  };

  const removeActivity = async (activity: Activity) => {
    if (busyId) return;
    setBusyId(activity.id);
    try {
      await deleteActivity(activity.id);
      notify(`${activity.activity_type === "Task" ? "Follow-up" : activity.activity_type} deleted`);
    } catch (err) {
      notify(getApiErrorMessage(err, "The record could not be deleted."), "error");
    } finally {
      await load();
      setBusyId(null);
      setDeletingId(null);
    }
  };

  const handleCancelSoftwareMeeting = async (meeting: SoftwareMeeting) => {
    if (busyId) return;
    setBusyId(meeting.id);
    try {
      await cancelMeeting(meeting.id);
      notify("Meeting cancelled");
    } catch (err) {
      notify(getApiErrorMessage(err, "Could not cancel meeting."), "error");
    } finally {
      await load();
      setBusyId(null);
    }
  };

  const backLink = (
    <Link to={`/${industry}/leads`} className="ui-link lw-back">
      ← Back to Leads
    </Link>
  );

  if (!data) {
    return (
      <div className="lw-page">
        {backLink}
        <div className="ui-card lw-state" role={loadError ? "alert" : "status"}>
          {loading ? (
            "Loading lead…"
          ) : (
            <>
              <p>{loadError}</p>
              <button
                type="button"
                className="ui-btn"
                onClick={() => {
                  setLoading(true);
                  void load();
                }}
              >
                Retry
              </button>
            </>
          )}
        </div>
      </div>
    );
  }

  const { lead, activities, softwareMeetings, requirements, softwareRequirements, matches, properties, visits, users, audit, score, failures } = data;
  const status = canonicalLeadStatus(lead.status);
  const converted = status === "Converted";
  const userName = (id?: string | null) => {
    if (!id) return "";
    return users.find((u) => u.id === id)?.full_name || (id === me.userId ? me.fullName : "");
  };
  const owner = userName(lead.assigned_to);
  const propertyName = (visit: SiteVisit) => {
    const match = matches.find((m) => m.id === visit.property_match_id);
    const property = match ? properties[match.property_id] : undefined;
    return property?.name || "Matched property";
  };

  const stages = buildStages(lead, isRealEstate ? requirements : softwareRequirements, audit);
  const timeline = buildTimeline({
    lead,
    activities,
    meetings: softwareMeetings,
    visits,
    requirements,
    softwareRequirements,
    audit,
    visitLabel: propertyName,
  });
  const { original: leadNotes, notes } = parseNotes(lead.notes);
  const activityCalls = activities.filter((a) => a.activity_type === "Call");
  const quickCalls = softwareMeetings.filter((m) => m.meeting_type === "Call");
  const sortMillis = (iso?: string | null) => parseServerDate(iso)?.getTime() ?? 0;
  const combinedCalls = [
    ...quickCalls.map((m) => ({ kind: "quick" as const, sortAt: sortMillis(m.scheduled_start || m.created_at), item: m })),
    ...activityCalls.map((a) => ({ kind: "activity" as const, sortAt: sortMillis(a.due_date || a.created_at), item: a })),
  ].sort((a, b) => b.sortAt - a.sortAt);

  const activityMeetings = activities.filter((a) => a.activity_type === "Meeting");
  const swMeetings = softwareMeetings.filter((m) => m.meeting_type !== "Call");
  const upcomingCombinedMeetings = [
    ...swMeetings
      .filter((m) => m.status === "Scheduled")
      .map((m) => ({ kind: "sw" as const, sortAt: sortMillis(m.scheduled_start), item: m })),
    ...activityMeetings
      .filter((m) => isUpcomingMeeting(m))
      .map((a) => ({ kind: "activity" as const, sortAt: sortMillis(a.due_date || a.created_at), item: a })),
  ].sort((a, b) => a.sortAt - b.sortAt);
  const pastCombinedMeetings = [
    ...swMeetings
      .filter((m) => m.status !== "Scheduled")
      .map((m) => ({ kind: "sw" as const, sortAt: sortMillis(m.scheduled_start || m.created_at), item: m })),
    ...activityMeetings
      .filter((m) => !isUpcomingMeeting(m))
      .map((a) => ({ kind: "activity" as const, sortAt: sortMillis(a.due_date || a.created_at), item: a })),
  ].sort((a, b) => b.sortAt - a.sortAt);

  const followUps = activities.filter((a) => a.activity_type === "Task").sort((a, b) => (a.due_date || "").localeCompare(b.due_date || ""));
  const requirement = requirements[0];
  const createdRequirement = requirements.find((r) => r.id === createdRequirementId);
  const visibleTabs = isRealEstate ? TABS : TABS.filter((t) => t.id !== "visits");
  const counts: Record<Tab, number> = {
    all: timeline.length,
    calls: combinedCalls.length,
    meetings: swMeetings.length + activityMeetings.length,
    visits: visits.length,
    notes: notes.length + (leadNotes ? 1 : 0),
    followups: followUps.length,
  };
  const ownActivitiesOnly = !activityUser.canViewAllActivities;

  const goCreateRequirement = () => navigate(`/${industry}/buyer-requirements?createForLead=${lead.id}`);

  const deleteControl = (activity: Activity) =>
    can.deleteActivity &&
    (deletingId === activity.id ? (
      <span className="lw-confirm">
        Delete this record?
        <button type="button" className="lw-link-btn lw-danger" disabled={busyId === activity.id} onClick={() => void removeActivity(activity)}>
          Yes, delete
        </button>
        <button type="button" className="lw-link-btn" onClick={() => setDeletingId(null)}>
          Keep
        </button>
      </span>
    ) : (
      <button type="button" className="lw-link-btn" onClick={() => setDeletingId(activity.id)}>
        Delete
      </button>
    ));

  const quickCallRow = (m: SoftwareMeeting) => (
    <li key={`sw-call-${m.id}`} className="lw-record">
      <div className="lw-record-top">
        <strong>{m.subject || "Call"}</strong>
        <Badge tone={toneOf(m.outcome || m.status)}>{m.outcome || m.status}</Badge>
      </div>
      <p className="lw-meta">
        {[
          formatServerDateTime(m.scheduled_start || m.created_at),
          m.actual_duration_minutes ? `${m.actual_duration_minutes} min` : "",
          userName(m.owner_id ?? m.created_by),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {m.notes && <p className="lw-text">{m.notes}</p>}
      {m.next_step && (
        <p className="lw-text">
          <span>Next step: </span>
          {m.next_step}
        </p>
      )}
    </li>
  );

  const callRow = (activity: Activity) => {
    const { fields, sections } = decodeDetails(activity.description);
    const when = activity.due_date || activity.created_at;
    return (
      <li key={activity.id} className="lw-record">
        <div className="lw-record-top">
          <strong>{fields.Direction ? `${fields.Direction} call` : activity.title}</strong>
          <Badge tone={toneOf(fields["Call status"] || activity.status)}>{fields["Call status"] || activity.status}</Badge>
        </div>
        <p className="lw-meta">
          {[formatServerDate(when), formatServerTime(when), fields.Duration, fields.Outcome, userName(activity.assigned_to)].filter(Boolean).join(" · ")}
        </p>
        <details>
          <summary>Call details</summary>
          <dl className="lw-detail-list">
            {fields.Phone && <Info label="Phone">{fields.Phone}</Info>}
            {Object.entries(sections).map(([label, text]) => (
              <Info key={label} label={label}>
                {text}
              </Info>
            ))}
            {!fields.Phone && !Object.keys(sections).length && <Info label="Notes">No further details recorded.</Info>}
          </dl>
        </details>
        <div className="lw-row-actions">{deleteControl(activity)}</div>
      </li>
    );
  };

  const softwareMeetingRow = (m: SoftwareMeeting) => (
    <li key={`sw-mtg-${m.id}`} className="lw-record">
      <div className="lw-record-top">
        <strong>
          {m.meeting_type}: {m.subject}
        </strong>
        <Badge tone={toneOf(m.status)}>{m.status}</Badge>
      </div>
      <p className="lw-meta">
        {[
          formatServerDateTime(m.scheduled_start),
          m.scheduled_end ? `ends ${formatServerTime(m.scheduled_end)}` : "",
          m.location_or_link,
          userName(m.owner_id ?? m.created_by),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {m.outcome && (
        <p className="lw-text">
          <span>Outcome: </span>
          {m.outcome}
        </p>
      )}
      {m.notes && <p className="lw-text">{m.notes}</p>}
      {m.next_step && (
        <p className="lw-text">
          <span>Next step: </span>
          {m.next_step}
        </p>
      )}
      {m.status === "Scheduled" && can.updateActivity && (
        <div className="lw-row-actions">
          <button type="button" className="lw-link-btn" disabled={busyId !== null} onClick={() => setCompletingMeeting(m)}>
            Mark complete
          </button>
          <button
            type="button"
            className="lw-link-btn lw-danger"
            disabled={busyId !== null}
            onClick={() => void handleCancelSoftwareMeeting(m)}
          >
            {busyId === m.id ? "Cancelling…" : "Cancel"}
          </button>
        </div>
      )}
    </li>
  );

  const meetingRow = (activity: Activity) => {
    const { fields, sections } = decodeDetails(activity.description);
    const label = meetingStatusLabel(activity);
    return (
      <li key={activity.id} className="lw-record">
        <div className="lw-record-top">
          <strong>{activity.title}</strong>
          <Badge tone={toneOf(label)}>{label}</Badge>
        </div>
        <p className="lw-meta">
          {[
            formatServerDateTime(activity.due_date),
            fields.Ends && `ends ${fields.Ends}`,
            fields["Meeting type"],
            fields.Location,
            userName(activity.assigned_to),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {Object.entries(sections).map(([name, text]) => (
          <p key={name} className="lw-text">
            <span>{name}: </span>
            {text}
          </p>
        ))}
        <div className="lw-row-actions">{deleteControl(activity)}</div>
      </li>
    );
  };

  const followUpRow = (activity: Activity) => {
    const { fields, sections } = decodeDetails(activity.description);
    const open = activity.status === "Pending" || activity.status === "In Progress";
    return (
      <li key={activity.id} className="lw-record">
        <div className="lw-record-top">
          <strong>{activity.title}</strong>
          <Badge tone={toneOf(activity.priority)}>{activity.priority} priority</Badge>
        </div>
        <p className="lw-meta">
          {[
            activity.due_date ? `Due ${formatServerDateTime(activity.due_date)}` : "No due date",
            fields["Follow-up type"],
            userName(activity.assigned_to),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {sections.Description && <p className="lw-text">{sections.Description}</p>}
        <div className="lw-row-actions">
          {open && can.updateActivity && (
            <>
              <button type="button" className="lw-link-btn" disabled={busyId !== null} onClick={() => void changeFollowUp(activity, "Completed")}>
                {busyId === activity.id ? "Saving…" : "Mark complete"}
              </button>
              <button type="button" className="lw-link-btn" disabled={busyId !== null} onClick={() => void changeFollowUp(activity, "Cancelled")}>
                Cancel follow-up
              </button>
            </>
          )}
          {deleteControl(activity)}
        </div>
      </li>
    );
  };

  const followUpGroup = (bucket: FollowUpBucket, label: string) => {
    const rows = followUps.filter((a) => followUpBucket(a) === bucket);
    if (!rows.length && bucket === "cancelled") return null;
    return (
      <div className="lw-group">
        <h3>
          {label} <span>{rows.length}</span>
        </h3>
        {rows.length ? <ul className="lw-records">{rows.map(followUpRow)}</ul> : <Empty>None.</Empty>}
      </div>
    );
  };

  return (
    <div className="lw-page">
      {toast && (
        <div className={`lw-toast ${toast.type}`} role={toast.type === "error" ? "alert" : "status"}>
          {toast.text}
        </div>
      )}
      {backLink}

      <header className="ui-card lw-header">
        <div className="lw-identity">
          <div className="lw-avatar" aria-hidden="true">
            {(lead.full_name || "?").charAt(0).toUpperCase()}
          </div>
          <div className="lw-identity-text">
            <div className="lw-title-row">
              <h1>{lead.full_name}</h1>
              <Badge tone={toneOf(status)}>{getLeadStatusLabel(status)}</Badge>
              {score && <Badge tone={toneOf(score.score_label)}>{score.score_label}</Badge>}
            </div>
            <div className="lw-facts">
              <span>
                Lead ID <RecordId id={lead.id} />
              </span>
              <span>Source: {lead.source || "—"}</span>
              <span>Owner: {owner || "Unassigned"}</span>
              <span>Score: {score ? `${score.score}/100` : "—"}</span>
            </div>
          </div>
          {can.editLead && (
            <div className="lw-header-secondary">
              <button type="button" className="ui-btn" onClick={() => setModal("edit")}>
                Edit lead
              </button>
              {!converted && (
                <button type="button" className="ui-btn" onClick={() => setModal("convert")} title="Create the contact, account and deal, and mark the lead Won">
                  Convert Lead
                </button>
              )}
            </div>
          )}
        </div>

        <div className="lw-actions" role="group" aria-label="Lead actions">
          {can.addActivity && (
            <>
              <button type="button" className="ui-btn ui-btn--primary" onClick={() => setModal("call")}>
                Log Call
              </button>
              <button type="button" className="ui-btn" onClick={() => setModal("meeting")}>
                Schedule Meeting
              </button>
            </>
          )}
          {can.createVisit && (
            <button type="button" className="ui-btn" onClick={() => setModal("visit")}>
              Schedule Site Visit
            </button>
          )}
          {can.editLead && (
            <button type="button" className="ui-btn" onClick={() => setModal("note")}>
              Add Note
            </button>
          )}
          {can.addActivity && (
            <button type="button" className="ui-btn" onClick={() => setModal("followup")}>
              Create Follow-up
            </button>
          )}
          {can.createRequirement && (
            <button type="button" className="ui-btn" onClick={() => (requirement ? setModal("requirement") : goCreateRequirement())}>
              Convert to Buyer Requirement
            </button>
          )}
          {!can.addActivity && !can.editLead && !can.createVisit && !can.createRequirement && (
            <span className="lw-readonly">Your role has read-only access to this lead.</span>
          )}
        </div>
      </header>

      {createdRequirement && (
        <div className="lw-banner success" role="status">
          <span>
            Buyer requirement <RecordId id={createdRequirement.id} /> created for this lead.
          </span>
          <Link className="ui-link" to={`/${industry}/buyer-requirements?view=${createdRequirement.id}`}>
            Open requirement
          </Link>
          <button type="button" className="lw-link-btn" onClick={() => setSearchParams({}, { replace: true })}>
            Dismiss
          </button>
        </div>
      )}
      {(failures.length > 0 || loadError) && (
        <div className="lw-banner error" role="alert">
          <span>Some information could not be loaded. {[loadError, ...failures].filter(Boolean).join(" · ")}</span>
          <button type="button" className="lw-link-btn" onClick={() => void load()}>
            Retry
          </button>
        </div>
      )}

      <section className="ui-card lw-progress" aria-label="Lead progress">
        {status === "Lost" && <p className="lw-lost">This lead is marked Lost.</p>}
        <ol>
          {stages.map((stage) => (
            <li key={stage.key} className={`${stage.done ? "done" : "pending"}${stage.current ? " current" : ""}`} aria-current={stage.current ? "step" : undefined}>
              <span className="lw-dot" aria-hidden="true">
                {stage.done ? "✓" : ""}
              </span>
              <strong>{stage.label}</strong>
              <small>
                {stage.done ? (stage.completedAt ? formatServerDate(stage.completedAt.toISOString()) : "Date not recorded") : "Pending"}
              </small>
              {stage.elapsedMs !== null && <small>after {formatElapsed(stage.elapsedMs)}</small>}
            </li>
          ))}
        </ol>
      </section>

      <div className="lw-columns">
        <div className="lw-column">
          <Card title="Lead information">
            <dl className="lw-info-grid">
              <Info label="Phone">{lead.phone}</Info>
              <Info label="Email">{lead.email}</Info>
              <Info label="Assigned owner">{owner || "Unassigned"}</Info>
              <Info label="Lead source">{lead.source}</Info>
              <Info label="First contacted">{lead.first_contacted_at ? formatServerDateTime(lead.first_contacted_at) : "Not yet"}</Info>
              <Info label="Created">{formatServerDateTime(lead.created_at)}</Info>
              <Info label="Last updated">{formatServerDateTime(lead.updated_at)}</Info>
            </dl>
          </Card>

          {isRealEstate && (
            <Card title="Property preferences" meta={requirements.length > 1 ? `${requirements.length} requirements` : undefined}>
              {requirements.length === 0 ? (
                <Empty>
                  {can.viewRequirements
                    ? "Budget, property type and location are captured on a buyer requirement. None exists for this lead yet."
                    : "Your role cannot view buyer requirements."}
                </Empty>
              ) : (
                <ul className="lw-records">
                  {requirements.map((r) => (
                    <li key={r.id} className="lw-record">
                      <div className="lw-record-top">
                        <Link className="ui-link" to={`/${industry}/buyer-requirements?view=${r.id}`}>
                          {r.requirement_type} · {r.property_type}
                        </Link>
                        <Badge>{r.status}</Badge>
                      </div>
                      <dl className="lw-info-grid">
                        <Info label="Budget range">{budgetText(r)}</Info>
                        <Info label="Preferred location">{[r.preferred_location, r.preferred_city].filter(Boolean).join(", ")}</Info>
                        <Info label="Bedrooms">{r.bedrooms ?? ""}</Info>
                        <Info label="Matched properties">{can.viewVisits ? matches.filter((m) => m.buyer_requirement_id === r.id).length : ""}</Info>
                      </dl>
                      {can.match && r.status !== "Closed" && (
                        <button type="button" className="lw-link-btn" onClick={() => setMatching(r)}>
                          Match properties
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}

          {isSoftware && (
            <Card title="Software requirements" meta={softwareRequirements.length > 0 ? `${softwareRequirements.length}` : undefined}>
              {softwareRequirements.length === 0 ? (
                <Empty>
                  {can.viewSoftwareRequirements
                    ? "No software requirements linked to this lead yet."
                    : "Your role cannot view software requirements."}
                </Empty>
              ) : (
                <ul className="lw-records">
                  {softwareRequirements.map((sr) => (
                    <li key={sr.id} className="lw-record">
                      <div className="lw-record-top">
                        <Link className="ui-link" to={`/${industry}/software-requirements`}>
                          {sr.title}
                        </Link>
                        <Badge>{sr.status}</Badge>
                      </div>
                      <dl className="lw-info-grid">
                        <Info label="Type">{sr.software_type}</Info>
                        <Info label="Priority">{sr.priority}</Info>
                      </dl>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}

          {isRealEstate && (
            <Card title="Qualification (BANT)" meta="From saved records">
              <ul className="lw-checklist">
                {[
                  { label: "Budget recorded", done: requirements.some((r) => budgetText(r)) },
                  { label: "Property shortlisted", done: matches.length > 0 },
                ].map((item) => (
                  <li key={item.label} className={item.done ? "done" : ""}>
                    <span aria-hidden="true">{item.done ? "✓" : "○"}</span>
                    {item.label}
                    <span className="ui-sr-only">{item.done ? " (yes)" : " (no)"}</span>
                  </li>
                ))}
              </ul>
              <p className="lw-hint">Decision maker and purchase timeline confirmations cannot be saved yet.</p>
            </Card>
          )}

          <Card title="Customer records">
            <dl className="lw-info-grid">
              <Info label="Linked account">
                {lead.account_id ? (
                  <Link className="ui-link" to={`/${industry}/accounts`}>
                    {data.accountName || "Open accounts"}
                  </Link>
                ) : (
                  "None"
                )}
              </Info>
              <Info label="Conversion">{converted ? "Converted (Won)" : "Not converted"}</Info>
            </dl>
            {converted && isRealEstate && (
              <Link
                className="ui-link"
                to={`/${industry}/owner-dashboard`}
                state={{ prefillOwner: { full_name: lead.full_name, email: lead.email || "", phone: lead.phone || "" } }}
              >
                Register as Managed Property Owner →
              </Link>
            )}
            <CustomFieldsPanel entity="lead" recordId={lead.id} canEdit={can.editLead} />
            <EmailTimeline entity="lead" recordId={lead.id} recipient={lead.email} />
          </Card>
        </div>

        <section className="ui-card lw-column lw-feed">
          <div className="lw-tabs" role="tablist" aria-label="Lead records">
            {visibleTabs.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={tab === item.id}
                className={tab === item.id ? "active" : ""}
                onClick={() => setTab(item.id)}
              >
                {item.label} <span>{counts[item.id]}</span>
              </button>
            ))}
          </div>

          <div className="lw-card-body" role="tabpanel">
            {ownActivitiesOnly && tab !== "visits" && tab !== "notes" && (
              <p className="lw-hint">Your role sees only the calls, meetings and follow-ups assigned to you.</p>
            )}

            {tab === "all" && (
              <ol className="lw-timeline">
                {timeline.map((item) => (
                  <li key={item.id}>
                    <span className={`lw-timeline-icon kind-${item.kind}`}>
                      <Icon kind={item.kind} />
                    </span>
                    <div className="lw-timeline-body">
                      <div className="lw-record-top">
                        <strong>{item.title}</strong>
                        {item.status && <Badge tone={toneOf(item.status)}>{item.status}</Badge>}
                      </div>
                      <p className="lw-meta">
                        {[formatServerDateTime(item.at.toISOString()), item.userName || userName(item.userId)].filter(Boolean).join(" · ")}
                      </p>
                      {item.description && <p className="lw-text">{item.description}</p>}
                    </div>
                  </li>
                ))}
              </ol>
            )}

            {tab === "calls" &&
              (combinedCalls.length ? (
                <ul className="lw-records">
                  {combinedCalls.map((entry) => (entry.kind === "quick" ? quickCallRow(entry.item) : callRow(entry.item)))}
                </ul>
              ) : (
                <Empty>No calls logged yet.</Empty>
              ))}

            {tab === "meetings" && (
              <>
                <div className="lw-group">
                  <h3>
                    Upcoming <span>{upcomingCombinedMeetings.length}</span>
                  </h3>
                  {upcomingCombinedMeetings.length ? (
                    <ul className="lw-records">
                      {upcomingCombinedMeetings.map((entry) =>
                        entry.kind === "sw" ? softwareMeetingRow(entry.item) : meetingRow(entry.item)
                      )}
                    </ul>
                  ) : (
                    <Empty>No upcoming meetings.</Empty>
                  )}
                </div>
                <div className="lw-group">
                  <h3>
                    History <span>{pastCombinedMeetings.length}</span>
                  </h3>
                  {pastCombinedMeetings.length ? (
                    <ul className="lw-records">
                      {pastCombinedMeetings.map((entry) =>
                        entry.kind === "sw" ? softwareMeetingRow(entry.item) : meetingRow(entry.item)
                      )}
                    </ul>
                  ) : (
                    <Empty>No past meetings.</Empty>
                  )}
                </div>
              </>
            )}

            {tab === "visits" &&
              (!can.viewVisits ? (
                <Empty>Your role cannot view site visits.</Empty>
              ) : visits.length === 0 ? (
                <Empty>No site visits for this lead yet.</Empty>
              ) : (
                <ul className="lw-records">
                  {[...visits]
                    .sort((a, b) => b.scheduled_start.localeCompare(a.scheduled_start))
                    .map((visit) => (
                      <li key={visit.id} className="lw-record">
                        <div className="lw-record-top">
                          <strong>{propertyName(visit)}</strong>
                          <Badge tone={toneOf(visit.status)}>{visit.status}</Badge>
                        </div>
                        <p className="lw-meta">
                          {[formatServerDate(visit.scheduled_start), `${formatServerTime(visit.scheduled_start)} – ${formatServerTime(visit.scheduled_end)}`, userName(visit.assigned_to)]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                        <dl className="lw-info-grid">
                          <Info label="Customer feedback">{visit.buyer_feedback}</Info>
                          <Info label="Outcome">{visit.outcome}</Info>
                          <Info label="Next action">
                            {visit.follow_up_required
                              ? `Follow up${visit.follow_up_date ? ` by ${formatServerDate(visit.follow_up_date)}` : ""}`
                              : visit.cancellation_reason}
                          </Info>
                        </dl>
                        <div className="lw-row-actions">
                          {can.updateVisit && (
                            <button type="button" className="lw-link-btn" onClick={() => setEditingVisit(visit)}>
                              Update visit
                            </button>
                          )}
                          <Link className="ui-link" to={`/${industry}/site-visits`}>
                            Open Site Visits
                          </Link>
                        </div>
                      </li>
                    ))}
                </ul>
              ))}

            {tab === "notes" && (
              <>
                {notes.length === 0 && !leadNotes && <Empty>No notes yet.</Empty>}
                <ul className="lw-records">
                  {notes.map((note, index) => (
                    <li key={`${note.createdAt}-${index}`} className="lw-record">
                      <div className="lw-record-top">
                        <strong>{note.title}</strong>
                        <Badge>{note.category}</Badge>
                      </div>
                      <p className="lw-meta">
                        {note.author} · {note.createdAt}
                      </p>
                      <p className="lw-text">{note.body}</p>
                    </li>
                  ))}
                  {leadNotes && (
                    <li className="lw-record">
                      <div className="lw-record-top">
                        <strong>Lead notes</strong>
                      </div>
                      <p className="lw-text">{leadNotes}</p>
                    </li>
                  )}
                </ul>
              </>
            )}

            {tab === "followups" && (
              <>
                {followUpGroup("overdue", "Overdue")}
                {followUpGroup("upcoming", "Upcoming")}
                {followUpGroup("completed", "Completed")}
                {followUpGroup("cancelled", "Cancelled")}
              </>
            )}
          </div>
        </section>
      </div>

      {modal === "call" && <CallLogModal lead={lead} users={users} me={me} onClose={() => setModal(null)} onSaved={saved} />}
      {modal === "meeting" && <MeetingModal lead={lead} users={users} me={me} onClose={() => setModal(null)} onSaved={saved} />}
      {modal === "followup" && <FollowUpModal lead={lead} users={users} me={me} onClose={() => setModal(null)} onSaved={saved} />}
      {modal === "note" && <NoteModal lead={lead} me={me} onClose={() => setModal(null)} onSaved={saved} />}
      {modal === "visit" && (
        <ScheduleVisitModal
          leadName={lead.full_name}
          requirements={requirements}
          matches={matches}
          properties={properties}
          users={users}
          me={me}
          canCreateRequirement={can.createRequirement}
          canMatch={can.match}
          onCreateRequirement={goCreateRequirement}
          onMatchProperties={(r) => {
            setModal(null);
            setMatching(r);
          }}
          onClose={() => setModal(null)}
          onSaved={saved}
        />
      )}
      {modal === "requirement" && requirement && (
        <CrmFormModal
          title="This lead already has a buyer requirement"
          onClose={() => setModal(null)}
          footer={
            <>
              <button type="button" className="crm-btn crm-btn-secondary" onClick={() => setModal(null)}>
                Cancel
              </button>
              <button type="button" className="crm-btn crm-btn-secondary" onClick={goCreateRequirement}>
                Create another
              </button>
              <button type="button" className="crm-btn crm-btn-primary" onClick={() => navigate(`/${industry}/buyer-requirements?view=${requirement.id}`)}>
                Open existing
              </button>
            </>
          }
        >
          <p className="crm-muted-text">
            {requirements.length === 1 ? "There is 1 requirement" : `There are ${requirements.length} requirements`} for {lead.full_name}. Create
            another only if the customer is looking for something different.
          </p>
        </CrmFormModal>
      )}
      {modal === "edit" && (
        <LeadFormModal
          lead={lead}
          onClose={() => setModal(null)}
          onSuccess={() => {
            notify("Lead updated successfully");
            void load();
          }}
        />
      )}
      {modal === "convert" && (
        <LeadConvertModal lead={lead} industrySlug={industry} onClose={() => setModal(null)} onConverted={() => void load()} />
      )}
      {matching && (
        <ManualMatchPropertiesModal
          requirement={matching}
          buyerName={lead.full_name}
          onClose={() => setMatching(null)}
          onSaved={async ({ savedCount }) => {
            notify(`${savedCount} ${savedCount === 1 ? "property" : "properties"} matched`);
            await load();
          }}
        />
      )}
      {completingMeeting && (
        <CompleteMeetingModal
          meeting={completingMeeting}
          onClose={() => setCompletingMeeting(null)}
          onSaved={(msg) => {
            setCompletingMeeting(null);
            notify(msg);
            void load();
          }}
        />
      )}
      {editingVisit && (
        <UpdateSiteVisitModal
          visit={editingVisit}
          onClose={() => setEditingVisit(null)}
          onSaved={async () => {
            setEditingVisit(null);
            notify("Site visit updated");
            await load();
          }}
        />
      )}
    </div>
  );
}
