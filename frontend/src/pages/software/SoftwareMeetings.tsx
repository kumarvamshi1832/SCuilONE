import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Dialog, EmptyState, LoadingRows, useAction, useLoad } from "../../components/software-delivery/lifecycleShared";
import { Forbidden, LoadError, Toast, useToast } from "../../components/software-growth/growthShared";
import { CompleteMeetingForm, QuickCallForm } from "../../components/software-meetings/CallOutcomeForms";
import MeetingCalendar from "../../components/software-meetings/MeetingCalendar";
import MeetingDetails from "../../components/software-meetings/MeetingDetails";
import MeetingForm from "../../components/software-meetings/MeetingForm";
import MeetingReports from "../../components/software-meetings/MeetingReports";
import MeetingTable from "../../components/software-meetings/MeetingTable";
import { EMPTY_LOOKUPS, loadMeetingLookups, meetingDayKey, shiftDateKey } from "../../components/software-meetings/meetingData";
import { cancelMeeting, listMeetings } from "../../services/softwareMeetingService";
import {
  MEETING_STATUSES,
  MEETING_TYPES,
  type MeetingLinks,
  type MeetingStatus,
  type MeetingType,
  type SoftwareMeeting,
} from "../../types/softwareMeeting";
import { hasExtraPermission } from "../../utils/extraModulePermissions";
import { parseServerDate } from "../../utils/serverDate";

type Tab = "list" | "calendar" | "reports";
const TABS: Array<[Tab, string]> = [["list", "Meetings"], ["calendar", "Calendar"], ["reports", "Reports"]];

type Open =
  | { kind: "schedule"; day?: string }
  | { kind: "call"; links?: MeetingLinks }
  | { kind: "view" | "edit" | "complete" | "cancel"; meeting: SoftwareMeeting };

function storedUserId(): string | null {
  try {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user");
    const id = raw ? (JSON.parse(raw) as { id?: unknown }).id : null;
    return typeof id === "string" ? id : null;
  } catch {
    return null;
  }
}

const startTime = (meeting: SoftwareMeeting) => parseServerDate(meeting.scheduled_start)?.getTime() ?? 0;

/** Scheduled meetings soonest first, then everything else newest first. */
function byRelevance(a: SoftwareMeeting, b: SoftwareMeeting): number {
  const aOpen = a.status === "Scheduled";
  const bOpen = b.status === "Scheduled";
  if (aOpen !== bOpen) return aOpen ? -1 : 1;
  return aOpen ? startTime(a) - startTime(b) : startTime(b) - startTime(a);
}

