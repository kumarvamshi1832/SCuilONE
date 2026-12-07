import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import PageHeader from "../../components/common/PageHeader";
import PaidCollaborationInsights, { PaidDataUnavailable } from "../../components/agency/PaidCollaborationInsights";
import { getCachedAgencyActorMe, hasDedicatedAgencyToken } from "../../services/agencyAuthService";
import {
  agencyListNotifications,
  agencyListSharedProperties,
} from "../../services/agencyCollaborationService";
import {
  agencyGetCommissionsSummary,
  agencyListSaleBookingRequests,
  getAgencyBookingPaymentSummary,
  getAgencyDashboardSummary,
  listAgencyLeads,
  listAgencyRequirements,
} from "../../services/agencyWorkflowService";
import type {
  AgencyActorMeResponse,
  AgencyNotificationItem,
  AgencySharedProperty,
} from "../../types/agency";
import type {
  AgencyBookingPaymentSummary,
  AgencyCommissionsSummaryResponse,
  AgencyDashboardSummary,
  AgencyLead,
  AgencyRequirement,
  AgencySaleBookingRequestRecord,
} from "../../types/agencyWorkflow";
import {
  formatInrCurrency,
  formatNotificationCompactTimeIst,
  formatNotificationMessage,
  getBadgeToneClass,
  getCommissionBadgeToneClass,
  mapCommissionStatusLabel,
  readAgencyActivityStore,
  readAllCompanyBookingDecisions,
  reconcileTrackedBookingsWithBackend,
  resolveAgencyBookingDisplayStatus,
  resolveNotificationDestination,
  writeAgencyActivityStore,
} from "../../utils/agencyCollaborationView";
import {
  buildDailyActivity,
  computePeriodTrend,
  countByStatus,
  formatInrCompact,
  isSharedPropertyAvailable,
  parseApiTimestamp,
  selectUpcomingVisits,
  toAmount,
  type PeriodTrend,
} from "../../utils/agencyDashboardInsights";
import { AGENCY_ACTIVITY_EVENT, formatSyncedAgo, useLiveRefresh } from "../../hooks/useLiveRefresh";
import "./AgencyDashboard.css";
import { shouldReloadAfterCheck } from "../../utils/liveRefreshController";
import {
  countWithStatus,
  gapLabel,
  isPaidAgencyWorkspaceMode,
  missingDataKind,
  readSourceFailures,
  type DashboardSourceKey,
  type SourceFailures,
  type SourceGap,
} from "../../utils/paidAgencyDashboard";
import {
  AlertCircleIcon,
  BellIcon,
  BuildingIcon,
  ChevronRightIcon,
  ClockIcon,
  CoinsIcon,
  FileTextIcon,
  FolderKanbanIcon,
  HomeIcon,
  LayersIcon,
  ReceiptIcon,
  RefreshIcon,
  UserPlusIcon,
  UsersIcon,
} from "../../components/common/SupportPortalIcons";

/** Days shown in the activity chart. */
const ACTIVITY_DAYS = 14;
/** Window for the "vs previous period" comparison on KPI tiles. */
const TREND_DAYS = 7;
/** How often the dashboard checks the backend for changes while the tab is visible. */
const LIVE_POLL_MS = 60000;
/** Longest the dashboard goes without a full reload, even when the light check sees no change. */
const FULL_RELOAD_MAX_AGE_MS = 5 * 60 * 1000;
/** Booking requests shown per page in the "Recent bookings" panel. */
const RECENT_BOOKINGS_PAGE_SIZE = 5;
/** Status filter options for the "Recent bookings" panel; values match the backend request status (lowercased). */
const BOOKING_STATUS_FILTERS: { value: string; label: string }[] = [
  { value: "all", label: "All statuses" },
  { value: "requested", label: "Pending approval" },
  { value: "approved", label: "Approved" },
  { value: "confirmed", label: "Confirmed" },
  { value: "rejected", label: "Rejected" },
  { value: "expired", label: "Expired" },
  { value: "cancelled", label: "Cancelled" },
];

interface DashboardVisit {
  id: string;
  scheduledStart: string | null;
  scheduledEnd?: string | null;
  status: string;
  companyApprovalStatus: string;
  propertyName: string;
  leadName?: string | null;
  companyName?: string | null;
}

