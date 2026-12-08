import { lazy, Suspense, useEffect, useState, useMemo, useCallback, useRef } from "react";
import { Link, useParams, useLocation, useNavigate } from "react-router-dom";
import { ChartColumn, Lock, ReceiptText, RefreshCw, Timer, TriangleAlert } from "lucide-react";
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

  const wonRevenueNumber = useMemo(() => {
    return deals
      .filter((d) => String(d.stage || "").toLowerCase().includes("won"))
      .reduce((acc, d) => acc + (Number(d.amount) || 0), 0);
  }, [deals]);

  const wonRevenueTotal = formatCurrencyINR(wonRevenueNumber);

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

  /* ─── Recent Items (Real Database Records Only) ─── */
  const recentProjects = useMemo(() => {
    return projects.slice(0, 5);
  }, [projects]);

  const recentRequirements = useMemo(() => {
    return requirements.slice(0, 5);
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

  return (
    <div className={`sw-dashboard-container ${theme}`}>
      {/* ─── Top Header ─── */}
      <div className="sw-dashboard-header">
        <div className="sw-header-title-box">
          <h1 className="sw-welcome-title">
            {profileName ? `Welcome back, ${profileName}!` : "Welcome back!"}
          </h1>
          <p className="sw-welcome-subtitle">Here's an overview of your software business.</p>
        </div>
        <div
          className="sw-header-actions"
          style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}
        >
          <button
            type="button"
            className="sw-date-filter-btn"
            style={{ fontWeight: 600, cursor: "pointer" }}
            onClick={() => void loadAllData(true)}
            title="Refresh all software data from server"
          >
            <RefreshCw size={15} aria-hidden="true" /> Refresh
          </button>
          <Link
            to={`${basePath}/software-time-tracking`}
            className="sw-date-filter-btn"
            style={{ textDecoration: "none", color: "inherit", fontWeight: 600 }}
          >
            <Timer size={15} aria-hidden="true" /> Time Tracking
          </Link>
          <Link
            to={`${basePath}/software-invoices`}
            className="sw-date-filter-btn"
            style={{ textDecoration: "none", color: "inherit", fontWeight: 600 }}
          >
            <ReceiptText size={15} aria-hidden="true" /> Invoices & Billing
          </Link>
          <Link
            to={`${basePath}/software-delivery-reports`}
            className="sw-date-filter-btn"
            style={{ textDecoration: "none", color: "inherit", fontWeight: 600 }}
          >
            <ChartColumn size={15} aria-hidden="true" /> Delivery Reports
          </Link>
          <button type="button" className="sw-date-filter-btn" title="Current session date">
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
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="sw-chevron-icon"
            >
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
        </div>
      </div>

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
      <h2 className="sw-section-heading">Delivery</h2>
      <div className="sw-kpi-grid">
        {/* Total Projects */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-blue-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#00b4d8"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <polygon points="12 2 2 7 12 12 22 7 12 2" />
                <polyline points="2 17 12 22 22 17" />
                <polyline points="2 12 12 17 22 12" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(projectsLoading, projectsForbidden, projectsError, totalProjectsCount)}
            </div>
          </div>
          <div className="sw-kpi-label">Total Projects</div>
          <Link to={`${basePath}/software-projects`} className="sw-kpi-link">
            View Projects &rarr;
          </Link>
        </div>

        {/* Active Projects */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-green-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#10b981"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="10" />
                <polygon points="10 8 16 12 10 16 10 8" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(projectsLoading, projectsForbidden, projectsError, activeProjectsCount)}
            </div>
          </div>
          <div className="sw-kpi-label">Active Projects</div>
          <Link to={`${basePath}/software-projects`} className="sw-kpi-link">
            View Projects &rarr;
          </Link>
        </div>

        {/* Requirements */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-purple-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#a855f7"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <line x1="16" y1="13" x2="8" y2="13" />
                <line x1="16" y1="17" x2="8" y2="17" />
                <polyline points="10 9 9 9 8 9" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(
                requirementsLoading,
                requirementsForbidden,
                requirementsError,
                requirementsCount
              )}
            </div>
          </div>
          <div className="sw-kpi-label">Requirements</div>
          <Link to={`${basePath}/software-requirements`} className="sw-kpi-link">
            View Requirements &rarr;
          </Link>
        </div>

        {/* Estimates */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-indigo-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#6366f1"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <rect x="4" y="2" width="16" height="20" rx="2" />
                <line x1="8" y1="6" x2="16" y2="6" />
                <line x1="16" y1="14" x2="16" y2="18" />
                <path d="M16 10h.01" />
                <path d="M12 10h.01" />
                <path d="M8 10h.01" />
                <path d="M12 14h.01" />
                <path d="M8 14h.01" />
                <path d="M12 18h.01" />
                <path d="M8 18h.01" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(estimatesLoading, estimatesForbidden, estimatesError, estimatesCount)}
            </div>
          </div>
          <div className="sw-kpi-label">Estimates</div>
          <Link to={`${basePath}/software-estimates`} className="sw-kpi-link">
            View Estimates &rarr;
          </Link>
        </div>

        {/* Contracts */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-red-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#ef4444"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <line x1="9" y1="15" x2="15" y2="15" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(contractsLoading, contractsForbidden, contractsError, contractsCount)}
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
          </div>
          <div className="sw-kpi-label">Contracts</div>
          <Link to={`${basePath}/software-contracts`} className="sw-kpi-link">
            View Contracts &rarr;
          </Link>
        </div>

        {/* Sprints */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-teal-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#14b8a6"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 3" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {renderKpiValue(sprintsLoading, sprintsForbidden, sprintsError, sprintsCount)}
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
          </div>
          <div className="sw-kpi-label">Sprints</div>
          <Link to={`${basePath}/software-sprints`} className="sw-kpi-link">
            View Sprints &rarr;
          </Link>
        </div>
      </div>

      {/* ─── Row 2: Sales & CRM KPI Cards ─── */}
      <h2 className="sw-section-heading">Sales and follow-ups</h2>
      <div className="sw-kpi-grid">
        {/* Active Clients */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-blue-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#3b82f6"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                <circle cx="9" cy="7" r="4" />
                <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                <path d="M16 3.13a4 4 0 0 1 0 7.75" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {accountsLoading ? "..." : activeClientsCount}
            </div>
          </div>
          <div className="sw-kpi-label">Active Clients</div>
          <Link to={`${basePath}/accounts`} className="sw-kpi-link">
            View Clients &rarr;
          </Link>
        </div>

        {/* Open Opportunities */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-cyan-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#06b6d4"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {dealsLoading ? "..." : openDealsCount}
            </div>
          </div>
          <div className="sw-kpi-label">Open Opportunities</div>
          <Link to={`${basePath}/deals`} className="sw-kpi-link">
            Pipeline &rarr;
          </Link>
        </div>

        {/* Won Revenue */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-emerald-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#10b981"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <line x1="12" y1="1" x2="12" y2="23" />
                <path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value" style={{ fontSize: "1.35rem" }}>
              {dealsLoading ? "..." : wonRevenueTotal}
            </div>
          </div>
          <div className="sw-kpi-label">Won Deal Revenue</div>
          <Link to={`${basePath}/deals`} className="sw-kpi-link">
            View Deals &rarr;
          </Link>
        </div>

        {/* Pending Activities */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-amber-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#f59e0b"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="10" />
                <polyline points="12 6 12 12 16 14" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {activitiesLoading ? "..." : pendingActivitiesCount}
            </div>
          </div>
          <div className="sw-kpi-label">Pending Activities</div>
          <Link to={`${basePath}/activities`} className="sw-kpi-link">
            View Schedule &rarr;
          </Link>
        </div>

        {/* Completed Tasks */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-purple-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#8b5cf6"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                <polyline points="22 4 12 14.01 9 11.01" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {activitiesLoading ? "..." : completedActivitiesCount}
            </div>
          </div>
          <div className="sw-kpi-label">Completed Tasks</div>
          <Link to={`${basePath}/activities`} className="sw-kpi-link">
            Review Work &rarr;
          </Link>
        </div>

        {/* Overdue Tasks */}
        <div className="sw-kpi-card">
          <div className="sw-kpi-card-header">
            <div className="sw-kpi-icon-box bg-rose-tint">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="#f43f5e"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
            </div>
          </div>
          <div className="sw-kpi-value-row">
            <div className="sw-kpi-value">
              {activitiesLoading ? "..." : overdueActivitiesCount}
            </div>
          </div>
          <div className="sw-kpi-label">Overdue Tasks</div>
          <Link to={`${basePath}/activities`} className="sw-kpi-link">
            Resolve Overdue &rarr;
          </Link>
        </div>
      </div>

      {/* ─── Row 3: Live Analytical Donut Charts ─── */}
      <div className="sw-charts-grid">
        {/* Chart 1: Projects by Status */}
        <div className="sw-chart-card">
          <div className="sw-chart-card-header">
            <h2 className="sw-chart-title">Projects by Status</h2>
            <button
              type="button"
              className="sw-select-filter is-interactive"
              onClick={() => handleNavigateProjects()}
              title="View All Projects"
              aria-label="View All Projects"
            >
              <span>All Projects &rarr;</span>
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
      </div>

      {/* ─── Bottom Section: 3 Compact Tables (Live Data Only) ─── */}
      <div className="sw-tables-grid">
        {/* Table 1: Recent Software Projects */}
        <div className="sw-table-card">
          <div className="sw-table-card-header">
            <h2 className="sw-table-card-title">Recent Software Projects</h2>
            <Link to={`${basePath}/software-projects`} className="sw-view-all-link">
              View All
            </Link>
          </div>
          <div className="sw-table-responsive">
            <table className="sw-compact-table">
              <thead>
                <tr>
                  <th>Project Name</th>
                  <th>Client</th>
                  <th>Status</th>
                  <th>Start Date</th>
                </tr>
              </thead>
              <tbody>
                {projectsForbidden ? (
                  <tr>
                    <td colSpan={4}>
                      <div className="sw-table-restricted-notice">
                        <span><Lock size={14} aria-hidden="true" /> {projectsForbidden}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryProjects}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : projectsError ? (
                  <tr>
                    <td colSpan={4}>
                      <div className="sw-table-restricted-notice">
                        <span className="sw-table-error-text"><TriangleAlert size={14} aria-hidden="true" /> {projectsError.message}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryProjects}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : projectsLoading ? (
                  <tr>
                    <td colSpan={4} style={{ textAlign: "center", padding: "20px" }}>
                      Loading projects...
                    </td>
                  </tr>
                ) : (
                  recentProjects.map((p, idx) => {
                    const dotColor = projectDotColors[idx % projectDotColors.length];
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

                    return (
                      <tr key={p.id}>
                        <td className="sw-cell-title">
                          <span className="sw-project-dot" style={{ backgroundColor: dotColor }} />
                          <span className="sw-title-text" title={p.name}>
                            {p.name}
                          </span>
                        </td>
                        <td className="sw-cell-client">{getClientNameForProject(p)}</td>
                        <td>
                          <span className={`sw-status-pill ${badgeClass}`}>{st}</span>
                        </td>
                        <td className="sw-cell-date">{formatDateShort(p.start_date)}</td>
                      </tr>
                    );
                  })
                )}
                {!projectsForbidden && !projectsError && !projectsLoading && recentProjects.length === 0 && (
                  <tr>
                    <td colSpan={4} className="sw-empty-cell">
                      No software projects found.
                      <Link to={`${basePath}/software-projects`}>Create a Project</Link>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Table 2: Recent Requirements */}
        <div className="sw-table-card">
          <div className="sw-table-card-header">
            <h2 className="sw-table-card-title">Recent Requirements</h2>
            <Link to={`${basePath}/software-requirements`} className="sw-view-all-link">
              View All
            </Link>
          </div>
          <div className="sw-table-responsive">
            <table className="sw-compact-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Client</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {requirementsForbidden ? (
                  <tr>
                    <td colSpan={3}>
                      <div className="sw-table-restricted-notice">
                        <span><Lock size={14} aria-hidden="true" /> {requirementsForbidden}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryRequirements}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : requirementsError ? (
                  <tr>
                    <td colSpan={3}>
                      <div className="sw-table-restricted-notice">
                        <span className="sw-table-error-text"><TriangleAlert size={14} aria-hidden="true" /> {requirementsError.message}</span>
                        <button
                          type="button"
                          className="sw-btn-retry-inline"
                          onClick={retryRequirements}
                        >
                          Retry
                        </button>
                      </div>
                    </td>
                  </tr>
                ) : requirementsLoading ? (
                  <tr>
                    <td colSpan={3} style={{ textAlign: "center", padding: "20px" }}>
                      Loading requirements...
                    </td>
                  </tr>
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
                      <tr key={r.id}>
                        <td className="sw-cell-title">
                          <span className="sw-title-text" title={r.title}>
                            {r.title}
                          </span>
                        </td>
                        <td className="sw-cell-client">{getClientNameForRequirement(r)}</td>
                        <td>
                          <span className={`sw-status-pill ${badgeClass}`}>{st}</span>
                        </td>
                      </tr>
                    );
                  })
                )}
                {!requirementsForbidden && !requirementsError && !requirementsLoading && recentRequirements.length === 0 && (
                  <tr>
                    <td colSpan={3} className="sw-empty-cell">
                      No software requirements found.
                      <Link to={`${basePath}/software-requirements`}>Create a Requirement</Link>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Table 3: Recent Estimates */}
        <div className="sw-table-card">
          <div className="sw-table-card-header">
            <h2 className="sw-table-card-title">Recent Estimates</h2>
            <Link to={`${basePath}/software-estimates`} className="sw-view-all-link">
              View All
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