/** Meetings, calls and their reports. Backend: /api/v1/software-meetings (`activity.*` permissions). */
export default function SoftwareMeetings() {
  const canView = hasExtraPermission("activity.view");
  const canCreate = hasExtraPermission("activity.create");
  const canUpdate = hasExtraPermission("activity.update");
  const canViewLeads = hasExtraPermission("lead.view");
  const currentUserId = storedUserId();

  const [searchParams, setSearchParams] = useSearchParams();
  const tab: Tab = TABS.find(([key]) => key === searchParams.get("tab"))?.[0] ?? "list";
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [status, setStatus] = useState<MeetingStatus | "">("");
  const [type, setType] = useState<MeetingType | "">("");
  const [ownerId, setOwnerId] = useState("");
  const [projectId, setProjectId] = useState("");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<Open | null>(null);
  const [version, setVersion] = useState(0);
  const cancel = useAction();
  const { toast, show, dismiss } = useToast();

  const lookupState = useLoad(loadMeetingLookups, [], canView);
  const lookups = lookupState.data ?? EMPTY_LOOKUPS;
  const meetings = useLoad(
    () =>
      listMeetings({
        // The API filters on UTC dates: fetch a day either side and narrow by the viewer's local day below.
        from_date: from ? shiftDateKey(from, -1) : undefined,
        to_date: to ? shiftDateKey(to, 1) : undefined,
        status: status || undefined,
        meeting_type: type || undefined,
        owner_id: ownerId || undefined,
        project_id: projectId || undefined,
      }),
    [from, to, status, type, ownerId, projectId, version],
    canView && tab === "list"
  );

  if (!canView) return <Forbidden>Your role does not include access to meetings and calls.</Forbidden>;

  const query = search.trim().toLowerCase();
  const rows = (meetings.data ?? [])
    .filter((m) => {
      const day = meetingDayKey(m);
      return (!from || day >= from) && (!to || day <= to) && (!query || m.subject.toLowerCase().includes(query));
    })
    .sort(byRelevance);
  const filtered = Boolean(from || to || status || type || ownerId || projectId || query);

  const clearFilters = () => {
    setFrom("");
    setTo("");
    setStatus("");
    setType("");
    setOwnerId("");
    setProjectId("");
    setSearch("");
  };

  const finish = (message: string) => {
    setOpen(null);
    show(message);
    setVersion((v) => v + 1);
  };

  const actions = {
    onEdit: (meeting: SoftwareMeeting) => setOpen({ kind: "edit", meeting }),
    onComplete: (meeting: SoftwareMeeting) => setOpen({ kind: "complete", meeting }),
    onCancel: (meeting: SoftwareMeeting) => {
      cancel.setError(null);
      setOpen({ kind: "cancel", meeting });
    },
  };

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Meetings &amp; Calls</h1>
          <p>Schedule meetings, log calls, record outcomes and spot leads that have gone quiet.</p>
        </div>
        {canCreate && (
          <div className="swg-header-actions">
            <button type="button" className="sw-btn-secondary" onClick={() => setOpen({ kind: "call" })}>Log a call</button>
            <button type="button" className="sw-btn-primary" onClick={() => setOpen({ kind: "schedule" })}>+ Schedule meeting</button>
          </div>
        )}
      </div>

      <div className="swl-tabs" role="tablist" aria-label="Meeting views">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} className={`swl-tab${tab === key ? " active" : ""}`} onClick={() => setSearchParams({ tab: key }, { replace: true })}>
            {label}
          </button>
        ))}
      </div>

      {tab === "list" && (
        <>
          <div className="swl-toolbar">
            <div className="swl-grow">
              <label htmlFor="mf-search">Search</label>
              <input id="mf-search" type="search" className="sw-search-input" style={{ width: "100%" }} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Subject" />
            </div>
            <div>
              <label htmlFor="mf-from">From</label>
              <input id="mf-from" type="date" className="sw-filter-select" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
            </div>
            <div>
              <label htmlFor="mf-to">To</label>
              <input id="mf-to" type="date" className="sw-filter-select" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
            </div>
            <div>
              <label htmlFor="mf-status">Status</label>
              <select id="mf-status" className="sw-filter-select" value={status} onChange={(e) => setStatus(e.target.value as MeetingStatus | "")}>
                <option value="">All</option>
                {MEETING_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="mf-type">Type</label>
              <select id="mf-type" className="sw-filter-select" value={type} onChange={(e) => setType(e.target.value as MeetingType | "")}>
                <option value="">All</option>
                {MEETING_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            {lookups.users.length > 0 && (
              <div>
                <label htmlFor="mf-owner">Owner</label>
                <select id="mf-owner" className="sw-filter-select" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
                  <option value="">Everyone</option>
                  {lookups.users.map((u) => <option key={u.id} value={u.id}>{u.label}</option>)}
                </select>
              </div>
            )}
            {lookups.records.project_id.length > 0 && (
              <div>
                <label htmlFor="mf-project">Project</label>
                <select id="mf-project" className="sw-filter-select" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
                  <option value="">All</option>
                  {lookups.records.project_id.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                </select>
              </div>
            )}
            {filtered && <button type="button" className="sw-btn-secondary swl-btn-small" onClick={clearFilters}>Clear filters</button>}
          </div>

          {meetings.error ? (
            <LoadError message={meetings.error} forbidden={meetings.forbidden} onRetry={meetings.reload} />
          ) : meetings.loading ? (
            <LoadingRows />
          ) : (
            <section className="swl-panel" aria-label="Meetings">
              {rows.length === 0 ? (
                <EmptyState title={filtered ? "No meeting matches these filters" : "No meetings yet"}>
                  {filtered ? "Change or clear the filters." : canCreate ? "Schedule a meeting or log a call to get started." : "Meetings appear here once someone schedules them."}
                </EmptyState>
              ) : (
                <MeetingTable meetings={rows} lookups={lookups} currentUserId={currentUserId} canUpdate={canUpdate} onView={(meeting) => setOpen({ kind: "view", meeting })} {...actions} />
              )}
            </section>
          )}
        </>
      )}

      {tab === "calendar" && (
        <MeetingCalendar
          version={version}
          canCreate={canCreate}
          onOpen={(meeting) => setOpen({ kind: "view", meeting })}
          onSchedule={(day) => setOpen({ kind: "schedule", day })}
        />
      )}

      {tab === "reports" && (
        <MeetingReports
          version={version}
          canViewLeads={canViewLeads}
          onLogCall={canCreate ? (lead) => setOpen({ kind: "call", links: { lead_id: lead.id } }) : undefined}
        />
      )}

      {open?.kind === "schedule" && (
        <MeetingForm lookups={lookups} currentUserId={currentUserId} day={open.day} onClose={() => setOpen(null)} onSaved={() => finish("Meeting scheduled.")} />
      )}
      {open?.kind === "edit" && (
        <MeetingForm meeting={open.meeting} lookups={lookups} currentUserId={currentUserId} onClose={() => setOpen(null)} onSaved={() => finish("Meeting updated.")} />
      )}
      {open?.kind === "call" && <QuickCallForm lookups={lookups} initialLinks={open.links} onClose={() => setOpen(null)} onSaved={finish} />}
      {open?.kind === "complete" && <CompleteMeetingForm meeting={open.meeting} onClose={() => setOpen(null)} onSaved={finish} />}
      {open?.kind === "view" && (
        <MeetingDetails meeting={open.meeting} lookups={lookups} currentUserId={currentUserId} canUpdate={canUpdate} onClose={() => setOpen(null)} {...actions} />
      )}
      {open?.kind === "cancel" && (
        <Dialog
          title="Cancel meeting"
          submitLabel="Cancel the meeting"
          cancelLabel="Keep it"
          onClose={() => setOpen(null)}
          onSubmit={() => void cancel.run(() => cancelMeeting(open.meeting.id), () => finish("Meeting cancelled."))}
          busy={cancel.busy}
          error={cancel.error}
        >
          <p>Cancel <strong>{open.meeting.subject}</strong>? A cancelled meeting cannot be reopened or completed.</p>
        </Dialog>
      )}

      <Toast toast={toast} onDismiss={dismiss} />
    </div>
  );
}