function detailFromError(reason: unknown): string | null {
  const detail = (reason as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === "string" && detail ? detail : null;
}

/** Fingerprint of what the dashboard depends on; a change means "reload everything". */
function buildSignature(
  summary: AgencyDashboardSummary | null,
  latestNotificationId: string | undefined,
  unreadCount: number | undefined
): string {
  return JSON.stringify([
    summary?.connections,
    summary?.authorized_inventory_count,
    summary?.pipeline,
    summary?.team_members_active,
    latestNotificationId || "",
    typeof unreadCount === "number" ? unreadCount : -1,
  ]);
}

/** Badge tone for composite status labels such as "Booking Confirmed" or "Approved · Token Verified". */
function statusTone(label?: string | null): string {
  const lower = String(label || "").toLowerCase();
  if (lower.includes("reject") || lower.includes("fail") || lower.includes("cancel") || lower.includes("expired")) {
    return "rejected";
  }
  if (lower.includes("pending") || lower.includes("under verification")) return "pending";
  if (lower.includes("confirmed") || lower.includes("completed") || lower.includes("verified")) return "active";
  if (lower === "approved" || lower.startsWith("approved")) return "info";
  return getBadgeToneClass(label);
}

function notificationTone(eventType: string): "success" | "warning" | "danger" | "info" | "" {
  const evt = eventType.toLowerCase();
  if (evt.includes("reject") || evt.includes("revers") || evt.includes("fail") || evt.includes("terminat")) {
    return "danger";
  }
  if (evt.includes("paid") || evt.includes("verified") || evt.includes("booked") || evt.includes("activated")) {
    return "success";
  }
  if (evt.includes("eligible") || evt.includes("held") || evt.includes("pending")) return "warning";
  if (evt.includes("approve") || evt.includes("visit") || evt.includes("offer")) return "info";
  return "";
}

function notificationIcon(eventType: string): ReactNode {
  const evt = eventType.toLowerCase();
  if (evt.includes("commission")) return <CoinsIcon size={16} />;
  if (evt.includes("visit")) return <ClockIcon size={16} />;
  if (evt.includes("offer")) return <ReceiptIcon size={16} />;
  if (evt.includes("connection")) return <BuildingIcon size={16} />;
  if (evt.includes("booking") || evt.includes("payment") || evt.includes("agreement")) {
    return <FolderKanbanIcon size={16} />;
  }
  if (evt.includes("property")) return <HomeIcon size={16} />;
  return <BellIcon size={16} />;
}

function TrendFoot({ trend, noun }: { trend: PeriodTrend | null; noun: string }) {
  if (!trend) return null;
  if (trend.percent !== null) {
    const arrow = trend.direction === "up" ? "↑" : trend.direction === "down" ? "↓" : "→";
    return (
      <>
        <span
          className={`agd-trend ${trend.direction === "flat" ? "" : trend.direction}`}
          title={`${trend.current} in the last ${TREND_DAYS} days, ${trend.previous} in the ${TREND_DAYS} days before`}
        >
          {arrow} {Math.abs(trend.percent)}%
        </span>
        <span>vs previous {TREND_DAYS} days</span>
      </>
    );
  }
  if (trend.current > 0) {
    return (
      <>
        <span className="agd-trend up" title={`None in the ${TREND_DAYS} days before`}>
          +{trend.current}
        </span>
        <span>
          new {noun} in last {TREND_DAYS} days
        </span>
      </>
    );
  }
  return (
    <span>
      No new {noun} in last {TREND_DAYS} days
    </span>
  );
}

interface KpiTileProps {
  to: string;
  label: string;
  icon: ReactNode;
  /** Colour family of the icon chip; presentation only. */
  tone?: "accent" | "teal" | "success" | "warning";
  value: ReactNode;
  valueTitle?: string;
  loading: boolean;
  /** Set (paid workspace only) when the figure could not be loaded, so it is not shown as zero. */
  unavailable?: SourceGap | null;
  children?: ReactNode;
}

function KpiTile({ to, label, icon, tone = "accent", value, valueTitle, loading, unavailable, children }: KpiTileProps) {
  return (
    <Link to={to} className={`agd-kpi tone-${tone}`} aria-label={`${label}: open details`}>
      <div className="agd-kpi-top">
        <span className="agd-kpi-label">{label}</span>
        <span className={`agd-kpi-icon tone-${tone}`} aria-hidden="true">
          {icon}
        </span>
      </div>
      {loading ? (
        <>
          <span className="ag-skeleton" style={{ width: "46%", height: 30 }} aria-hidden="true" />
          <span className="ag-skeleton" style={{ width: "72%", height: 14 }} aria-hidden="true" />
        </>
      ) : unavailable ? (
        <>
          <span className="agd-kpi-value pad-kpi-value" aria-hidden="true">
            —
          </span>
          <span className="agd-kpi-foot pad-kpi-unavailable">{gapLabel(unavailable)}</span>
        </>
      ) : (
        <>
          <span className="agd-kpi-value" title={valueTitle}>
            {value}
          </span>
          <span className="agd-kpi-foot">{children}</span>
        </>
      )}
    </Link>
  );
}

function PanelSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }} aria-hidden="true">
      {Array.from({ length: rows }).map((_, i) => (
        <span key={i} className="ag-skeleton" style={{ width: `${92 - i * 9}%`, height: 16 }} />
      ))}
    </div>
  );
}

interface ActivityTooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: Array<{ name?: string | number; value?: number | string; color?: string }>;
}

function ActivityTooltip({ active, label, payload }: ActivityTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="agd-tooltip">
      <div className="agd-tooltip-title">{label}</div>
      {payload.map((entry) => (
        <div key={String(entry.name)} className="agd-tooltip-row">
          <span className="agd-legend-swatch" style={{ background: entry.color }} />
          <span>{entry.name}</span>
          <strong>{entry.value}</strong>
        </div>
      ))}
    </div>
  );
}

