import { lazy, Suspense, useEffect, useState, useMemo, useCallback, useRef } from "react";
import { Link, useParams, useLocation, useNavigate } from "react-router-dom";
import {
  Briefcase,
  ChartColumn,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileCheck2,
  FileText,
  FolderKanban,
  Lock,
  PlayCircle,
  ReceiptText,
  RefreshCw,
  Timer,
  TrendingUp,
  TriangleAlert,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";

/* ─── Real Dynamic API Services ─── */
import { getSoftwareProjects } from "../../services/softwareProjectService";
import { getSoftwareRequirements } from "../../services/softwareRequirementService";
import { getSoftwareEstimates } from "../../services/softwareEstimateService";
import { getSoftwareContracts } from "../../services/softwareContractService";
import { getSoftwareSprints } from "../../services/softwareSprintService";
import { getAccounts } from "../../services/accountService";
import { getDeals } from "../../services/dealService";
import { getActivities } from "../../services/activityService";
import { getMyProfile } from "../../services/profileService";
import {
  clearSoftwareForbidden,
  extractBackendDetail,
} from "../../services/softwareRequestManager";
import {
  readDashboardList,
  startDashboardList,
  type DashboardListName,
  type SoftwareDashboardLists,
} from "../../services/softwareDashboardCache";

/* ─── Domain Types ─── */
import type { SoftwareProject } from "../../types/softwareProject";
import type { SoftwareRequirement } from "../../types/softwareRequirement";
import type { SoftwareEstimate } from "../../types/softwareEstimate";
import type { SoftwareContract } from "../../types/softwareContract";
import type { SoftwareSprint } from "../../types/softwareSprint";
import type { Account } from "../../types/account";
import type { Deal } from "../../types/deal";
import type { Activity } from "../../types/activity";

import "./SoftwareCompanyDashboard.css";

// Loaded after the page itself: the figures do not wait for the chart library
const StatusDonut = lazy(() => import("../../components/software-dashboard/StatusDonut"));
const RevenueTrendChart = lazy(() => import("../../components/software-dashboard/RevenueTrendChart"));

/* ─── Safe Array Extraction Helper ─── */
function safeExtractList<T = any>(val: any): T[] {
  if (Array.isArray(val)) return val;
  if (!val || typeof val !== "object") return [];
  if (Array.isArray(val.data)) return val.data;
  if (Array.isArray(val.items)) return val.items;
  if (Array.isArray(val.results)) return val.results;
  if (Array.isArray(val.records)) return val.records;
  if (Array.isArray(val.projects)) return val.projects;
  if (Array.isArray(val.requirements)) return val.requirements;
  if (Array.isArray(val.estimates)) return val.estimates;
  if (Array.isArray(val.contracts)) return val.contracts;
  if (Array.isArray(val.sprints)) return val.sprints;
  if (Array.isArray(val.accounts)) return val.accounts;
  if (Array.isArray(val.deals)) return val.deals;
  if (Array.isArray(val.activities)) return val.activities;
  return [];
}

type SectionError = { status?: number; message: string };
type SectionProblem = { forbidden: boolean; label: string };
interface SectionSetters<T> {
  list: (list: T) => void;
  loading: (loading: boolean) => void;
  forbidden: (message: string | null) => void;
  error: (error: SectionError | null) => void;
}

/* ─── Format Helpers ─── */
/** Coming back to the window refreshes the dashboard at most this often. */
const FOCUS_REFRESH_MIN_INTERVAL_MS = 60_000;

const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

const formatCurrencyINR = (val: number): string => {
  return INR.format(val);
};

const formatDateShort = (iso?: string | null): string => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
};