export default function AgencyDashboard() {
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe || getCachedAgencyActorMe();
  const agencyId = agencyMe?.agency_id || null;
  const operatingMode = agencyMe?.operating_mode;
  /** Paid workspace boundary. Everything gated on this is absent in Free External Collaboration. */
  const isPaidWorkspace = isPaidAgencyWorkspaceMode(operatingMode, hasDedicatedAgencyToken());

  const [summary, setSummary] = useState<AgencyDashboardSummary | null>(null);
  const [commissionsSummary, setCommissionsSummary] = useState<AgencyCommissionsSummaryResponse | null>(null);
  const [notifications, setNotifications] = useState<AgencyNotificationItem[]>([]);
  const [properties, setProperties] = useState<AgencySharedProperty[]>([]);
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [requirements, setRequirements] = useState<AgencyRequirement[]>([]);
  const [bookingRequests, setBookingRequests] = useState<AgencySaleBookingRequestRecord[]>([]);
  const [visits, setVisits] = useState<DashboardVisit[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  /** Collaboration sources whose last request failed; used in the paid workspace only. */
  const [sourceFailures, setSourceFailures] = useState<SourceFailures>({});
  const loadedSourcesRef = useRef(new Set<DashboardSourceKey>());

  const signatureRef = useRef<string>("");
  const fullLoadInFlightRef = useRef<Promise<boolean> | null>(null);
  const lastFullLoadAtRef = useRef<number>(0);

  const runFullLoad = useCallback(
    async (silent: boolean, knownSummary?: AgencyDashboardSummary): Promise<boolean> => {
      if (!silent) setLoading(true);
      try {
        const [dashRes, notifRes, propsRes, commRes, leadsRes, reqsRes, bookingsRes] =
          await Promise.allSettled([
            // The background check has just read the summary; do not ask for it twice.
            knownSummary ? Promise.resolve(knownSummary) : getAgencyDashboardSummary(),
            agencyListNotifications(false, { skip: 0, limit: 100 }),
            agencyListSharedProperties(),
            agencyGetCommissionsSummary(),
            listAgencyLeads(),
            listAgencyRequirements(),
            agencyListSaleBookingRequests(),
          ]);

        const failures = readSourceFailures(
          {
            summary: dashRes,
            activity: notifRes,
            properties: propsRes,
            commissions: commRes,
            leads: leadsRes,
            requirements: reqsRes,
            bookings: bookingsRes,
          },
          loadedSourcesRef.current
        );
        // Keeps the same object when nothing changed, so a clean load causes no extra render.
        setSourceFailures((prev) => (JSON.stringify(prev) === JSON.stringify(failures) ? prev : failures));

        let nextSummary: AgencyDashboardSummary | null = null;
        if (dashRes.status === "fulfilled") {
          nextSummary = dashRes.value;
          setSummary(nextSummary);
          setError(null);
        } else {
          // A failed background refresh keeps the figures already on screen; the
          // live indicator reports it instead of replacing the page with an error.
          if (!silent) {
            setError(detailFromError(dashRes.reason) || "Failed to load agency dashboard metrics.");
            setSummary(null);
          }
        }

        if (commRes.status === "fulfilled") setCommissionsSummary(commRes.value);
        else if (!silent) setCommissionsSummary(null);

        if (leadsRes.status === "fulfilled") {
          setLeads(Array.isArray(leadsRes.value?.items) ? leadsRes.value.items : []);
        }
        if (reqsRes.status === "fulfilled") {
          setRequirements(Array.isArray(reqsRes.value?.items) ? reqsRes.value.items : []);
        }
        if (bookingsRes.status === "fulfilled") {
          setBookingRequests(Array.isArray(bookingsRes.value) ? bookingsRes.value : []);
        }

        const notifOk = notifRes.status === "fulfilled";
        const notifItems: AgencyNotificationItem[] =
          notifOk && Array.isArray(notifRes.value?.items) ? notifRes.value.items : [];
        if (notifOk) setNotifications(notifItems);

        const propsOk = propsRes.status === "fulfilled";
        const propItems: AgencySharedProperty[] =
          propsOk && Array.isArray(propsRes.value?.items) ? propsRes.value.items : [];
        if (propsOk) setProperties(propItems);

        const activity = readAgencyActivityStore(agencyId);

        // Site visits requested from partner companies, as tracked in this browser. A paid
        // workspace's own-CRM visits are separate records and are not shown on this dashboard.
        const visitsById = new Map<string, DashboardVisit>();
        for (const v of activity.visits) {
          visitsById.set(v.id, {
            id: v.id,
            scheduledStart: v.scheduledStart || null,
            scheduledEnd: v.scheduledEnd || null,
            status: v.status,
            companyApprovalStatus: v.companyApprovalStatus,
            propertyName: v.propertyName,
            leadName: v.leadName,
            companyName: v.companyName,
          });
        }
        setVisits(Array.from(visitsById.values()));

        // Stored booking requests are brought up to date from the notification feed and payment summaries.
        if (notifOk && propsOk) {
          const companyDecisions = readAllCompanyBookingDecisions();
          const candidateBookingIds = new Set<string>();
          for (const req of activity.bookings) {
            if (req.confirmedBookingId) candidateBookingIds.add(req.confirmedBookingId);
            const decided = companyDecisions[req.id];
            if (decided?.bookingId) candidateBookingIds.add(decided.bookingId);
          }
          for (const notif of notifItems) {
            const evt = String(notif.event_type || "").toLowerCase();
            const rawBookingId = notif.payload?.booking_id;
            if (
              (evt === "property_held" || evt === "property_booked" || evt.includes("booking")) &&
              typeof rawBookingId === "string" &&
              rawBookingId
            ) {
              candidateBookingIds.add(rawBookingId);
            }
          }

          const summaryMap = new Map<string, AgencyBookingPaymentSummary>();
          if (candidateBookingIds.size > 0) {
            const pairs = await Promise.all(
              Array.from(candidateBookingIds).map(async (id) => {
                const paySum = await getAgencyBookingPaymentSummary(id).catch(() => null);
                return [id, paySum] as const;
              })
            );
            for (const [id, paySum] of pairs) {
              if (paySum) {
                summaryMap.set(id, paySum);
              }
            }
          }

          const reconciled = reconcileTrackedBookingsWithBackend(activity.bookings, notifItems, summaryMap);
          if (reconciled.changed && agencyId) {
            writeAgencyActivityStore(agencyId, { ...activity, bookings: reconciled.bookings });
          }
        }

        if (nextSummary) {
          signatureRef.current = buildSignature(
            nextSummary,
            notifOk ? notifItems[0]?.id : undefined,
            notifOk ? notifRes.value?.unread_count : undefined
          );
          lastFullLoadAtRef.current = Date.now();
        }
        return dashRes.status === "fulfilled";
      } catch (err: unknown) {
        if (!silent) setError(detailFromError(err) || "Failed to load agency dashboard metrics.");
        return false;
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [agencyId]
  );

  /** Full reload; concurrent callers share the request already in flight. */
  const loadDashboard = useCallback(
    (silent: boolean, knownSummary?: AgencyDashboardSummary): Promise<boolean> => {
      if (fullLoadInFlightRef.current) return fullLoadInFlightRef.current;
      const run = runFullLoad(silent, knownSummary).finally(() => {
        fullLoadInFlightRef.current = null;
      });
      fullLoadInFlightRef.current = run;
      return run;
    },
    [runFullLoad]
  );

  /**
   * Background check: two light calls. The heavy reload runs when the pipeline
   * counts or the newest notification changed, and otherwise at most every
   * FULL_RELOAD_MAX_AGE_MS — a status can change (a visit completed, a unit
   * reserved, a payout approved) without moving any count or writing a
   * notification, and must still reach this screen.
   */
  const checkForChanges = useCallback(async () => {
    const [nextSummary, notifHead] = await Promise.all([
      getAgencyDashboardSummary(),
      agencyListNotifications(false, { skip: 0, limit: 1 }),
    ]);
    const reason = shouldReloadAfterCheck({
      previousSignature: signatureRef.current,
      nextSignature: buildSignature(nextSummary, notifHead.items?.[0]?.id, notifHead.unread_count),
      lastFullLoadAt: lastFullLoadAtRef.current,
      now: Date.now(),
      maxAgeMs: FULL_RELOAD_MAX_AGE_MS,
    });
    if (!reason) return;
    const ok = await loadDashboard(true, nextSummary);
    if (!ok) throw new Error("Dashboard refresh failed");
  }, [loadDashboard]);

  const live = useLiveRefresh(checkForChanges, {
    intervalMs: LIVE_POLL_MS,
    events: ["agency:notifications-updated", AGENCY_ACTIVITY_EVENT],
  });
  const { markSynced } = live;

  useEffect(() => {
    let cancelled = false;
    void loadDashboard(false).then((ok) => {
      if (ok && !cancelled) markSynced();
    });
    return () => {
      cancelled = true;
    };
  }, [loadDashboard, markSynced]);

  const [manualRefreshing, setManualRefreshing] = useState(false);
  const handleManualRefresh = useCallback(async () => {
    if (manualRefreshing) return;
    setManualRefreshing(true);
    try {
      const ok = await loadDashboard(true);
      if (ok) markSynced();
      else setError("Could not refresh the dashboard. The figures shown are from the last successful load.");
    } finally {
      setManualRefreshing(false);
    }
  }, [loadDashboard, manualRefreshing, markSynced]);

  // Re-render the "updated … ago" label without refetching anything.
  const [, setClockTick] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setClockTick((n) => n + 1), 30000);
    return () => window.clearInterval(id);
  }, []);

  /* ---- Derived, API-backed figures ---- */
  const availableProperties = useMemo(
    () => properties.filter((p) => isSharedPropertyAvailable(p.status)),
    [properties]
  );
  const inventoryByStatus = useMemo(() => countByStatus(properties.map((p) => p.status)), [properties]);

  const leadsTrend = useMemo(
    () => (leads.length ? computePeriodTrend(leads.map((l) => l.created_at), TREND_DAYS) : null),
    [leads]
  );
  const requirementsTrend = useMemo(
    () =>
      requirements.length ? computePeriodTrend(requirements.map((r) => r.created_at), TREND_DAYS) : null,
    [requirements]
  );
  const bookingsTrend = useMemo(
    () =>
      bookingRequests.length
        ? computePeriodTrend(bookingRequests.map((b) => b.created_at), TREND_DAYS)
        : null,
    [bookingRequests]
  );

  const activityData = useMemo(
    () =>
      buildDailyActivity(
        [leads.map((l) => l.created_at), bookingRequests.map((b) => b.created_at)],
        ACTIVITY_DAYS
      ).map((point) => ({
        label: point.label,
        leads: point.counts[0] ?? 0,
        bookings: point.counts[1] ?? 0,
      })),
    [leads, bookingRequests]
  );
  const activityTotals = useMemo(
    () =>
      activityData.reduce(
        (acc, point) => ({ leads: acc.leads + point.leads, bookings: acc.bookings + point.bookings }),
        { leads: 0, bookings: 0 }
      ),
    [activityData]
  );

  const pipelineStages = useMemo(() => {
    const p = summary?.pipeline;
    return [
      { label: "Leads & clients", value: p?.leads ?? 0 },
      { label: "Active requirements", value: p?.active_requirements ?? 0 },
      { label: "Shortlisted", value: p?.shortlists ?? 0 },
      { label: "Site visits", value: p?.site_visits ?? 0 },
      { label: "Offers", value: p?.offers ?? 0 },
      { label: "Booking requests", value: p?.sale_booking_requests ?? 0 },
      {
        label: isPaidWorkspace ? "Bookings (all statuses)" : "Bookings",
        value: p?.confirmed_or_pending_bookings ?? 0,
      },
    ];
  }, [summary, isPaidWorkspace]);
  const pipelineMax = Math.max(1, ...pipelineStages.map((s) => s.value));

  const upcomingVisits = useMemo(() => selectUpcomingVisits(visits), [visits]);

  const [bookingStatusFilter, setBookingStatusFilter] = useState<string>("all");
  const [bookingPage, setBookingPage] = useState(1);

  const filteredBookings = useMemo(
    () =>
      [...bookingRequests]
        .filter(
          (b) =>
            bookingStatusFilter === "all" ||
            String(b.status || "Requested").trim().toLowerCase() === bookingStatusFilter
        )
        .sort(
          (a, b) =>
            (parseApiTimestamp(b.created_at)?.getTime() || 0) -
            (parseApiTimestamp(a.created_at)?.getTime() || 0)
        ),
    [bookingRequests, bookingStatusFilter]
  );
  const bookingPageCount = Math.max(1, Math.ceil(filteredBookings.length / RECENT_BOOKINGS_PAGE_SIZE));
  const safeBookingPage = Math.min(bookingPage, bookingPageCount);
  const recentBookings = useMemo(
    () =>
      filteredBookings.slice(
        (safeBookingPage - 1) * RECENT_BOOKINGS_PAGE_SIZE,
        safeBookingPage * RECENT_BOOKINGS_PAGE_SIZE
      ),
    [filteredBookings, safeBookingPage]
  );

  const propertyDemand = useMemo(() => {
    const byProperty = new Map<
      string,
      { id: string; name: string; city: string | null; requests: number; latestAt: number; latestStatus: string }
    >();
    for (const b of bookingRequests) {
      const id = b.property?.id;
      if (!id) continue;
      const at = parseApiTimestamp(b.created_at)?.getTime() || 0;
      const row = byProperty.get(id);
      if (!row) {
        byProperty.set(id, {
          id,
          name: b.property.name || "Property",
          city: b.property.city,
          requests: 1,
          latestAt: at,
          latestStatus: b.status,
        });
      } else {
        row.requests += 1;
        if (at > row.latestAt) {
          row.latestAt = at;
          row.latestStatus = b.status;
        }
      }
    }
    return Array.from(byProperty.values())
      .sort((a, b) => b.requests - a.requests || b.latestAt - a.latestAt)
      .slice(0, 5);
  }, [bookingRequests]);

  const commissionSplit = useMemo(() => {
    const eligible = toAmount(commissionsSummary?.eligible_total);
    const approved = toAmount(commissionsSummary?.approved_total);
    const paid = toAmount(commissionsSummary?.paid_total);
    return {
      total: eligible + approved + paid,
      rows: [
        { key: "eligible", label: "Eligible · awaiting approval", amount: eligible },
        { key: "approved", label: "Approved · unpaid", amount: approved },
        { key: "paid", label: "Paid", amount: paid },
      ],
    };
  }, [commissionsSummary]);

  const recentNotifications = notifications.slice(0, 6);
  const syncedAgo = formatSyncedAgo(live.lastSyncedAt);
  const isRefreshing = manualRefreshing || live.refreshing;
  const connectionsActive = summary?.connections.active ?? 0;
  const connectionsPending = summary?.connections.pending ?? 0;
  const qualifiedLeads = useMemo(
    () =>
      countWithStatus(
        leads.map((lead) => lead.status),
        "Qualified"
      ),
    [leads]
  );

  /* ---- Paid only: data that could not be loaded is marked, never shown as zero. All null in Free. ---- */
  const checkGaps = isPaidWorkspace && !loading;
  const gapFor = (...keys: DashboardSourceKey[]) => (checkGaps ? missingDataKind(sourceFailures, ...keys) : null);
  const summaryGap: SourceGap | null = checkGaps && !summary ? (sourceFailures.summary?.kind ?? "error") : null;
  const commissionsGap: SourceGap | null =
    checkGaps && !commissionsSummary ? (sourceFailures.commissions?.kind ?? "error") : null;
  const leadsGap = gapFor("leads");
  const requirementsGap = gapFor("requirements");
  const propertiesGap = gapFor("properties");
  const bookingsGap = gapFor("bookings");
  const feedGap = gapFor("activity");
  const chartGap = gapFor("leads", "bookings");

  const todayLabel = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  return (
    <div className="agd">
      <PageHeader
        title={agencyMe?.display_name ? `Welcome back, ${agencyMe.display_name}` : "Welcome back"}
        subtitle={
          <>
            <span className="agd-head-date">{todayLabel}</span>
            <span className="agd-head-tagline">Your clients, properties, site visits and bookings at a glance.</span>
          </>
        }
        actions={
          <>
            <span
              className={`ag-live ${live.failed ? "is-error" : ""}`}
              role="status"
              title={
                live.failed
                  ? "The last background refresh failed. Use Refresh to try again."
                  : `Checks for changes every ${Math.round(LIVE_POLL_MS / 1000)} seconds while this tab is open.`
              }
            >
              <span className="ag-live-dot" aria-hidden="true" />
              <span className="ag-live-text">
                {live.failed
                  ? "Refresh failed"
                  : syncedAgo
                    ? `Live · updated ${syncedAgo}`
                    : loading
                      ? "Loading…"
                      : "Live"}
              </span>
            </span>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void handleManualRefresh()}
              disabled={isRefreshing || loading}
              aria-busy={isRefreshing}
            >
              <RefreshIcon size={14} className={isRefreshing ? "ag-spin" : undefined} />
              <span>{isRefreshing ? "Refreshing…" : "Refresh"}</span>
            </button>
            <Link
              to="/agency/notifications"
              className="agency-btn-secondary agd-head-icon-btn"
              aria-label="Open notifications"
              title="Notifications"
            >
              <BellIcon size={16} />
            </Link>
            <Link to="/agency/leads" className="agency-btn-action agd-primary-cta">
              <UserPlusIcon size={16} />
              <span>Add client</span>
            </Link>
          </>
        }
      />

      {error && (
        <div className="agency-login-alert" role="alert" style={{ marginBottom: 0 }}>
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      {isPaidWorkspace && (
        <div className="pad-section-head" style={{ borderTop: 0, paddingTop: 0 }}>
          <div>
            <h2 className="pad-section-title">Partner collaboration</h2>
            <p className="pad-section-desc">
              Client leads, requirements, shared inventory, bookings and commissions from your work with
              connected companies.
            </p>
          </div>
          <span className="pad-scope-tag">Collaboration data</span>
        </div>
      )}

      {/* Lead figures */}
      <section className="agd-kpis agd-kpis--primary" aria-label="Key figures">
        <KpiTile
          to="/agency/leads"
          label="Leads & clients"
          icon={<UsersIcon size={20} />}
          value={summary?.pipeline.leads ?? 0}
          tone="accent"
          loading={loading}
          unavailable={summaryGap}
        >
          {isPaidWorkspace && leads.length > 0 && <span>{qualifiedLeads} qualified ·</span>}
          {leadsGap ? <span>Lead details unavailable</span> : <TrendFoot trend={leadsTrend} noun="leads" />}
        </KpiTile>

        <KpiTile
          to="/agency/requirements"
          label="Active requirements"
          icon={<FileTextIcon size={20} />}
          value={summary?.pipeline.active_requirements ?? 0}
          tone="teal"
          loading={loading}
          unavailable={summaryGap}
        >
          {requirementsGap ? (
            <span>Requirement details unavailable</span>
          ) : (
            <TrendFoot trend={requirementsTrend} noun="requirements" />
          )}
        </KpiTile>

        <KpiTile
          to="/agency/properties"
          label="Available properties"
          icon={<HomeIcon size={20} />}
          value={availableProperties.length}
          tone="success"
          loading={loading}
          unavailable={propertiesGap}
        >
          <span>
            of {summary?.authorized_inventory_count ?? properties.length} shared with your agency
          </span>
        </KpiTile>

        <KpiTile
          to="/agency/bookings"
          label={isPaidWorkspace ? "Bookings (all statuses)" : "Bookings"}
          icon={<FolderKanbanIcon size={20} />}
          value={summary?.pipeline.confirmed_or_pending_bookings ?? 0}
          tone="warning"
          loading={loading}
          unavailable={summaryGap}
        >
          {isPaidWorkspace ? (
            <span>{summary?.pipeline.sale_booking_requests ?? 0} sale booking requests sent</span>
          ) : bookingsTrend ? (
            <TrendFoot trend={bookingsTrend} noun="requests" />
          ) : (
            <span>{summary?.pipeline.sale_booking_requests ?? 0} booking requests</span>
          )}
        </KpiTile>
      </section>

      {/* Supporting figures */}
      <section className="agd-kpis agd-kpis--secondary" aria-label="More figures">
        <KpiTile
          to="/agency/requirements"
          label="Shortlisted"
          icon={<LayersIcon size={20} />}
          value={summary?.pipeline.shortlists ?? 0}
          loading={loading}
          unavailable={summaryGap}
        >
          <span>Matches saved for clients</span>
        </KpiTile>

        <KpiTile
          to="/agency/site-visits"
          label="Site visits"
          icon={<ClockIcon size={20} />}
          value={summary?.pipeline.site_visits ?? 0}
          loading={loading}
          unavailable={summaryGap}
        >
          <span>
            {upcomingVisits.length > 0
              ? `${upcomingVisits.length} upcoming`
              : "Requested or conducted"}
          </span>
        </KpiTile>

        <KpiTile
          to="/agency/offers"
          label="Offers"
          icon={<ReceiptIcon size={20} />}
          value={summary?.pipeline.offers ?? 0}
          loading={loading}
          unavailable={summaryGap}
        >
          <span>Submitted to companies</span>
        </KpiTile>

        <KpiTile
          to="/agency/commissions"
          label="Commission paid"
          icon={<CoinsIcon size={20} />}
          value={formatInrCompact(commissionsSummary?.paid_total)}
          valueTitle={formatInrCurrency(commissionsSummary?.paid_total ?? 0)}
          loading={loading}
          unavailable={commissionsGap}
        >
          <span>
            {formatInrCompact(commissionsSummary?.approved_total)} approved ·{" "}
            {formatInrCompact(commissionsSummary?.eligible_total)} awaiting approval
          </span>
        </KpiTile>
      </section>

      {isPaidWorkspace && (
        <>
          <h2 className="agd-section-title">Status overview</h2>
          <PaidCollaborationInsights
            loading={loading}
            summary={summary}
            leads={leads}
            bookingRequests={bookingRequests}
            failures={sourceFailures}
          />
        </>
      )}

      <h2 className="agd-section-title">Today</h2>

      {/* Bookings and activity */}
      <div className="agd-grid-3">
        <section className="agency-card agd-panel" aria-labelledby="agd-bookings-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-bookings-title" className="agency-card-title">
                Recent bookings
              </h2>
              <p className="agency-card-desc">Latest sale booking requests.</p>
            </div>
            <Link to="/agency/bookings" className="agd-panel-link">
              All bookings <ChevronRightIcon size={14} />
            </Link>
          </div>
          {!loading && !bookingsGap && bookingRequests.length > 0 && (
            <div className="agd-panel-toolbar">
              <label htmlFor="agd-bookings-status" className="ag-sr-only">
                Filter bookings by status
              </label>
              <select
                id="agd-bookings-status"
                className="agency-booking-control agd-panel-select"
                value={bookingStatusFilter}
                onChange={(e) => {
                  setBookingStatusFilter(e.target.value);
                  setBookingPage(1);
                }}
              >
                {BOOKING_STATUS_FILTERS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className="agd-panel-count">
                {filteredBookings.length} {filteredBookings.length === 1 ? "request" : "requests"}
              </span>
            </div>
          )}
          <div className="agd-panel-body">
            {loading ? (
              <PanelSkeleton />
            ) : bookingsGap ? (
              <PaidDataUnavailable kind={bookingsGap} subject="booking requests" />
            ) : bookingRequests.length === 0 ? (
              <div className="agd-empty">
                <strong>No booking requests yet</strong>
                <span>Requests you send to companies appear here with their decision.</span>
              </div>
            ) : recentBookings.length === 0 ? (
              <div className="agd-empty">
                <strong>No bookings with this status</strong>
                <span>Choose another status to see more booking requests.</span>
              </div>
            ) : (
              <ul className="agd-list">
                {recentBookings.map((booking) => {
                  const statusLabel = resolveAgencyBookingDisplayStatus(booking.status);
                  const price = booking.agreed_price || booking.proposed_price;
                  return (
                    <li key={booking.id} className="agd-list-item">
                      <div className="agd-list-main">
                        <p className="agd-list-title">
                          <Link to="/agency/bookings" state={{ focusRequestId: booking.id }} className="agd-list-link">
                            {booking.property?.name || "Property"}
                          </Link>
                        </p>
                        <p className="agd-list-desc">
                          {booking.buyer?.name || "Buyer"} ·{" "}
                          {formatNotificationCompactTimeIst(booking.created_at)}
                        </p>
                      </div>
                      <div className="agd-list-meta">
                        <strong title={formatInrCurrency(price)}>{formatInrCompact(price)}</strong>
                        <span className={`agency-badge ${statusTone(statusLabel)}`}>
                          {statusLabel}
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
          {!loading && !bookingsGap && bookingPageCount > 1 && (
            <nav className="agd-panel-pager" aria-label="Recent bookings pages">
              <button
                type="button"
                className="agd-pager-btn"
                onClick={() => setBookingPage(safeBookingPage - 1)}
                disabled={safeBookingPage <= 1}
              >
                Previous
              </button>
              <span className="agd-pager-info" aria-live="polite">
                Page {safeBookingPage} of {bookingPageCount}
              </span>
              <button
                type="button"
                className="agd-pager-btn"
                onClick={() => setBookingPage(safeBookingPage + 1)}
                disabled={safeBookingPage >= bookingPageCount}
              >
                Next
              </button>
            </nav>
          )}
        </section>

        <section className="agency-card agd-panel" aria-labelledby="agd-feed-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-feed-title" className="agency-card-title">
                Recent activity
              </h2>
              <p className="agency-card-desc">Latest updates from connected companies.</p>
            </div>
            <Link to="/agency/notifications" className="agd-panel-link">
              All activity <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <PanelSkeleton />
            ) : feedGap ? (
              <PaidDataUnavailable kind={feedGap} subject="recent activity" />
            ) : recentNotifications.length === 0 ? (
              <div className="agd-empty">
                <strong>No activity yet</strong>
                <span>Approvals, payments and commission updates will show up here.</span>
              </div>
            ) : (
              <ul className="agd-list agd-timeline">
                {recentNotifications.map((notif) => {
                  const tone = notificationTone(String(notif.event_type || ""));
                  const destination = resolveNotificationDestination(notif);
                  const message = formatNotificationMessage(notif.message, {
                    eventType: notif.event_type,
                  }).text;
                  return (
                    <li key={notif.id} className="agd-list-item">
                      <span className={`agd-list-icon ${tone ? `tone-${tone}` : ""}`} aria-hidden="true">
                        {notificationIcon(String(notif.event_type || ""))}
                      </span>
                      <div className="agd-list-main">
                        <p className={`agd-list-title ${notif.is_read ? "" : "is-unread"}`}>
                          <Link to={destination.pathname} state={destination.state} className="agd-list-link">
                            {notif.title}
                          </Link>
                        </p>
                        <p className="agd-list-desc">{message}</p>
                      </div>
                      <div className="agd-list-meta">
                        <span>{formatNotificationCompactTimeIst(notif.created_at)}</span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </section>
      </div>

      <h2 className="agd-section-title">Business analytics</h2>

      {/* Activity + pipeline */}
      <div className="agd-grid-2">
        <section className="agency-card agd-panel" aria-labelledby="agd-activity-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-activity-title" className="agency-card-title">
                New leads and booking requests
              </h2>
              <p className="agency-card-desc">Per day, last {ACTIVITY_DAYS} days (IST).</p>
            </div>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <span className="ag-skeleton" style={{ width: "100%", height: 260 }} aria-hidden="true" />
            ) : chartGap ? (
              <PaidDataUnavailable kind={chartGap} subject="lead and booking activity" />
            ) : activityTotals.leads + activityTotals.bookings === 0 ? (
              <div className="agd-empty">
                <strong>No new activity in the last {ACTIVITY_DAYS} days</strong>
                <span>New leads and booking requests will be charted here as they are created.</span>
              </div>
            ) : (
              <figure
                style={{ margin: 0 }}
                aria-label={`Last ${ACTIVITY_DAYS} days: ${activityTotals.leads} new leads and ${activityTotals.bookings} booking requests.`}
              >
                <ul className="agd-legend">
                  <li>
                    <span className="agd-legend-swatch" style={{ background: "var(--ag-series-1)" }} />
                    New leads ({activityTotals.leads})
                  </li>
                  <li>
                    <span className="agd-legend-swatch" style={{ background: "var(--ag-series-2)" }} />
                    Booking requests ({activityTotals.bookings})
                  </li>
                </ul>
                <div className="agd-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activityData} margin={{ top: 6, right: 4, bottom: 0, left: -18 }} barGap={2}>
                      <CartesianGrid vertical={false} stroke="var(--ag-chart-grid)" />
                      <XAxis
                        dataKey="label"
                        tickLine={false}
                        axisLine={{ stroke: "var(--ag-chart-grid)" }}
                        tick={{ fill: "var(--ag-text-muted)", fontSize: 12.5 }}
                        minTickGap={18}
                        interval="preserveStartEnd"
                      />
                      <YAxis
                        allowDecimals={false}
                        tickLine={false}
                        axisLine={false}
                        tick={{ fill: "var(--ag-text-muted)", fontSize: 12.5 }}
                        width={46}
                      />
                      <Tooltip content={<ActivityTooltip />} cursor={{ fill: "var(--ag-hover)" }} />
                      <Bar
                        dataKey="leads"
                        name="New leads"
                        fill="var(--ag-series-1)"
                        radius={[4, 4, 0, 0]}
                        maxBarSize={22}
                      />
                      <Bar
                        dataKey="bookings"
                        name="Booking requests"
                        fill="var(--ag-series-2)"
                        radius={[4, 4, 0, 0]}
                        maxBarSize={22}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </figure>
            )}
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="agd-pipeline-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-pipeline-title" className="agency-card-title">
                Sales pipeline
              </h2>
              <p className="agency-card-desc">Current count at each stage.</p>
            </div>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <PanelSkeleton rows={7} />
            ) : summaryGap ? (
              <PaidDataUnavailable kind={summaryGap} subject="pipeline counts" />
            ) : (
              <ol className={`agd-funnel${isPaidWorkspace ? " pad-wrap-labels" : ""}`}>
                {pipelineStages.map((stage) => (
                  <li key={stage.label} className="agd-funnel-row" title={`${stage.label}: ${stage.value}`}>
                    <span className="agd-funnel-label">{stage.label}</span>
                    <span className="agd-funnel-track" aria-hidden="true">
                      <span
                        className="agd-funnel-fill"
                        style={{ width: `${(stage.value / pipelineMax) * 100}%` }}
                      />
                    </span>
                    <span className="agd-funnel-value">{stage.value}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </section>
      </div>

      {/* Property performance + commissions */}
      <div className="agd-grid-2">
        <section className="agency-card agd-panel" aria-labelledby="agd-inventory-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-inventory-title" className="agency-card-title">
                Property performance
              </h2>
              <p className="agency-card-desc">
                {summaryGap || propertiesGap ? (
                  "Shared inventory from connected companies."
                ) : (
                  <>
                    {connectionsActive} connected {connectionsActive === 1 ? "company" : "companies"}
                    {connectionsPending > 0 ? ` · ${connectionsPending} pending` : ""} ·{" "}
                    {properties.length} shared {properties.length === 1 ? "property" : "properties"}
                  </>
                )}
              </p>
            </div>
            <Link to="/agency/properties" className="agd-panel-link">
              Shared properties <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <PanelSkeleton rows={6} />
            ) : propertiesGap ? (
              <PaidDataUnavailable kind={propertiesGap} subject="shared properties" />
            ) : properties.length === 0 ? (
              <div className="agd-empty">
                <strong>No shared inventory yet</strong>
                <span>Connect with a company to see the properties it shares with your agency.</span>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
                <ul className="agd-funnel" aria-label="Shared inventory by status">
                  {inventoryByStatus.map((row) => (
                    <li key={row.status} className="agd-funnel-row" title={`${row.status}: ${row.count}`}>
                      <span className="agd-funnel-label">{row.status}</span>
                      <span className="agd-funnel-track" aria-hidden="true">
                        <span
                          className={`agd-funnel-fill ${isSharedPropertyAvailable(row.status) ? "is-available" : "is-muted"}`}
                          style={{ width: `${(row.count / properties.length) * 100}%` }}
                        />
                      </span>
                      <span className="agd-funnel-value">{row.count}</span>
                    </li>
                  ))}
                </ul>

                {propertyDemand.length > 0 && (
                  <div className="agd-table-scroll">
                    <table className="agd-table">
                      <caption className="ag-sr-only">Properties with the most booking requests</caption>
                      <thead>
                        <tr>
                          <th scope="col">Most requested</th>
                          <th scope="col" className="num">
                            Requests
                          </th>
                          <th scope="col">Latest status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {propertyDemand.map((row) => (
                          <tr key={row.id}>
                            <td>
                              <span className="agd-cell-primary">{row.name}</span>
                              {row.city && <span className="agd-cell-sub">{row.city}</span>}
                            </td>
                            <td className="num">{row.requests}</td>
                            <td>
                              <span
                                className={`agency-badge ${statusTone(resolveAgencyBookingDisplayStatus(row.latestStatus))}`}
                              >
                                {resolveAgencyBookingDisplayStatus(row.latestStatus)}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="agd-commission-title">
          <div className="agency-card-head">
            <div>
              <h2 id="agd-commission-title" className="agency-card-title">
                Commissions
              </h2>
              <p className="agency-card-desc">
                {commissionsGap ? (
                  "Commission ledger, separate from booking payments."
                ) : (
                  <>
                    {commissionsSummary?.total_entries ?? 0} ledger{" "}
                    {(commissionsSummary?.total_entries ?? 0) === 1 ? "entry" : "entries"} · separate from booking
                    payments.
                  </>
                )}
              </p>
            </div>
            <Link to="/agency/commissions" className="agd-panel-link">
              Ledger <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <PanelSkeleton rows={5} />
            ) : commissionsGap ? (
              <PaidDataUnavailable kind={commissionsGap} subject="commissions" />
            ) : (
              <>
                <div
                  className="agd-split-bar"
                  role="img"
                  aria-label={commissionSplit.rows
                    .map((row) => `${row.label}: ${formatInrCurrency(row.amount)}`)
                    .join(", ")}
                >
                  {commissionSplit.total > 0 &&
                    commissionSplit.rows
                      .filter((row) => row.amount > 0)
                      .map((row) => (
                        <span
                          key={row.key}
                          className={`agd-split-seg is-${row.key}`}
                          style={{ flexGrow: row.amount }}
                          title={`${row.label}: ${formatInrCurrency(row.amount)}`}
                        />
                      ))}
                </div>
                <ul className="agd-split-rows">
                  {commissionSplit.rows.map((row) => (
                    <li key={row.key} className="agd-split-row">
                      <span className={`agd-legend-swatch agd-split-seg is-${row.key}`} aria-hidden="true" />
                      <span>{row.label}</span>
                      <strong>{formatInrCurrency(row.amount)}</strong>
                    </li>
                  ))}
                </ul>

                {(commissionsSummary?.items?.length ?? 0) > 0 && (
                  <ul className="agd-list" style={{ marginTop: 16 }} aria-label="Latest commission entries">
                    {(commissionsSummary?.items || []).slice(0, 3).map((entry) => (
                      <li key={entry.id} className="agd-list-item">
                        <div className="agd-list-main">
                          <p className="agd-list-title">
                            #{entry.id.slice(0, 8).toUpperCase()} · {entry.transaction_type}
                          </p>
                          <p className="agd-list-desc">
                            Paid by {entry.payer}
                            {entry.payout_reference ? ` · UTR ${entry.payout_reference}` : ""}
                          </p>
                        </div>
                        <div className="agd-list-meta">
                          <strong>{formatInrCurrency(entry.net_payable)}</strong>
                          <span className={`agency-badge ${getCommissionBadgeToneClass(entry.status)}`}>
                            {mapCommissionStatusLabel(entry.status)}
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
        </section>
      </div>

    </div>
  );
}