export default function SoftwareCompanyDashboard() {
  const { industry } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const currentIndustry = industry || "software-company";
  const basePath = `/${currentIndustry}`;

  /* ─── Interactive Chart Navigation Handlers ─── */
  const handleNavigateProjects = useCallback((status?: string) => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    navigate(`${basePath}/software-projects${query}`, {
      state: status ? { status } : undefined,
    });
  }, [navigate, basePath]);

  const handleNavigateRequirements = useCallback((status?: string) => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    navigate(`${basePath}/software-requirements${query}`, {
      state: status ? { status } : undefined,
    });
  }, [navigate, basePath]);

  const handleNavigateEstimates = useCallback((status?: string) => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    navigate(`${basePath}/software-estimates${query}`, {
      state: status ? { status } : undefined,
    });
  }, [navigate, basePath]);

  /* ─── User Profile Greeting ─── */
  const [profileName, setProfileName] = useState<string>(() => {
    try {
      const stored = sessionStorage.getItem("user") || localStorage.getItem("user");
      if (stored) {
        const u = JSON.parse(stored);
        const name = u.full_name || u.first_name || u.name;
        if (name && name !== "User") return name;
      }
    } catch {}
    return "";
  });

  /* ─── Domain Record States ─── */
  // Lists kept from the last visit are shown at once and refreshed in the background
  const [kept] = useState(() => ({
    projects: readDashboardList("projects"),
    requirements: readDashboardList("requirements"),
    estimates: readDashboardList("estimates"),
    contracts: readDashboardList("contracts"),
    sprints: readDashboardList("sprints"),
    accounts: readDashboardList("accounts"),
    deals: readDashboardList("deals"),
    activities: readDashboardList("activities"),
  }));

  const [projects, setProjects] = useState<SoftwareProject[]>(kept.projects ?? []);
  const [requirements, setRequirements] = useState<SoftwareRequirement[]>(kept.requirements ?? []);
  const [estimates, setEstimates] = useState<SoftwareEstimate[]>(kept.estimates ?? []);
  const [contracts, setContracts] = useState<SoftwareContract[]>(kept.contracts ?? []);
  const [sprints, setSprints] = useState<SoftwareSprint[]>(kept.sprints ?? []);

  // Granular Loading States
  const [projectsLoading, setProjectsLoading] = useState(!kept.projects);
  const [requirementsLoading, setRequirementsLoading] = useState(!kept.requirements);
  const [estimatesLoading, setEstimatesLoading] = useState(!kept.estimates);
  const [contractsLoading, setContractsLoading] = useState(!kept.contracts);
  const [sprintsLoading, setSprintsLoading] = useState(!kept.sprints);
  const [accountsLoading, setAccountsLoading] = useState(!kept.accounts);
  const [dealsLoading, setDealsLoading] = useState(!kept.deals);
  const [activitiesLoading, setActivitiesLoading] = useState(!kept.activities);

  // 403 Forbidden Access Restricted States
  const [projectsForbidden, setProjectsForbidden] = useState<string | null>(null);
  const [requirementsForbidden, setRequirementsForbidden] = useState<string | null>(null);
  const [estimatesForbidden, setEstimatesForbidden] = useState<string | null>(null);
  const [contractsForbidden, setContractsForbidden] = useState<string | null>(null);
  const [sprintsForbidden, setSprintsForbidden] = useState<string | null>(null);

  // Error States (status code + message)
  const [projectsError, setProjectsError] = useState<SectionError | null>(null);
  const [requirementsError, setRequirementsError] = useState<SectionError | null>(null);
  const [estimatesError, setEstimatesError] = useState<SectionError | null>(null);
  const [contractsError, setContractsError] = useState<SectionError | null>(null);
  const [sprintsError, setSprintsError] = useState<SectionError | null>(null);

  // Shared CRM entities
  const [accounts, setAccounts] = useState<Account[]>(kept.accounts ?? []);
  const [deals, setDeals] = useState<Deal[]>(kept.deals ?? []);
  const [activities, setActivities] = useState<Activity[]>(kept.activities ?? []);

  const [apiError, setApiError] = useState<string | null>(null);

  /* ─── Real Dynamic API Data Loader ─── */
  const lastLoadStartedAt = useRef(0);
  const latestLoad = useRef(0);
  const latestRequest = useRef<Partial<Record<DashboardListName, number>>>({});

  /**
   * Loads one software list and shows it as soon as it arrives, without waiting for the others.
   * A newer request for the same list wins. Returns what the notice banner should mention.
   */
  const loadSoftwareList = useCallback(
    async <K extends DashboardListName>(
      name: K,
      label: string,
      request: () => Promise<unknown>,
      show: SectionSetters<SoftwareDashboardLists[K]>
    ): Promise<SectionProblem | null> => {
      const turn = (latestRequest.current[name] ?? 0) + 1;
      latestRequest.current[name] = turn;
      const keep = startDashboardList(name);

      try {
        const list = safeExtractList(await request()) as SoftwareDashboardLists[K];
        if (latestRequest.current[name] !== turn) return null;
        keep.save(list);
        show.list(list);
        show.forbidden(null);
        show.error(null);
        show.loading(false);
        return null;
      } catch (err: any) {
        if (latestRequest.current[name] !== turn) return null;
        const status: number | undefined = err?.response?.status;
        const detail = extractBackendDetail(err) || `Failed to load software ${name}`;
        show.loading(false);
        if (status === 403 || err?.isCachedForbidden) {
          keep.forget();
          show.list([] as unknown as SoftwareDashboardLists[K]);
          show.forbidden(detail);
          show.error({ status: 403, message: detail });
          return { forbidden: true, label };
        }
        show.forbidden(null);
        show.error({ status: status || 500, message: detail });
        return { forbidden: false, label: status === 404 ? `${label} (404)` : label };
      }
    },
    []
  );

  /** Same for the shared CRM lists, which show no per-card error state. */
  const loadSharedList = useCallback(
    async <K extends DashboardListName>(
      name: K,
      request: () => Promise<unknown>,
      setList: (list: SoftwareDashboardLists[K]) => void,
      setLoading: (loading: boolean) => void
    ) => {
      const turn = (latestRequest.current[name] ?? 0) + 1;
      latestRequest.current[name] = turn;
      const keep = startDashboardList(name);

      try {
        const list = safeExtractList(await request()) as SoftwareDashboardLists[K];
        if (latestRequest.current[name] !== turn) return;
        keep.save(list);
        setList(list);
      } catch (err: any) {
        if (latestRequest.current[name] !== turn) return;
        // Figures already on screen stay after a passing failure, but not after access is refused
        if (err?.response?.status === 403) {
          keep.forget();
          setList([] as unknown as SoftwareDashboardLists[K]);
        }
      }
      setLoading(false);
    },
    []
  );

  const loadProjects = useCallback(
    (forceRetry: boolean) =>
      loadSoftwareList("projects", "Projects", () => getSoftwareProjects(undefined, { forceRetry }), {
        list: setProjects,
        loading: setProjectsLoading,
        forbidden: setProjectsForbidden,
        error: setProjectsError,
      }),
    [loadSoftwareList]
  );

  const loadRequirements = useCallback(
    (forceRetry: boolean) =>
      loadSoftwareList("requirements", "Requirements", () => getSoftwareRequirements(undefined, { forceRetry }), {
        list: setRequirements,
        loading: setRequirementsLoading,
        forbidden: setRequirementsForbidden,
        error: setRequirementsError,
      }),
    [loadSoftwareList]
  );

  const loadEstimates = useCallback(
    (forceRetry: boolean) =>
      loadSoftwareList("estimates", "Estimates", () => getSoftwareEstimates(undefined, { forceRetry }), {
        list: setEstimates,
        loading: setEstimatesLoading,
        forbidden: setEstimatesForbidden,
        error: setEstimatesError,
      }),
    [loadSoftwareList]
  );

  const loadContracts = useCallback(
    (forceRetry: boolean) =>
      loadSoftwareList("contracts", "Contracts", () => getSoftwareContracts(undefined, { forceRetry }), {
        list: setContracts,
        loading: setContractsLoading,
        forbidden: setContractsForbidden,
        error: setContractsError,
      }),
    [loadSoftwareList]
  );

  const loadSprints = useCallback(
    (forceRetry: boolean) =>
      loadSoftwareList("sprints", "Sprints", () => getSoftwareSprints(undefined, { forceRetry }), {
        list: setSprints,
        loading: setSprintsLoading,
        forbidden: setSprintsForbidden,
        error: setSprintsError,
      }),
    [loadSoftwareList]
  );

  const loadAllData = useCallback(async (forceRetry = true, silent = false) => {
    lastLoadStartedAt.current = Date.now();
    latestLoad.current += 1;
    const thisLoad = latestLoad.current;

    // A silent refresh keeps the figures on screen while new data loads
    if (!silent) {
      setApiError(null);
      setProjectsLoading(true);
      setRequirementsLoading(true);
      setEstimatesLoading(true);
      setContractsLoading(true);
      setSprintsLoading(true);
      setAccountsLoading(true);
      setDealsLoading(true);
      setActivitiesLoading(true);
    }

    if (forceRetry) {
      clearSoftwareForbidden();
    }

    // The software lists are requested first so the large CRM lists do not queue ahead of them
    const software = Promise.all([
      loadProjects(forceRetry),
      loadRequirements(forceRetry),
      loadEstimates(forceRetry),
      loadContracts(forceRetry),
      loadSprints(forceRetry),
    ]);
    void loadSharedList("accounts", getAccounts, setAccounts, setAccountsLoading);
    void loadSharedList("deals", getDeals, setDeals, setDealsLoading);
    void loadSharedList("activities", getActivities, setActivities, setActivitiesLoading);

    // Profile Greeting
    void getMyProfile()
      .then((profile: any) => {
        const name = profile?.full_name || profile?.first_name || profile?.name;
        if (name && name !== "User") setProfileName(name);
      })
      .catch(() => {
        // The greeting keeps the name already stored for this session
      });

    const problems = (await software).filter((p): p is SectionProblem => p !== null);
    if (latestLoad.current !== thisLoad) return;

    const forbiddenModules = problems.filter((p) => p.forbidden).map((p) => p.label);
    const errorModules = problems.filter((p) => !p.forbidden).map((p) => p.label);
    if (forbiddenModules.length > 0) {
      setApiError(
        `Notice: Software module access is restricted for your tenant or role (${forbiddenModules.join(", ")}). Other CRM features remain fully functional.`
      );
    } else if (errorModules.length > 0) {
      setApiError(
        `Notice: Could not load data for ${errorModules.join(", ")}. Click 'Retry All' to fetch fresh records.`
      );
    } else {
      setApiError(null);
    }
  }, [loadProjects, loadRequirements, loadEstimates, loadContracts, loadSprints, loadSharedList]);

  /* ─── Mount & Navigation Effect ─── */
  useEffect(() => {
    // Lists with nothing kept start in the loading state; the rest stay visible while refreshing
    void loadAllData(true, true);
  }, [loadAllData, location.key]);

  /* ─── Listen for Real-Time Mutations in Other Modules ─── */
  useEffect(() => {
    const handleDataChanged = () => {
      void loadAllData(true);
    };
    window.addEventListener("scuilone:software_data_changed", handleDataChanged);
    return () => {
      window.removeEventListener("scuilone:software_data_changed", handleDataChanged);
    };
  }, [loadAllData]);

  /* ─── Window Focus Listener (e.g. after tab switch) ─── */
  useEffect(() => {
    const handleFocus = () => {
      // Returning to the window refreshes quietly, and at most once a minute
      if (Date.now() - lastLoadStartedAt.current < FOCUS_REFRESH_MIN_INTERVAL_MS) return;
      void loadAllData(false, true);
    };
    window.addEventListener("focus", handleFocus);
    return () => {
      window.removeEventListener("focus", handleFocus);
    };
  }, [loadAllData]);

  /* ─── Individual Section Retries ─── */
  const retryProjects = useCallback(() => {
    setProjectsLoading(true);
    clearSoftwareForbidden("software_projects");
    void loadProjects(true);
  }, [loadProjects]);

  const retryRequirements = useCallback(() => {
    setRequirementsLoading(true);
    clearSoftwareForbidden("software_requirements");
    void loadRequirements(true);
  }, [loadRequirements]);

  const retryEstimates = useCallback(() => {
    setEstimatesLoading(true);
    clearSoftwareForbidden("software_estimates");
    void loadEstimates(true);
  }, [loadEstimates]);

  const retryContracts = useCallback(() => {
    setContractsLoading(true);
    clearSoftwareForbidden("software_contracts");
    void loadContracts(true);
  }, [loadContracts]);

  const retrySprints = useCallback(() => {
    setSprintsLoading(true);
    clearSoftwareForbidden("software_sprints");
    void loadSprints(true);
  }, [loadSprints]);

  /* ─── Metric Calculations Derived Strictly from Actual Saved Records ─── */
  const totalProjectsCount = projects.length;
  const activeProjectsCount = projects.filter((p) => {
    const s = String(p.status || "").trim().toLowerCase();
    return s === "active" || s === "in progress";
  }).length;
  const requirementsCount = requirements.length;
  const estimatesCount = estimates.length;
  const contractsCount = contracts.length;
  const sprintsCount = sprints.length;

  const activeClientsCount = accounts.filter(
    (a) => !a.status || a.status.toLowerCase() === "active"
  ).length;

  const openDealsCount = deals.filter((d) => {
    const s = String(d.stage || "").toLowerCase();
    return !s.includes("won") && !s.includes("lost");
  }).length;

  const wonDealsCount = deals.filter((d) =>
    String(d.stage || "").toLowerCase().includes("won")
  ).length;

  const wonRevenueNumber = useMemo(() => {
    return deals
      .filter((d) => String(d.stage || "").toLowerCase().includes("won"))
      .reduce((acc, d) => acc + (Number(d.amount) || 0), 0);
  }, [deals]);

  const wonRevenueTotal = formatCurrencyINR(wonRevenueNumber);

  const approvedRequirementsCount = requirements.filter(
    (r) => String(r.status || "").toLowerCase() === "approved"
  ).length;

  const acceptedEstimatesCount = estimates.filter(
    (e) => String(e.status || "").toLowerCase() === "accepted"
  ).length;

  const activeContractsCount = contracts.filter((c) => {
    const s = String(c.status || "").toLowerCase();
    return s === "active" || s === "signed";
  }).length;

  const activeSprintsCount = sprints.filter(
    (s) => String(s.status || "").toLowerCase() === "active"
  ).length;

  const [revenueMonths, setRevenueMonths] = useState<6 | 12>(6);

  const revenueTrendData = useMemo(() => {
    const now = new Date();
    const buckets: { year: number; month: number; label: string; amount: number; dealsCount: number }[] = [];
    for (let i = revenueMonths - 1; i >= 0; i -= 1) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      buckets.push({
        year: d.getFullYear(),
        month: d.getMonth(),
        label: d.toLocaleDateString("en-US", { month: "short" }),
        amount: 0,
        dealsCount: 0,
      });
    }

    deals.forEach((d) => {
      if (!String(d.stage || "").toLowerCase().includes("won")) return;
      const rawDate = d.closed_at || d.expected_close_date || d.updated_at || d.created_at;
      if (!rawDate) return;
      const dt = new Date(rawDate);
      if (Number.isNaN(dt.getTime())) return;
      const bucket = buckets.find(
        (b) => b.year === dt.getFullYear() && b.month === dt.getMonth()
      );
      if (bucket) {
        bucket.amount += Number(d.amount) || 0;
        bucket.dealsCount += 1;
      }
    });

    return buckets.map(({ label, amount, dealsCount }) => ({ label, amount, dealsCount }));
  }, [deals, revenueMonths]);

  const periodRevenueNumber = useMemo(
    () => revenueTrendData.reduce((sum, pt) => sum + pt.amount, 0),
    [revenueTrendData]
  );

  const periodWonDealsCount = useMemo(
    () => revenueTrendData.reduce((sum, pt) => sum + pt.dealsCount, 0),
    [revenueTrendData]
  );

  const pendingActivitiesCount = activities.filter((a) => {
    const st = String(a.status || "").toLowerCase();
    return st === "pending" || st === "in progress" || st === "scheduled";
  }).length;

  const completedActivitiesCount = activities.filter((a) => {
    return String(a.status || "").toLowerCase() === "completed";
  }).length;

  const overdueActivitiesCount = activities.filter((a) => {
    const isCompleted = String(a.status || "").toLowerCase() === "completed";
    return !isCompleted && a.due_date && new Date(a.due_date) < new Date();
  }).length;

  /* ─── Donut Chart Distributions (Calculated Strictly from Live Data) ─── */
  const projectStatusData = useMemo(() => {
    const counts: Record<string, number> = {
      Active: 0,
      Planned: 0,
      "On Hold": 0,
      Completed: 0,
      Cancelled: 0,
    };
    projects.forEach((p) => {
      const raw = (p.status || "Planned").trim();
      const matched = Object.keys(counts).find(
        (k) => k.toLowerCase() === raw.toLowerCase()
      ) || "Planned";
      counts[matched] = (counts[matched] ?? 0) + 1;
    });

    const total = projects.length;
    const colorMap: Record<string, string> = {
      Active: "#6366f1",
      Planned: "#94a3b8",
      "On Hold": "#f59e0b",
      Completed: "#10b981",
      Cancelled: "#ef4444",
    };

    return ["Active", "Planned", "On Hold", "Completed", "Cancelled"].map((name) => {
      const count = counts[name] ?? 0;
      return {
        name,
        count,
        color: colorMap[name] || "#64748b",
        pct: total > 0 ? ((count / total) * 100).toFixed(1) : "0.0",
      };
    });
  }, [projects]);

  const requirementsStatusData = useMemo(() => {
    const counts: Record<string, number> = {
      New: 0,
      Discovery: 0,
      Estimating: 0,
      Proposal: 0,
      Approved: 0,
      "On Hold": 0,
      Rejected: 0,
      Converted: 0,
      Closed: 0,
    };
    requirements.forEach((r) => {
      const raw = (r.status || "New").trim();
      const matched = Object.keys(counts).find(
        (k) => k.toLowerCase() === raw.toLowerCase()
      );
      if (matched) {
        counts[matched] = (counts[matched] ?? 0) + 1;
      } else {
        counts["New"] = (counts["New"] ?? 0) + 1;
      }
    });

    const total = requirements.length;
    const colorMap: Record<string, string> = {
      New: "#94a3b8",
      Discovery: "#38bdf8",
      Estimating: "#3b82f6",
      Proposal: "#6366f1",
      Approved: "#10b981",
      "On Hold": "#f59e0b",
      Rejected: "#ef4444",
      Converted: "#0d9488",
      Closed: "#64748b",
    };

    const coreKeys = ["New", "Discovery", "Estimating", "Proposal", "Approved"];
    const otherActiveKeys = ["On Hold", "Rejected", "Converted", "Closed"].filter(
      (k) => (counts[k] ?? 0) > 0
    );
    const displayedKeys = [...coreKeys, ...otherActiveKeys];

    return displayedKeys.map((name) => {
      const count = counts[name] ?? 0;
      return {
        name,
        count,
        color: colorMap[name] || "#64748b",
        pct: total > 0 ? ((count / total) * 100).toFixed(1) : "0.0",
      };
    });
  }, [requirements]);

  const estimatesStatusData = useMemo(() => {
    const counts: Record<string, number> = {
      Draft: 0,
      Sent: 0,
      Accepted: 0,
      Rejected: 0,
      Expired: 0,
      Withdrawn: 0,
    };
    estimates.forEach((e) => {
      const raw = (e.status || "Draft").trim();
      const matched = Object.keys(counts).find(
        (k) => k.toLowerCase() === raw.toLowerCase()
      );
      if (matched) {
        counts[matched] = (counts[matched] ?? 0) + 1;
      } else {
        counts["Draft"] = (counts["Draft"] ?? 0) + 1;
      }
    });

    const total = estimates.length;
    const colorMap: Record<string, string> = {
      Draft: "#94a3b8",
      Sent: "#3b82f6",
      Accepted: "#10b981",
      Rejected: "#ef4444",
      Expired: "#f59e0b",
      Withdrawn: "#64748b",
    };

    const statusKeys =
      (counts.Withdrawn ?? 0) > 0
        ? ["Draft", "Sent", "Accepted", "Rejected", "Expired", "Withdrawn"]
        : ["Draft", "Sent", "Accepted", "Rejected", "Expired"];

    return statusKeys.map((name) => {
      const count = counts[name] ?? 0;
      return {
        name,
        count,
        color: colorMap[name] || "#06b6d4",
        pct: total > 0 ? ((count / total) * 100).toFixed(1) : "0.0",
      };
    });
  }, [estimates]);

  const upcomingTasks = useMemo(() => {
    return activities
      .filter((a) => {
        const st = String(a.status || "").toLowerCase();
        return st !== "completed" && st !== "cancelled";
      })
      .sort((a, b) => {
        const aTime = a.due_date ? new Date(a.due_date).getTime() : Number.POSITIVE_INFINITY;
        const bTime = b.due_date ? new Date(b.due_date).getTime() : Number.POSITIVE_INFINITY;
        if (aTime !== bTime) return aTime - bTime;
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      })
      .slice(0, 4);
  }, [activities]);

  const salesFollowupsData = useMemo(
    () => [
      { name: "Active Clients", count: activeClientsCount, color: "#3b82f6", to: `${basePath}/accounts` },
      { name: "Open Opportunities", count: openDealsCount, color: "#10b981", to: `${basePath}/deals` },
      { name: "Won Deals", count: wonDealsCount, color: "#8b5cf6", to: `${basePath}/deals` },
      { name: "Pending Tasks", count: pendingActivitiesCount, color: "#f59e0b", to: `${basePath}/activities` },
    ],
    [activeClientsCount, openDealsCount, wonDealsCount, pendingActivitiesCount, basePath]
  );

  const formatDueChip = (iso?: string | null): string => {
    if (!iso) return "No due date";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "—";
    const now = new Date();
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    const tomorrowDate = new Date(now);
    tomorrowDate.setDate(now.getDate() + 1);
    const isTomorrow =
      d.getFullYear() === tomorrowDate.getFullYear() &&
      d.getMonth() === tomorrowDate.getMonth() &&
      d.getDate() === tomorrowDate.getDate();
    const timePart = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
    if (sameDay) return `Today, ${timePart}`;
    if (isTomorrow) return `Tomorrow, ${timePart}`;
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  };

  /* ─── Recent Items (Real Database Records Only) ─── */
  const recentProjects = useMemo(() => {
    return projects.slice(0, 4);
  }, [projects]);

  const recentRequirements = useMemo(() => {
    return requirements.slice(0, 4);
  }, [requirements]);

  const recentEstimates = useMemo(() => {
    return estimates.slice(0, 5);
  }, [estimates]);

  /* ─── Client / Requirement Resolvers ─── */
  const accountMap = useMemo(() => new Map(accounts.map((a) => [a.id, a.name])), [accounts]);
  const dealMap = useMemo(() => new Map(deals.map((d) => [d.id, d.name])), [deals]);
  const contractMap = useMemo(() => new Map(contracts.map((c) => [c.id, c])), [contracts]);
  const reqMap = useMemo(() => new Map(requirements.map((r) => [r.id, r.title])), [requirements]);

  const getClientNameForProject = (p: SoftwareProject) => {
    if (p.notes && p.notes.includes("Client: ")) {
      return p.notes.replace("Client: ", "");
    }
    if (p.software_contract_id && contractMap.has(p.software_contract_id)) {
      const cont = contractMap.get(p.software_contract_id);
      if (cont?.account_id && accountMap.has(cont.account_id)) {
        return accountMap.get(cont.account_id) || "—";
      }
      if (cont?.deal_id && dealMap.has(cont.deal_id)) {
        return dealMap.get(cont.deal_id) || "—";
      }
    }
    if (p.deal_id && dealMap.has(p.deal_id)) {
      return dealMap.get(p.deal_id) || "—";
    }
    return "Direct / Internal";
  };

  const getClientNameForRequirement = (r: SoftwareRequirement) => {
    if (r.notes && r.notes.includes("Client: ")) {
      return r.notes.replace("Client: ", "");
    }
    if (r.account_id && accountMap.has(r.account_id)) return accountMap.get(r.account_id) || "—";
    if (r.deal_id && dealMap.has(r.deal_id)) return dealMap.get(r.deal_id) || "—";
    return "Direct / Internal";
  };

  const getRequirementTitleForEstimate = (est: SoftwareEstimate) => {
    if (est.software_requirement_id && reqMap.has(est.software_requirement_id)) {
      return reqMap.get(est.software_requirement_id) || est.title || "—";
    }
    return est.title || "—";
  };

  const currentDateStr = useMemo(() => {
    return new Date().toLocaleDateString("en-US", {
      weekday: "long",
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  }, []);

  const { theme } = useTheme();
  const isDark = theme === "dark";

  const projectDotColors = ["#00b4d8", "#f43f5e", "#eab308", "#10b981", "#ef4444"];

  // Ring colour for zero datasets (theme-aware)
  const emptyPlaceholderColor = isDark ? "rgba(255, 255, 255, 0.08)" : "#e2e8f0";
  /* ─── Robust KPI Value Renderer ─── */
  const renderKpiValue = (
    loadingState: boolean,
    forbiddenState: string | null,
    errorState: { status?: number; message: string } | null,
    value: number
  ) => {
    if (loadingState) {
      return <span className="sw-kpi-loading">...</span>;
    }
    if (forbiddenState) {
      return (
        <span className="sw-kpi-restricted" title={forbiddenState}>
          <Lock size={14} aria-hidden="true" /> Restricted
        </span>
      );
    }
    if (errorState) {
      return (
        <span className="sw-kpi-error" title={errorState.message}>
          <TriangleAlert size={14} aria-hidden="true" /> {errorState.status ? `Error (${errorState.status})` : "Error"}
        </span>
      );
    }
    return value;
  };

  const renderMiniBars = (heights: number[], gradId: string, startColor: string, endColor: string) => (
    <svg className="sw-kpi-minibars" viewBox="0 0 60 32" aria-hidden="true">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={startColor} stopOpacity="0.95" />
          <stop offset="100%" stopColor={endColor} stopOpacity="0.3" />
        </linearGradient>
      </defs>
      {heights.map((h, i) => (
        <rect
          key={i}
          x={i * 10 + 1}
          y={32 - h}
          width="6"
          height={h}
          rx="2.5"
          fill={`url(#${gradId})`}
        />
      ))}
    </svg>
  );

  return (
    <div className={`sw-dashboard-container ${theme}`}>
      {/* ─── Hero Welcome Banner ─── */}
      <section className="sw-hero-banner" aria-label="Workspace welcome header">
        <div className="sw-hero-skyline" aria-hidden="true">
          <svg viewBox="0 0 420 110" preserveAspectRatio="none">
            <path
              d="M0 110 V76 H22 V52 H44 V76 H60 V36 H88 V76 H104 V60 H126 V76 H148 V26 H178 V76 H196 V48 H222 V76 H244 V18 H274 V76 H292 V42 H318 V76 H338 V58 H360 V76 H382 V30 H406 V76 H420 V110 Z"
              fill="currentColor"
            />
          </svg>
        </div>

        <div className="sw-hero-left">
          <div className="sw-hero-icon-badge" aria-hidden="true">
            <TrendingUp size={24} />
          </div>
          <div className="sw-header-title-box">
            <h1 className="sw-welcome-title">
              {profileName ? `Welcome back, ${profileName}!` : "Welcome back!"}
            </h1>
            <p className="sw-welcome-subtitle">
              Here's an overview of your software business today.
            </p>
          </div>
        </div>

        <div className="sw-header-actions">
          <button
            type="button"
            className="sw-date-filter-btn sw-hero-pill"
            onClick={() => void loadAllData(true)}
            title="Refresh all software data from server"
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh</span>
          </button>
          <Link
            to={`${basePath}/software-time-tracking`}
            className="sw-date-filter-btn sw-hero-pill"
          >
            <Timer size={14} aria-hidden="true" />
            <span>Time Tracking</span>
          </Link>
          <Link
            to={`${basePath}/software-invoices`}
            className="sw-date-filter-btn sw-hero-pill"
          >
            <ReceiptText size={14} aria-hidden="true" />
            <span>Invoices & Billing</span>
          </Link>
          <Link
            to={`${basePath}/software-delivery-reports`}
            className="sw-date-filter-btn sw-hero-pill"
          >
            <ChartColumn size={14} aria-hidden="true" />
            <span>Delivery Reports</span>
          </Link>
          <button type="button" className="sw-date-filter-btn sw-hero-date-pill" title="Current session date">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="sw-btn-icon"
            >
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
            <span>{currentDateStr}</span>
          </button>
        </div>
      </section>

      {/* ─── API Notification / Error Banner ─── */}
      {apiError && (
        <div className="sw-alert-banner sw-alert-warning">
          <span>{apiError}</span>
          <button
            type="button"
            className="sw-date-filter-btn"
            style={{ padding: "4px 10px", fontSize: "0.76rem" }}
            onClick={() => void loadAllData(true)}
          >
            Retry All
          </button>
        </div>
      )}

      {/* ─── Row 1: Software Delivery KPI Cards ─── */}
      <div className="sw-kpi-grid sw-kpi-grid-featured">
        {/* Total Projects */}
        <div className="sw-kpi-card sw-kpi-tone-blue">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-blue" aria-hidden="true">
              <Briefcase size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Total Projects</div>
              <div className="sw-kpi-value">
                {renderKpiValue(projectsLoading, projectsForbidden, projectsError, totalProjectsCount)}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-blue">{activeProjectsCount} active now</span>
            {renderMiniBars([12, 18, 15, 22, 26, 30], "swKpiBarsBlue", "#38bdf8", "#2563eb")}
          </div>
          <Link to={`${basePath}/software-projects`} className="sw-kpi-link" aria-label="View Total Projects" />
        </div>

        {/* Active Projects */}
        <div className="sw-kpi-card sw-kpi-tone-purple">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-purple" aria-hidden="true">
              <PlayCircle size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Active Projects</div>
              <div className="sw-kpi-value">
                {renderKpiValue(projectsLoading, projectsForbidden, projectsError, activeProjectsCount)}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-purple">
              {totalProjectsCount > 0 ? Math.round((activeProjectsCount / totalProjectsCount) * 100) : 0}% of total
            </span>
            {renderMiniBars([10, 14, 19, 17, 24, 28], "swKpiBarsPurple", "#a78bfa", "#6366f1")}
          </div>
          <Link to={`${basePath}/software-projects?status=Active`} className="sw-kpi-link" aria-label="View Active Projects" />
        </div>

        {/* Requirements */}
        <div className="sw-kpi-card sw-kpi-tone-emerald">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-emerald" aria-hidden="true">
              <FileText size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Requirements</div>
              <div className="sw-kpi-value">
                {renderKpiValue(
                  requirementsLoading,
                  requirementsForbidden,
                  requirementsError,
                  requirementsCount
                )}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-emerald">{approvedRequirementsCount} approved</span>
            {renderMiniBars([14, 16, 21, 18, 25, 29], "swKpiBarsEmerald", "#34d399", "#059669")}
          </div>
          <Link to={`${basePath}/software-requirements`} className="sw-kpi-link" aria-label="View Requirements" />
        </div>

        {/* Estimates */}
        <div className="sw-kpi-card sw-kpi-tone-amber">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-amber" aria-hidden="true">
              <ClipboardList size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Estimates</div>
              <div className="sw-kpi-value">
                {renderKpiValue(estimatesLoading, estimatesForbidden, estimatesError, estimatesCount)}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-amber">{acceptedEstimatesCount} accepted</span>
            {renderMiniBars([11, 16, 14, 21, 24, 29], "swKpiBarsAmber", "#fbbf24", "#d97706")}
          </div>
          <Link to={`${basePath}/software-estimates`} className="sw-kpi-link" aria-label="View Estimates" />
        </div>

        {/* Contracts */}
        <div className="sw-kpi-card sw-kpi-tone-cyan">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-cyan" aria-hidden="true">
              <FileCheck2 size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Contracts</div>
              <div className="sw-kpi-value">
                {renderKpiValue(contractsLoading, contractsForbidden, contractsError, contractsCount)}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-cyan">{activeContractsCount} active/signed</span>
            {renderMiniBars([13, 15, 19, 23, 21, 28], "swKpiBarsCyan", "#22d3ee", "#0284c7")}
          </div>
          {(contractsForbidden || contractsError) && (
            <button
              type="button"
              className="sw-btn-retry-inline"
              style={{ fontSize: "0.7rem", padding: "2px 6px" }}
              onClick={retryContracts}
              title="Retry loading contracts"
            >
              Retry
            </button>
          )}
          <Link to={`${basePath}/software-contracts`} className="sw-kpi-link" aria-label="View Contracts" />
        </div>

        {/* Sprints */}
        <div className="sw-kpi-card sw-kpi-tone-rose">
          <div className="sw-kpi-top">
            <div className="sw-kpi-icon-circle tone-rose" aria-hidden="true">
              <FolderKanban size={18} />
            </div>
            <div className="sw-kpi-meta">
              <div className="sw-kpi-label">Sprints</div>
              <div className="sw-kpi-value">
                {renderKpiValue(sprintsLoading, sprintsForbidden, sprintsError, sprintsCount)}
              </div>
            </div>
          </div>
          <div className="sw-kpi-bottom">
            <span className="sw-kpi-submetric tone-rose">{activeSprintsCount} in sprint</span>
            {renderMiniBars([9, 15, 18, 16, 22, 27], "swKpiBarsRose", "#fb7185", "#e11d48")}
          </div>
          {(sprintsForbidden || sprintsError) && (
            <button
              type="button"
              className="sw-btn-retry-inline"
              style={{ fontSize: "0.7rem", padding: "2px 6px" }}
              onClick={retrySprints}
              title="Retry loading sprints"
            >
              Retry
            </button>
          )}
          <Link to={`${basePath}/software-sprints`} className="sw-kpi-link" aria-label="View Sprints" />
        </div>
      </div>

      {/* ─── Row 2: Signature 3-Card Insights Row ─── */}
      <div className="sw-charts-grid">
        {/* Card 1: Sales & Follow-ups */}
        <div className="sw-chart-card">
          <div className="sw-chart-card-header">
            <div className="sw-card-title-with-icon">
              <ChartColumn size={16} className="sw-card-title-icon tone-blue" aria-hidden="true" />
              <h2 className="sw-chart-title">Sales &amp; Follow-ups</h2>
            </div>
            <Link to={`${basePath}/deals`} className="sw-view-all-link">
              View Details &rarr;
            </Link>
          </div>
          <div className="sw-donut-container">
            <div className="sw-donut-wrapper">
              <Suspense fallback={<div style={{ height: 170 }} />}>
                <StatusDonut
                  data={salesFollowupsData}
                  noun="Records"
                  emptyColor={emptyPlaceholderColor}
                  onSelect={(name) => {
                    const target = salesFollowupsData.find((x) => x.name === name);
                    navigate(target?.to || `${basePath}/deals`);
                  }}
                />
              </Suspense>
              <div
                className="sw-donut-center-label is-interactive"
                role="button"
                tabIndex={0}
                onClick={() => navigate(`${basePath}/accounts`)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    navigate(`${basePath}/accounts`);
                  }
                }}
                title="View Active Clients"
              >
                <div className="sw-donut-center-num">
                  {accountsLoading ? "..." : activeClientsCount}
                </div>
                <div className="sw-donut-center-text">Active Clients</div>
              </div>
            </div>
            <div className="sw-donut-legend">
              {salesFollowupsData.map((item) => (
                <div
                  key={item.name}
                  className="sw-legend-item is-interactive"
                  role="button"
                  tabIndex={0}
                  onClick={() => navigate(item.to)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      navigate(item.to);
                    }
                  }}
                >
                  <div className="sw-legend-left">
                    <span className="sw-legend-dot" style={{ backgroundColor: item.color }} />
                    <span className="sw-legend-name">{item.name}</span>
                  </div>
                  <div className="sw-legend-right">{item.count}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Card 2: Revenue Trend */}
        <div className="sw-chart-card sw-revenue-card">
          <div className="sw-chart-card-header">
            <div className="sw-card-title-with-icon">
              <TrendingUp size={16} className="sw-card-title-icon tone-cyan" aria-hidden="true" />
              <h2 className="sw-chart-title">Revenue Trend</h2>
            </div>
            <select
              aria-label="Revenue trend timeframe"
              className="sw-period-select"
              value={revenueMonths}
              onChange={(e) => setRevenueMonths(Number(e.target.value) as 6 | 12)}
            >
              <option value={6}>Last 6 Months</option>
              <option value={12}>Last 12 Months</option>
            </select>
          </div>
          <div className="sw-revenue-summary">
            <div className="sw-revenue-amount">
              {dealsLoading ? "..." : wonRevenueTotal}
            </div>
            <div className="sw-revenue-meta">
              <span className="sw-revenue-positive">
                {periodWonDealsCount} won in {revenueMonths}m ({formatCurrencyINR(periodRevenueNumber)})
              </span>
              <span className="sw-revenue-sep">&bull;</span>
              <span>{openDealsCount} open deals</span>
            </div>
          </div>
          <div className="sw-revenue-chart-wrap">
            <Suspense fallback={<div style={{ height: 155 }} />}>
              <RevenueTrendChart data={revenueTrendData} isDark={isDark} />
            </Suspense>
          </div>
        </div>

        {/* Card 3: Projects by Status */}
        <div className="sw-chart-card">
          <div className="sw-chart-card-header">
            <div className="sw-card-title-with-icon">
              <FolderKanban size={16} className="sw-card-title-icon tone-purple" aria-hidden="true" />
              <h2 className="sw-chart-title">Projects by Status</h2>
            </div>
            <button
              type="button"
              className="sw-select-filter is-interactive"
              onClick={() => handleNavigateProjects()}
              title="View All Projects"
              aria-label="View All Projects"
            >
              <span>View All &rarr;</span>
            </button>
          </div>
          {projectsForbidden ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><Lock size={22} /></span>
              <h3 className="sw-restricted-title">Projects Access Restricted</h3>
              <p className="sw-restricted-detail">{projectsForbidden}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryProjects}
              >
                Retry Projects
              </button>
            </div>
          ) : projectsError ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><TriangleAlert size={22} /></span>
              <h3 className="sw-restricted-title">
                {projectsError.status === 404
                  ? "Projects Endpoint Unavailable (404)"
                  : "Failed to Load Projects"}
              </h3>
              <p className="sw-restricted-detail">{projectsError.message}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryProjects}
              >
                Retry Projects
              </button>
            </div>
          ) : (
            <div className="sw-donut-container">
              <div className="sw-donut-wrapper">
                <Suspense fallback={<div style={{ height: 170 }} />}>
                  <StatusDonut
                    data={projectStatusData}
                    noun="Projects"
                    emptyColor={emptyPlaceholderColor}
                    onSelect={handleNavigateProjects}
                  />
                </Suspense>
                <div
                  className="sw-donut-center-label is-interactive"
                  role="button"
                  tabIndex={0}
                  onClick={() => handleNavigateProjects()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      handleNavigateProjects();
                    }
                  }}
                  title="View All Projects"
                  aria-label={`View All Projects (${totalProjectsCount} total)`}
                >
                  <div className="sw-donut-center-num">
                    {projectsLoading ? "..." : totalProjectsCount}
                  </div>
                  <div className="sw-donut-center-text">Projects</div>
                </div>
              </div>
              <div className="sw-donut-legend">
                {projectStatusData.map((item) => (
                  <div
                    key={item.name}
                    className="sw-legend-item is-interactive"
                    role="button"
                    tabIndex={0}
                    onClick={() => handleNavigateProjects(item.name)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleNavigateProjects(item.name);
                      }
                    }}
                    title={`View ${item.name} Projects`}
                    aria-label={`Filter by ${item.name} Projects (${item.count} items)`}
                  >
                    <div className="sw-legend-left">
                      <span className="sw-legend-dot" style={{ backgroundColor: item.color }} />
                      <span className="sw-legend-name">{item.name}</span>
                    </div>
                    <div className="sw-legend-right">
                      {item.count}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

      </div>

      {/* ─── Row 3: Signature 3-Card Recent Feeds ─── */}
      <div className="sw-feeds-grid">
        {/* Feed 1: Recent Software Projects */}
        <div className="sw-feed-card">
          <div className="sw-table-card-header">
            <div className="sw-card-title-with-icon">
              <span className="sw-feed-header-code" aria-hidden="true">&lt;/&gt;</span>
              <h2 className="sw-table-card-title">Recent Software Projects</h2>
            </div>
            <Link to={`${basePath}/software-projects`} className="sw-view-all-link">
              View All &rarr;
            </Link>
          </div>
          <div className="sw-feed-list">
            {projectsForbidden ? (
              <div className="sw-table-restricted-notice">
                <span><Lock size={14} aria-hidden="true" /> {projectsForbidden}</span>
                <button type="button" className="sw-btn-retry-inline" onClick={retryProjects}>
                  Retry
                </button>
              </div>
            ) : projectsError ? (
              <div className="sw-table-restricted-notice">
                <span className="sw-table-error-text"><TriangleAlert size={14} aria-hidden="true" /> {projectsError.message}</span>
                <button type="button" className="sw-btn-retry-inline" onClick={retryProjects}>
                  Retry
                </button>
              </div>
            ) : projectsLoading ? (
              <div className="sw-feed-empty">Loading projects...</div>
            ) : recentProjects.length === 0 ? (
              <div className="sw-feed-empty">
                No software projects found.
                <Link to={`${basePath}/software-projects`}>Create a Project</Link>
              </div>
            ) : (
              recentProjects.map((p, idx) => {
                const st = p.status || "Planned";
                const badgeClass =
                  st === "Active"
                    ? "pill-active"
                    : st === "Planned"
                    ? "pill-planned"
                    : st === "On Hold"
                    ? "pill-hold"
                    : st === "Completed"
                    ? "pill-completed"
                    : "pill-cancelled";
                const dotColor = projectDotColors[idx % projectDotColors.length];

                return (
                  <Link
                    key={p.id}
                    to={`${basePath}/software-projects`}
                    className="sw-feed-row"
                  >
                    <span
                      className="sw-feed-item-badge"
                      style={{ backgroundColor: `${dotColor}22`, color: dotColor }}
                      aria-hidden="true"
                    >
                      <Briefcase size={15} />
                    </span>
                    <div className="sw-feed-main">
                      <div className="sw-feed-title" title={p.name}>{p.name}</div>
                      <div className="sw-feed-sub">{getClientNameForProject(p)}</div>
                    </div>
                    <div className="sw-feed-right">
                      <span className={`sw-status-pill ${badgeClass}`}>{st}</span>
                      <span className="sw-feed-date">{formatDateShort(p.start_date)}</span>
                    </div>
                  </Link>
                );
              })
            )}
          </div>
        </div>

        {/* Feed 2: Recent Requirements */}
        <div className="sw-feed-card">
          <div className="sw-table-card-header">
            <div className="sw-card-title-with-icon">
              <FileText size={16} className="sw-card-title-icon tone-emerald" aria-hidden="true" />
              <h2 className="sw-table-card-title">Recent Requirements</h2>
            </div>
            <Link to={`${basePath}/software-requirements`} className="sw-view-all-link">
              View All &rarr;
            </Link>
          </div>
          <div className="sw-feed-list">
            {requirementsForbidden ? (
              <div className="sw-table-restricted-notice">
                <span><Lock size={14} aria-hidden="true" /> {requirementsForbidden}</span>
                <button type="button" className="sw-btn-retry-inline" onClick={retryRequirements}>
                  Retry
                </button>
              </div>
            ) : requirementsError ? (
              <div className="sw-table-restricted-notice">
                <span className="sw-table-error-text"><TriangleAlert size={14} aria-hidden="true" /> {requirementsError.message}</span>
                <button type="button" className="sw-btn-retry-inline" onClick={retryRequirements}>
                  Retry
                </button>
              </div>
            ) : requirementsLoading ? (
              <div className="sw-feed-empty">Loading requirements...</div>
            ) : recentRequirements.length === 0 ? (
              <div className="sw-feed-empty">
                No software requirements found.
                <Link to={`${basePath}/software-requirements`}>Create a Requirement</Link>
              </div>
            ) : (
              recentRequirements.map((r) => {
                const st = r.status || "New";
                const badgeClass =
                  st === "Discovery"
                    ? "pill-discovery"
                    : st === "Estimating"
                    ? "pill-estimating"
                    : st === "New"
                    ? "pill-new"
                    : st === "Proposal"
                    ? "pill-proposal"
                    : st === "Approved"
                    ? "pill-approved"
                    : "pill-default";

                return (
                  <Link
                    key={r.id}
                    to={`${basePath}/software-requirements`}
                    className="sw-feed-row"
                  >
                    <span className="sw-feed-item-badge tone-blue" aria-hidden="true">
                      <FileText size={15} />
                    </span>
                    <div className="sw-feed-main">
                      <div className="sw-feed-title" title={r.title}>{r.title}</div>
                      <div className="sw-feed-sub">{getClientNameForRequirement(r)}</div>
                    </div>
                    <div className="sw-feed-right">
                      <span className={`sw-status-pill ${badgeClass}`}>{st}</span>
                    </div>
                  </Link>
                );
              })
            )}
          </div>
        </div>

        {/* Feed 3: Upcoming Tasks */}
        <div className="sw-feed-card">
          <div className="sw-table-card-header">
            <div className="sw-card-title-with-icon">
              <CheckCircle2 size={16} className="sw-card-title-icon tone-purple" aria-hidden="true" />
              <h2 className="sw-table-card-title">Upcoming Tasks</h2>
              {overdueActivitiesCount > 0 && (
                <span className="sw-mini-alert-pill">{overdueActivitiesCount} overdue</span>
              )}
            </div>
            <Link to={`${basePath}/activities`} className="sw-view-all-link">
              View All &rarr;
            </Link>
          </div>
          <div className="sw-feed-list">
            {activitiesLoading ? (
              <div className="sw-feed-empty">Loading tasks...</div>
            ) : upcomingTasks.length === 0 ? (
              <div className="sw-feed-empty">
                {completedActivitiesCount > 0
                  ? `${completedActivitiesCount} completed — no upcoming tasks.`
                  : "No upcoming tasks scheduled."}
                <Link to={`${basePath}/activities`}>Schedule Task</Link>
              </div>
            ) : (
              upcomingTasks.map((act) => {
                const isOverdue = Boolean(act.due_date && new Date(act.due_date) < new Date());
                const priorityTone =
                  act.priority === "High" || isOverdue
                    ? "tone-amber"
                    : act.priority === "Low"
                    ? "tone-emerald"
                    : "tone-blue";

                return (
                  <Link
                    key={act.id}
                    to={`${basePath}/activities`}
                    className="sw-feed-row"
                  >
                    <span className={`sw-feed-item-badge ${priorityTone}`} aria-hidden="true">
                      <Clock size={15} />
                    </span>
                    <div className="sw-feed-main">
                      <div className="sw-feed-title" title={act.title}>{act.title}</div>
                      <div className="sw-feed-sub">
                        {act.activity_type} &bull; {act.status}
                      </div>
                    </div>
                    <div className="sw-feed-right">
                      <span className={`sw-feed-due ${isOverdue ? "is-overdue" : ""}`}>
                        {formatDueChip(act.due_date)}
                      </span>
                    </div>
                  </Link>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* ─── Row 4: Pipeline & Estimates Deep-Dive ─── */}
      <div className="sw-charts-grid sw-secondary-grid">
        {/* Chart 2: Requirements by Status */}
        <div className="sw-chart-card">
          <div className="sw-chart-card-header">
            <h2 className="sw-chart-title">Requirements by Status</h2>
            <button
              type="button"
              className="sw-select-filter is-interactive"
              onClick={() => handleNavigateRequirements()}
              title="View All Requirements"
              aria-label="View All Requirements"
            >
              <span>All Requirements &rarr;</span>
            </button>
          </div>
          {requirementsForbidden ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><Lock size={22} /></span>
              <h3 className="sw-restricted-title">Requirements Access Restricted</h3>
              <p className="sw-restricted-detail">{requirementsForbidden}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryRequirements}
              >
                Retry Requirements
              </button>
            </div>
          ) : requirementsError ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><TriangleAlert size={22} /></span>
              <h3 className="sw-restricted-title">
                {requirementsError.status === 404
                  ? "Requirements Endpoint Unavailable (404)"
                  : "Failed to Load Requirements"}
              </h3>
              <p className="sw-restricted-detail">{requirementsError.message}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryRequirements}
              >
                Retry Requirements
              </button>
            </div>
          ) : (
            <div className="sw-donut-container">
              <div className="sw-donut-wrapper">
                <Suspense fallback={<div style={{ height: 170 }} />}>
                  <StatusDonut
                    data={requirementsStatusData}
                    noun="Requirements"
                    emptyColor={emptyPlaceholderColor}
                    onSelect={handleNavigateRequirements}
                  />
                </Suspense>
                <div
                  className="sw-donut-center-label is-interactive"
                  role="button"
                  tabIndex={0}
                  onClick={() => handleNavigateRequirements()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      handleNavigateRequirements();
                    }
                  }}
                  title="View All Requirements"
                  aria-label={`View All Requirements (${requirementsCount} total)`}
                >
                  <div className="sw-donut-center-num">
                    {requirementsLoading ? "..." : requirementsCount}
                  </div>
                  <div className="sw-donut-center-text">Requirements</div>
                </div>
              </div>
              <div className="sw-donut-legend">
                {requirementsStatusData.map((item) => (
                  <div
                    key={item.name}
                    className="sw-legend-item is-interactive"
                    role="button"
                    tabIndex={0}
                    onClick={() => handleNavigateRequirements(item.name)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleNavigateRequirements(item.name);
                      }
                    }}
                    title={`View ${item.name} Requirements`}
                    aria-label={`Filter by ${item.name} Requirements (${item.count} items)`}
                  >
                    <div className="sw-legend-left">
                      <span className="sw-legend-dot" style={{ backgroundColor: item.color }} />
                      <span className="sw-legend-name">{item.name}</span>
                    </div>
                    <div className="sw-legend-right">
                      {item.count}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Chart 3: Estimates by Status */}
        <div className="sw-chart-card">
          <div className="sw-chart-card-header">
            <h2 className="sw-chart-title">Estimates by Status</h2>
            <button
              type="button"
              className="sw-select-filter is-interactive"
              onClick={() => handleNavigateEstimates()}
              title="View All Estimates"
              aria-label="View All Estimates"
            >
              <span>All Estimates &rarr;</span>
            </button>
          </div>
          {estimatesForbidden ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><Lock size={22} /></span>
              <h3 className="sw-restricted-title">Estimates Access Restricted</h3>
              <p className="sw-restricted-detail">{estimatesForbidden}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryEstimates}
              >
                Retry Estimates
              </button>
            </div>
          ) : estimatesError ? (
            <div className="sw-restricted-state">
              <span className="sw-restricted-icon" aria-hidden="true"><TriangleAlert size={22} /></span>
              <h3 className="sw-restricted-title">
                {estimatesError.status === 404
                  ? "Estimates Endpoint Unavailable (404)"
                  : "Failed to Load Estimates"}
              </h3>
              <p className="sw-restricted-detail">{estimatesError.message}</p>
              <button
                type="button"
                className="sw-btn-retry-inline"
                onClick={retryEstimates}
              >
                Retry Estimates
              </button>
            </div>
          ) : (
            <div className="sw-donut-container">
              <div className="sw-donut-wrapper">
                <Suspense fallback={<div style={{ height: 170 }} />}>
                  <StatusDonut
                    data={estimatesStatusData}
                    noun="Estimates"
                    emptyColor={emptyPlaceholderColor}
                    onSelect={handleNavigateEstimates}
                  />
                </Suspense>
                <div
                  className="sw-donut-center-label is-interactive"
                  role="button"
                  tabIndex={0}
                  onClick={() => handleNavigateEstimates()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      handleNavigateEstimates();
                    }
                  }}
                  title="View All Estimates"
                  aria-label={`View All Estimates (${estimatesCount} total)`}
                >
                  <div className="sw-donut-center-num">
                    {estimatesLoading ? "..." : estimatesCount}
                  </div>
                  <div className="sw-donut-center-text">Estimates</div>
                </div>
              </div>
              <div className="sw-donut-legend">
                {estimatesStatusData.map((item) => (
                  <div
                    key={item.name}
                    className="sw-legend-item is-interactive"
                    role="button"
                    tabIndex={0}
                    onClick={() => handleNavigateEstimates(item.name)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleNavigateEstimates(item.name);
                      }
                    }}
                    title={`View ${item.name} Estimates`}
                    aria-label={`Filter by ${item.name} Estimates (${item.count} items)`}
                  >
                    <div className="sw-legend-left">
                      <span className="sw-legend-dot" style={{ backgroundColor: item.color }} />
                      <span className="sw-legend-name">{item.name}</span>
                    </div>
                    <div className="sw-legend-right">
                      {item.count}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Table 3: Recent Estimates */}
        <div className="sw-table-card">
          <div className="sw-table-card-header">
            <h2 className="sw-table-card-title">Recent Estimates</h2>
            <Link to={`${basePath}/software-estimates`} className="sw-view-all-link">
              View All &rarr;
            </Link>
          </div>
          <div className="sw-table-responsive">
            <table className="sw-compact-table">
              <thead>
                <tr>
                  <th>Estimate No</th>
                  <th>Requirement</th>
                  <th>Amount</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {estimatesForbidden ? (
                  <tr>
                    <td colSpan={4}>
                      <div className="sw-table-restricted-notice">
                        <span><Lock size={14} aria-hidden="true" /> {estimatesForbidden}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryEstimates}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : estimatesError ? (
                  <tr>
                    <td colSpan={4}>
                      <div className="sw-table-restricted-notice">
                        <span className="sw-table-error-text"><TriangleAlert size={14} aria-hidden="true" /> {estimatesError.message}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryEstimates}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : estimatesLoading ? (
                  <tr>
                    <td colSpan={4} style={{ textAlign: "center", padding: "20px" }}>
                      Loading estimates...
                    </td>
                  </tr>
                ) : (
                  recentEstimates.map((e) => {
                    const st = e.status || "Draft";
                    const badgeClass =
                      st === "Sent"
                        ? "pill-sent"
                        : st === "Draft"
                        ? "pill-draft"
                        : st === "Accepted"
                        ? "pill-accepted"
                        : st === "Rejected"
                        ? "pill-rejected"
                        : "pill-expired";

                    return (
                      <tr key={e.id}>
                        <td className="sw-cell-code">{e.estimate_number || e.id.slice(0, 12)}</td>
                        <td className="sw-cell-title">
                          <span className="sw-title-text" title={e.title}>
                            {getRequirementTitleForEstimate(e)}
                          </span>
                        </td>
                        <td className="sw-cell-amount">
                          {formatCurrencyINR(Number(e.total_amount) || Number(e.subtotal) || 0)}
                        </td>
                        <td>
                          <span className={`sw-status-pill ${badgeClass}`}>{st}</span>
                        </td>
                      </tr>
                    );
                  })
                )}
                {!estimatesForbidden && !estimatesError && !estimatesLoading && recentEstimates.length === 0 && (
                  <tr>
                    <td colSpan={4} className="sw-empty-cell">
                      No software estimates found.
                      <Link to={`${basePath}/software-estimates`}>Create an Estimate</Link>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
