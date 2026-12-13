import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import {
  Building2,
  Calendar,
  CalendarCheck,
  CheckCircle2,
  Handshake,
  Home,
  IndianRupee,
  MapPin,
  TrendingUp,
  Users,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { getMyProfile } from "../../services/profileService";
import {
  RealEstatePortfolio,
  RealEstateTasksCard,
} from "../../components/dashboard/RealEstateSummary";
import RecentUsers from "../../components/dashboard/RecentUsers";
import { getDashboardSummary, getRecentActivities } from "../../services/dashboardService";
import { getUsers } from "../../services/userService";
import { getLeads } from "../../services/leadService";
import { getProperties } from "../../services/propertyService";
import { getSiteVisits } from "../../services/siteVisitService";
import { getBookings } from "../../services/bookingService";
import type { DashboardSummary, Activity } from "../../types/dashboard";
import type { User } from "../../types/user";
import type { Lead } from "../../types/lead";
import type { Property } from "../../types/property";
import type { SiteVisit } from "../../types/siteVisit";
import type { Booking } from "../../types/booking";
import LeadFormModal from "../../components/leads/LeadFormModal";
import DashboardCharts from "../../components/dashboard/DashboardCharts";
import { normalizeIndustry } from "../../utils/industryUtils";
import { hasPaidAgencyCrmSession } from "../../services/agencyAuthService";
import "./RealEstateDashboard.css";
import "./RealEstateHome.css";

const RealEstateSalesTrendChart = lazy(
  () => import("../../components/real-estate/RealEstateSalesTrendChart")
);
const RealEstateDonut = lazy(
  () => import("../../components/real-estate/RealEstateDonut")
);

function formatCompactINR(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return "₹0";
  const abs = Math.abs(val);
  if (abs >= 10_000_000) return `₹${(val / 10_000_000).toFixed(2).replace(/\.?0+$/, "")} Cr`;
  if (abs >= 100_000) return `₹${(val / 100_000).toFixed(2).replace(/\.?0+$/, "")} L`;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(val);
}

function formatFullINR(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return "₹0";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(val);
}

function formatShortDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
}

function formatVisitSchedule(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const datePart = d.toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });
  const timePart = d.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${datePart} · ${timePart}`;
}

function getInitials(name?: string | null): string {
  const parts = String(name || "U")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0]!.slice(0, 2).toUpperCase();
  return `${parts[0]![0]}${parts[1]![0]}`.toUpperCase();
}

export default function RealEstateDashboard() {
  const navigate = useNavigate();
  const { industry } = useParams();
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [properties, setProperties] = useState<Property[]>([]);
  const [siteVisits, setSiteVisits] = useState<SiteVisit[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [isLeadFormOpen, setIsLeadFormOpen] = useState(false);
  const [user, setUser] = useState<{ name: string; role: string } | null>(null);
  const [profileName, setProfileName] = useState("");
  const [isMoreOpen, setIsMoreOpen] = useState(false);
  const [trendMonths, setTrendMonths] = useState<6 | 12>(6);
  const [sourceScope, setSourceScope] = useState<"all" | "month">("all");
  const moreRef = useRef<HTMLDivElement>(null);

  const basePath = useMemo(() => {
    if (industry) return `/${normalizeIndustry(industry)}`;
    const tenantStr = sessionStorage.getItem("tenant") || localStorage.getItem("tenant");
    if (tenantStr) {
      try {
        const t = JSON.parse(tenantStr);
        if (t?.industry) return `/${normalizeIndustry(t.industry)}`;
      } catch {}
    }
    return "/real-estate";
  }, [industry]);

  const hasPermission = (permission: string): boolean => {
    const userStr = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!userStr) return true;
    try {
      const storedUser = JSON.parse(userStr);
      const roleName = String(storedUser.role?.name || storedUser.role || "").toUpperCase();
      if (
        roleName.includes("OWNER") ||
        roleName.includes("ADMIN") ||
        roleName.includes("MANAGER")
      ) {
        return true;
      }
      let permissions: any[] = [];
      if (Array.isArray(storedUser.permissions)) {
        permissions = storedUser.permissions;
      } else if (storedUser.role && Array.isArray(storedUser.role.permissions)) {
        permissions = storedUser.role.permissions;
      } else if (Array.isArray(storedUser.role_permissions)) {
        permissions = storedUser.role_permissions;
      }
      if (permissions.length === 0) return true;
      return permissions.some((item) => {
        if (typeof item === "string") {
          return item.toLowerCase() === permission.toLowerCase();
        }
        if (item && typeof item === "object" && typeof item.name === "string") {
          return item.name.toLowerCase() === permission.toLowerCase();
        }
        return false;
      });
    } catch {
      return true;
    }
  };

  const canCreateProperty = hasPermission("property.create");
  const canCreateLead = hasPermission("lead.create");
  const canScheduleVisit = hasPermission("visit.create") || hasPermission("activity.create");
  const canViewBookings = hasPermission("booking.view");
  const canViewReports = hasPermission("report.view");

  const loadAll = useCallback(() => {
    getDashboardSummary().then(setSummary).catch(() => undefined);
    getRecentActivities().then(setActivities).catch(() => undefined);
    getUsers().then(setUsers).catch(() => undefined);
    Promise.allSettled([
      getLeads(),
      getProperties(),
      getSiteVisits(),
      getBookings(),
    ]).then(([leadsRes, propsRes, visitsRes, bookingsRes]) => {
      if (leadsRes.status === "fulfilled" && Array.isArray(leadsRes.value)) {
        setLeads(leadsRes.value);
      }
      if (propsRes.status === "fulfilled" && Array.isArray(propsRes.value)) {
        setProperties(propsRes.value);
      }
      if (visitsRes.status === "fulfilled" && Array.isArray(visitsRes.value)) {
        setSiteVisits(visitsRes.value);
      }
      if (bookingsRes.status === "fulfilled" && Array.isArray(bookingsRes.value)) {
        setBookings(bookingsRes.value);
      }
    });
  }, []);

  useEffect(() => {
    loadAll();
    window.addEventListener("crm:activity-updated", loadAll);

    const storedUser = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (storedUser) {
      try {
        const parsed = JSON.parse(storedUser);
        setUser({
          name: parsed.first_name || parsed.full_name || parsed.name || "User",
          role: parsed.role || "Tenant Admin",
        });
      } catch {
        setUser({ name: "User", role: "Tenant Admin" });
      }
    } else {
      setUser({ name: "User", role: "Tenant Admin" });
    }

    return () => {
      window.removeEventListener("crm:activity-updated", loadAll);
    };
  }, [loadAll]);

  useEffect(() => {
    getMyProfile()
      .then((profile) => setProfileName(profile.full_name || ""))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const contentEl = document.querySelector(".dashboard-content");
    if (contentEl) {
      contentEl.classList.add("dashboard-content-real-estate");
      contentEl.classList.add("dashboard-content-slate-navy");
      return () => {
        contentEl.classList.remove("dashboard-content-real-estate");
        contentEl.classList.remove("dashboard-content-slate-navy");
      };
    }
  }, []);

  useEffect(() => {
    if (!isMoreOpen) return;
    const closeOnOutside = (event: MouseEvent) => {
      if (moreRef.current && !moreRef.current.contains(event.target as Node)) {
        setIsMoreOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsMoreOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [isMoreOpen]);

  const canOpenOwnerDashboard = canCreateProperty || canViewBookings;
  const canOpenAgencyPortal = hasPaidAgencyCrmSession();
  const hasShortcuts =
    canViewBookings || canViewReports || canOpenOwnerDashboard || canOpenAgencyPortal;

  const goTo = (path: string) => {
    setIsMoreOpen(false);
    navigate(path);
  };

  const currentDateFormatted = new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date());

  /* ─── Real Computed Metrics ─── */
  const totalLeadsCount = summary?.totalLeads ?? leads.length;
  const qualifiedLeadsCount = summary?.qualifiedLeads ?? 0;
  const activePropertiesCount = summary?.activeListings ?? properties.filter((p) => {
    const st = String(p.status || "").trim().toLowerCase();
    return st === "available" || st === "active";
  }).length;
  const totalPropertiesCount = summary?.totalProperties ?? properties.length;
  const totalBookingsCount = summary?.bookings ?? bookings.length;
  const confirmedBookingsCount = useMemo(
    () =>
      bookings.filter((b) => {
        const st = String(b.status || "").toLowerCase();
        return st === "confirmed" || st === "completed";
      }).length,
    [bookings]
  );
  const wonDealsCount = useMemo(
    () =>
      (summary?.dealStageBreakdown || [])
        .filter((item) => ["won", "closed won"].includes((item.stage || "").trim().toLowerCase()))
        .reduce((sum, item) => sum + (item.count || 0), 0),
    [summary]
  );
  const openDealsCount = summary?.openDeals ?? 0;
  const wonRevenueVal = summary?.wonRevenue ?? 0;
  const siteVisitsCount = summary?.siteVisits ?? siteVisits.length;

  /* ─── Chart 1: Sales Trend (Leads vs Bookings over last 6/12 months) ─── */
  const salesTrendData = useMemo(() => {
    const now = new Date();
    const buckets: { year: number; month: number; label: string; leads: number; bookings: number }[] = [];
    for (let i = trendMonths - 1; i >= 0; i -= 1) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      buckets.push({
        year: d.getFullYear(),
        month: d.getMonth(),
        label: d.toLocaleDateString("en-US", { month: "short" }),
        leads: 0,
        bookings: 0,
      });
    }

    leads.forEach((l) => {
      if (!l.created_at) return;
      const dt = new Date(l.created_at);
      if (Number.isNaN(dt.getTime())) return;
      const b = buckets.find((x) => x.year === dt.getFullYear() && x.month === dt.getMonth());
      if (b) b.leads += 1;
    });

    bookings.forEach((bk) => {
      const raw = bk.booking_date || bk.created_at;
      if (!raw) return;
      const dt = new Date(raw);
      if (Number.isNaN(dt.getTime())) return;
      const b = buckets.find((x) => x.year === dt.getFullYear() && x.month === dt.getMonth());
      if (b) b.bookings += 1;
    });

    return buckets.map(({ label, leads: lCount, bookings: bCount }) => ({
      label,
      leads: lCount,
      bookings: bCount,
    }));
  }, [leads, bookings, trendMonths]);

  const periodLeadsCount = useMemo(
    () => salesTrendData.reduce((s, p) => s + p.leads, 0),
    [salesTrendData]
  );
  const periodBookingsCount = useMemo(
    () => salesTrendData.reduce((s, p) => s + p.bookings, 0),
    [salesTrendData]
  );

  /* ─── Chart 2: Property Status Donut ─── */
  const propertyStatusSlices = useMemo(() => {
    const counts: Record<string, number> = {
      "For Sale": 0,
      "For Rent": 0,
      Leased: 0,
      "Reserved / Sold": 0,
    };

    properties.forEach((p) => {
      const st = String(p.status || "Available").trim().toLowerCase();
      const lt = String(p.listing_type || "Sale").trim().toLowerCase();
      if (st === "leased" || (st === "available" && lt === "lease")) {
        counts["Leased"] = (counts["Leased"] ?? 0) + 1;
      } else if (st === "rented" || (st === "available" && lt === "rent")) {
        counts["For Rent"] = (counts["For Rent"] ?? 0) + 1;
      } else if (st === "reserved" || st === "sold" || st === "inactive") {
        counts["Reserved / Sold"] = (counts["Reserved / Sold"] ?? 0) + 1;
      } else {
        counts["For Sale"] = (counts["For Sale"] ?? 0) + 1;
      }
    });

    const total = properties.length;
    const palette: Record<string, string> = {
      "For Sale": "#10b981",
      "For Rent": "#3b82f6",
      Leased: "#f59e0b",
      "Reserved / Sold": "#8b5cf6",
    };

    return Object.entries(counts).map(([name, count]) => ({
      name,
      count,
      color: palette[name] || "#64748b",
      pct: total > 0 ? ((count / total) * 100).toFixed(0) : "0",
    }));
  }, [properties]);

  /* ─── Chart 3: Leads by Source Donut ─── */
  const sourceFilteredLeads = useMemo(() => {
    if (sourceScope === "all") return leads;
    const now = new Date();
    return leads.filter((l) => {
      const dt = new Date(l.created_at);
      return !Number.isNaN(dt.getTime()) && dt.getMonth() === now.getMonth() && dt.getFullYear() === now.getFullYear();
    });
  }, [leads, sourceScope]);

  const leadsBySourceSlices = useMemo(() => {
    const map = new Map<string, number>();
    sourceFilteredLeads.forEach((l) => {
      const src = (l.source || "Other").trim() || "Other";
      map.set(src, (map.get(src) || 0) + 1);
    });
    const sorted = Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
    const top = sorted.slice(0, 3);
    const othersCount = sorted.slice(3).reduce((sum, [, c]) => sum + c, 0);
    if (othersCount > 0) {
      top.push(["Others", othersCount]);
    }
    if (top.length === 0) {
      return [
        { name: "Website", count: 0, color: "#3b82f6", pct: "0" },
        { name: "Referral", count: 0, color: "#10b981", pct: "0" },
        { name: "Walk-in", count: 0, color: "#f59e0b", pct: "0" },
        { name: "Others", count: 0, color: "#8b5cf6", pct: "0" },
      ];
    }
    const palette = ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6"];
    const total = sourceFilteredLeads.length;
    return top.map(([name, count], idx) => ({
      name,
      count,
      color: palette[idx % palette.length]!,
      pct: total > 0 ? String(Math.round((count / total) * 100)) : "0",
    }));
  }, [sourceFilteredLeads]);

  /* ─── Bottom 3 Activity Feeds (Strict Live Data) ─── */
  const recentLeadsList = useMemo(
    () =>
      [...leads]
        .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
        .slice(0, 4),
    [leads]
  );

  const upcomingVisitsList = useMemo(
    () =>
      [...siteVisits]
        .filter((v) => !["cancelled", "no-show"].includes(String(v.status || "").toLowerCase()))
        .sort((a, b) => {
          const aTime = new Date(a.scheduled_start || a.created_at).getTime();
          const bTime = new Date(b.scheduled_start || b.created_at).getTime();
          return bTime - aTime;
        })
        .slice(0, 3),
    [siteVisits]
  );

  const recentBookingsList = useMemo(
    () =>
      [...bookings]
        .sort(
          (a, b) =>
            new Date(b.booking_date || b.created_at).getTime() -
            new Date(a.booking_date || a.created_at).getTime()
        )
        .slice(0, 3),
    [bookings]
  );

  const emptyDonutColor = isDark ? "rgba(255, 255, 255, 0.08)" : "#e2e8f0";

  const renderSparkline = (stroke: string, gradId: string, path: string) => (
    <svg className="re-kpi-spark" viewBox="0 0 90 28" aria-hidden="true">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.35" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${path} L 90 28 L 0 28 Z`} fill={`url(#${gradId})`} />
      <path d={path} fill="none" stroke={stroke} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );

  return (
    <div className="real-estate-dashboard reh">
      <div className="reh-body">
        {/* ─── 1. Hero Banner (Find. Match. Sell.) ─── */}
        <section className="re-hero-banner" aria-labelledby="reh-title">
          {/* Architectural villa skyline SVG */}
          <div className="re-hero-art" aria-hidden="true">
            <svg viewBox="0 0 420 140" preserveAspectRatio="xMidYMax slice">
              <defs>
                <linearGradient id="reHeroSkyGlow" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.18" />
                  <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.16" />
                </linearGradient>
              </defs>
              <circle cx="305" cy="40" r="65" fill="url(#reHeroSkyGlow)" />
              <path
                d="M15 140 V92 H52 V70 H102 V46 H168 V74 H212 V34 H284 V62 H340 V80 H388 V140 Z"
                fill="rgba(15, 23, 42, 0.42)"
                stroke="rgba(148, 163, 184, 0.24)"
                strokeWidth="1.2"
              />
              <rect x="116" y="60" width="38" height="22" rx="2" fill="rgba(251, 191, 36, 0.65)" />
              <rect x="226" y="48" width="44" height="26" rx="2" fill="rgba(251, 191, 36, 0.72)" />
              <rect x="226" y="84" width="44" height="32" rx="2" fill="rgba(56, 189, 248, 0.35)" />
              <rect x="64" y="84" width="28" height="24" rx="2" fill="rgba(251, 191, 36, 0.5)" />
              <rect x="298" y="76" width="32" height="28" rx="2" fill="rgba(251, 191, 36, 0.48)" />
            </svg>
          </div>

          <div className="re-hero-left">
            <div className="re-hero-badges">
              <span className="re-hero-tag">
                <Home size={13} aria-hidden="true" />
                <span>Real Estate CRM</span>
              </span>
              <span className="re-hero-greeting">
                Welcome back, {profileName || user?.name || "User"}
              </span>
            </div>
            <h1 id="reh-title" className="re-hero-title">
              Find. <span className="re-hero-accent">Match. Sell.</span>
            </h1>
            <p className="re-hero-subtitle">
              {canOpenAgencyPortal
                ? "CRM Workspace — Complete Real Estate Lifecycle Management"
                : "Complete Real Estate Lifecycle Management"}
            </p>
          </div>

          <div className="re-hero-right">
            <div className="re-hero-date-pill" title="Current date">
              <Calendar size={14} aria-hidden="true" />
              <span>{currentDateFormatted}</span>
            </div>

            <div className="re-hero-actions">
              {canCreateLead && (
                <button
                  type="button"
                  className="re-hero-btn re-hero-btn-primary"
                  onClick={() => setIsLeadFormOpen(true)}
                >
                  <span>+ Create Lead</span>
                </button>
              )}
              {canCreateProperty && (
                <button
                  type="button"
                  className="re-hero-btn"
                  onClick={() => navigate(`${basePath}/properties`)}
                >
                  <span>Add Property</span>
                </button>
              )}
              {canScheduleVisit && (
                <button
                  type="button"
                  className="re-hero-btn"
                  onClick={() => navigate(`${basePath}/site-visits`)}
                >
                  <span>Schedule Visit</span>
                </button>
              )}
              {hasShortcuts && (
                <div className="reh-more" ref={moreRef}>
                  <button
                    type="button"
                    className="re-hero-btn re-hero-btn-icon"
                    aria-haspopup="menu"
                    aria-expanded={isMoreOpen}
                    aria-label="More shortcuts"
                    title="More shortcuts"
                    onClick={() => setIsMoreOpen((open) => !open)}
                  >
                    &#x22EF;
                  </button>

                  {isMoreOpen && (
                    <div className="ui-menu reh-more-menu" role="menu" aria-label="Shortcuts">
                      {canViewBookings && (
                        <button
                          type="button"
                          role="menuitem"
                          className="ui-menu-item"
                          onClick={() => goTo(`${basePath}/bookings`)}
                        >
                          <span>View Bookings</span>
                        </button>
                      )}
                      {canViewReports && (
                        <button
                          type="button"
                          role="menuitem"
                          className="ui-menu-item"
                          onClick={() => goTo(`${basePath}/reports`)}
                        >
                          <span>View Reports</span>
                        </button>
                      )}
                      {canOpenOwnerDashboard && (
                        <button
                          type="button"
                          role="menuitem"
                          className="ui-menu-item"
                          onClick={() => goTo(`${basePath}/owner-dashboard`)}
                        >
                          <span>Owner Dashboard</span>
                        </button>
                      )}
                      {canOpenAgencyPortal && (
                        <button
                          type="button"
                          role="menuitem"
                          className="ui-menu-item"
                          onClick={() => goTo("/agency/dashboard")}
                        >
                          <span>Agency Portal</span>
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </section>

        {/* ─── 2. Top 5 KPI Cards (Total Leads, Active Properties, Bookings, Won Deals, Revenue) ─── */}
        <section className="re-kpi-strip" aria-label="Key real estate metrics">
          <div
            className="re-kpi-card tone-blue"
            role="button"
            tabIndex={0}
            onClick={() => navigate(`${basePath}/leads`)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(`${basePath}/leads`)}
          >
            <div className="re-kpi-head">
              <div className="re-kpi-icon tone-blue" aria-hidden="true">
                <Users size={18} />
              </div>
              <div className="re-kpi-info">
                <span className="re-kpi-label">Total Leads</span>
                <div className="re-kpi-value">{summary ? totalLeadsCount.toLocaleString("en-IN") : "—"}</div>
              </div>
            </div>
            <div className="re-kpi-foot">
              <span className="re-kpi-sub tone-blue">{qualifiedLeadsCount} qualified</span>
              {renderSparkline("#38bdf8", "reSparkBlue", "M2 24 C20 22, 34 15, 52 17 C68 18, 76 6, 88 5")}
            </div>
          </div>

          <div
            className="re-kpi-card tone-emerald"
            role="button"
            tabIndex={0}
            onClick={() => navigate(`${basePath}/properties`)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(`${basePath}/properties`)}
          >
            <div className="re-kpi-head">
              <div className="re-kpi-icon tone-emerald" aria-hidden="true">
                <Home size={18} />
              </div>
              <div className="re-kpi-info">
                <span className="re-kpi-label">Active Properties</span>
                <div className="re-kpi-value">{summary ? activePropertiesCount.toLocaleString("en-IN") : "—"}</div>
              </div>
            </div>
            <div className="re-kpi-foot">
              <span className="re-kpi-sub tone-emerald">of {totalPropertiesCount} total</span>
              {renderSparkline("#34d399", "reSparkGreen", "M2 23 C20 19, 36 22, 52 14 C68 9, 76 11, 88 4")}
            </div>
          </div>

          <div
            className="re-kpi-card tone-purple"
            role="button"
            tabIndex={0}
            onClick={() => navigate(`${basePath}/bookings`)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(`${basePath}/bookings`)}
          >
            <div className="re-kpi-head">
              <div className="re-kpi-icon tone-purple" aria-hidden="true">
                <CalendarCheck size={18} />
              </div>
              <div className="re-kpi-info">
                <span className="re-kpi-label">Bookings</span>
                <div className="re-kpi-value">{summary ? totalBookingsCount.toLocaleString("en-IN") : "—"}</div>
              </div>
            </div>
            <div className="re-kpi-foot">
              <span className="re-kpi-sub tone-purple">{confirmedBookingsCount} confirmed</span>
              {renderSparkline("#c084fc", "reSparkPurple", "M2 25 C22 23, 38 18, 54 15 C70 12, 78 8, 88 5")}
            </div>
          </div>

          <div
            className="re-kpi-card tone-amber"
            role="button"
            tabIndex={0}
            onClick={() => navigate(`${basePath}/deals`)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(`${basePath}/deals`)}
          >
            <div className="re-kpi-head">
              <div className="re-kpi-icon tone-amber" aria-hidden="true">
                <Handshake size={18} />
              </div>
              <div className="re-kpi-info">
                <span className="re-kpi-label">Won Deals</span>
                <div className="re-kpi-value">{summary ? wonDealsCount.toLocaleString("en-IN") : "—"}</div>
              </div>
            </div>
            <div className="re-kpi-foot">
              <span className="re-kpi-sub tone-amber">{openDealsCount} open pipeline</span>
              {renderSparkline("#fbbf24", "reSparkAmber", "M2 24 C24 20, 38 14, 54 16 C70 16, 78 7, 88 4")}
            </div>
          </div>

          <div
            className="re-kpi-card tone-cyan"
            role="button"
            tabIndex={0}
            title={formatFullINR(wonRevenueVal)}
            onClick={() => navigate(`${basePath}/payments`)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(`${basePath}/payments`)}
          >
            <div className="re-kpi-head">
              <div className="re-kpi-icon tone-cyan" aria-hidden="true">
                <IndianRupee size={18} />
              </div>
              <div className="re-kpi-info">
                <span className="re-kpi-label">Revenue</span>
                <div className="re-kpi-value">{summary ? formatCompactINR(wonRevenueVal) : "—"}</div>
              </div>
            </div>
            <div className="re-kpi-foot">
              <span className="re-kpi-sub tone-cyan">{siteVisitsCount} site visits</span>
              {renderSparkline("#22d3ee", "reSparkCyan", "M2 24 C22 21, 40 16, 56 12 C70 9, 78 6, 88 3")}
            </div>
          </div>
        </section>

        {/* ─── 3. Signature 3-Card Insights Row (Sales Trend, Property Status, Leads by Source) ─── */}
        <section className="re-charts-row" aria-label="Real estate analytics">
          {/* Sales Trend */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <TrendingUp size={16} className="re-icon-accent tone-blue" aria-hidden="true" />
                <h2 className="re-panel-heading">Sales Trend</h2>
              </div>
              <select
                aria-label="Sales trend timeframe"
                className="re-period-select"
                value={trendMonths}
                onChange={(e) => setTrendMonths(Number(e.target.value) as 6 | 12)}
              >
                <option value={6}>Last 6 Months</option>
                <option value={12}>Last 12 Months</option>
              </select>
            </div>

            <div className="re-trend-chips">
              <span className="re-trend-chip leads">
                <span className="dot" />
                <span>{periodLeadsCount} Leads</span>
              </span>
              <span className="re-trend-chip bookings">
                <span className="dot" />
                <span>{periodBookingsCount} Bookings</span>
              </span>
            </div>

            <Suspense fallback={<div style={{ height: 175 }} />}>
              <RealEstateSalesTrendChart data={salesTrendData} isDark={isDark} />
            </Suspense>
          </div>

          {/* Property Status */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <Building2 size={16} className="re-icon-accent tone-emerald" aria-hidden="true" />
                <h2 className="re-panel-heading">Property Status</h2>
              </div>
              <Link to={`${basePath}/properties`} className="re-view-all">
                View All &rarr;
              </Link>
            </div>

            <div className="re-donut-layout">
              <div className="re-donut-box">
                <Suspense fallback={<div style={{ height: 168 }} />}>
                  <RealEstateDonut
                    data={propertyStatusSlices}
                    noun="Properties"
                    emptyColor={emptyDonutColor}
                    onSelect={() => navigate(`${basePath}/properties`)}
                  />
                </Suspense>
                <div className="re-donut-center" onClick={() => navigate(`${basePath}/properties`)}>
                  <div className="re-donut-num">{totalPropertiesCount}</div>
                  <div className="re-donut-sub">Properties</div>
                </div>
              </div>

              <div className="re-donut-legend">
                {propertyStatusSlices.map((item) => (
                  <button
                    key={item.name}
                    type="button"
                    className="re-legend-row"
                    onClick={() => navigate(`${basePath}/properties`)}
                  >
                    <span className="re-legend-left">
                      <span className="re-legend-dot" style={{ backgroundColor: item.color }} />
                      <span className="re-legend-name">{item.name}</span>
                    </span>
                    <span className="re-legend-val">{item.count}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Leads by Source */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <Users size={16} className="re-icon-accent tone-purple" aria-hidden="true" />
                <h2 className="re-panel-heading">Leads by Source</h2>
              </div>
              <select
                aria-label="Leads source period"
                className="re-period-select"
                value={sourceScope}
                onChange={(e) => setSourceScope(e.target.value as "all" | "month")}
              >
                <option value="all">All Time</option>
                <option value="month">This Month</option>
              </select>
            </div>

            <div className="re-donut-layout">
              <div className="re-donut-box">
                <Suspense fallback={<div style={{ height: 168 }} />}>
                  <RealEstateDonut
                    data={leadsBySourceSlices}
                    noun="Leads"
                    emptyColor={emptyDonutColor}
                    onSelect={() => navigate(`${basePath}/leads`)}
                  />
                </Suspense>
                <div className="re-donut-center" onClick={() => navigate(`${basePath}/leads`)}>
                  <div className="re-donut-num">{sourceFilteredLeads.length}</div>
                  <div className="re-donut-sub">Leads</div>
                </div>
              </div>

              <div className="re-donut-legend">
                {leadsBySourceSlices.map((item) => (
                  <button
                    key={item.name}
                    type="button"
                    className="re-legend-row"
                    onClick={() => navigate(`${basePath}/leads`)}
                  >
                    <span className="re-legend-left">
                      <span className="re-legend-dot" style={{ backgroundColor: item.color }} />
                      <span className="re-legend-name">{item.name}</span>
                    </span>
                    <span className="re-legend-val">{item.pct}%</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* ─── 4. Signature 3-Card Activity Feed Row (Recent Leads, Upcoming Site Visits, Recent Bookings) ─── */}
        <section className="re-feeds-row" aria-label="Recent activity feeds">
          {/* Recent Leads */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <Users size={16} className="re-icon-accent tone-blue" aria-hidden="true" />
                <h2 className="re-panel-heading">Recent Leads</h2>
              </div>
              <Link to={`${basePath}/leads`} className="re-view-all">
                View All &rarr;
              </Link>
            </div>
            <div className="re-feed-list">
              {recentLeadsList.length === 0 ? (
                <div className="re-feed-empty">
                  No leads found. <Link to={`${basePath}/leads`}>Add Lead</Link>
                </div>
              ) : (
                recentLeadsList.map((lead, idx) => {
                  const avatarTones = ["tone-blue", "tone-purple", "tone-cyan", "tone-emerald"];
                  const statusRaw = String(lead.status || "New");
                  const statusCls = statusRaw.toLowerCase().replace(/\s+/g, "-");
                  return (
                    <Link
                      key={lead.id}
                      to={`${basePath}/leads/${lead.id}`}
                      className="re-feed-row"
                    >
                      <span className={`re-lead-avatar ${avatarTones[idx % avatarTones.length]}`}>
                        {getInitials(lead.full_name)}
                      </span>
                      <div className="re-feed-main">
                        <div className="re-feed-title">{lead.full_name}</div>
                        <div className="re-feed-sub">{lead.source || "Direct"}</div>
                      </div>
                      <div className="re-feed-right">
                        <span className={`re-pill pill-${statusCls}`}>{statusRaw}</span>
                        <span className="re-feed-date">{formatShortDate(lead.created_at)}</span>
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
          </div>

          {/* Upcoming Site Visits */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <Calendar size={16} className="re-icon-accent tone-purple" aria-hidden="true" />
                <h2 className="re-panel-heading">Upcoming Site Visits</h2>
              </div>
              <Link to={`${basePath}/site-visits`} className="re-view-all">
                View All &rarr;
              </Link>
            </div>
            <div className="re-feed-list">
              {upcomingVisitsList.length === 0 ? (
                <div className="re-feed-empty">
                  No upcoming site visits. <Link to={`${basePath}/site-visits`}>Schedule</Link>
                </div>
              ) : (
                upcomingVisitsList.map((visit) => {
                  const statusRaw = String(visit.status || "Scheduled");
                  const statusCls = statusRaw.toLowerCase().replace(/\s+/g, "-");
                  return (
                    <Link
                      key={visit.id}
                      to={`${basePath}/site-visits`}
                      className="re-feed-row"
                    >
                      <span className="re-prop-thumb tone-blue" aria-hidden="true">
                        <MapPin size={16} />
                      </span>
                      <div className="re-feed-main">
                        <div className="re-feed-title">
                          {visit.property_name || visit.customer_name || visit.buyer_name || "Site Visit"}
                        </div>
                        <div className="re-feed-sub">
                          {formatVisitSchedule(visit.scheduled_start)}
                        </div>
                      </div>
                      <div className="re-feed-right">
                        <span className={`re-pill pill-${statusCls}`}>{statusRaw}</span>
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
          </div>

          {/* Recent Bookings */}
          <div className="re-panel-card">
            <div className="re-panel-head">
              <div className="re-card-title-group">
                <CheckCircle2 size={16} className="re-icon-accent tone-emerald" aria-hidden="true" />
                <h2 className="re-panel-heading">Recent Bookings</h2>
              </div>
              <Link to={`${basePath}/bookings`} className="re-view-all">
                View All &rarr;
              </Link>
            </div>
            <div className="re-feed-list">
              {recentBookingsList.length === 0 ? (
                <div className="re-feed-empty">
                  No bookings yet. <Link to={`${basePath}/bookings`}>Create Booking</Link>
                </div>
              ) : (
                recentBookingsList.map((bk) => {
                  const statusRaw = String(bk.status || "Pending");
                  const statusCls = statusRaw.toLowerCase().replace(/\s+/g, "-");
                  return (
                    <Link
                      key={bk.id}
                      to={`${basePath}/bookings`}
                      className="re-feed-row"
                    >
                      <span className="re-prop-thumb tone-emerald" aria-hidden="true">
                        <Building2 size={16} />
                      </span>
                      <div className="re-feed-main">
                        <div className="re-feed-title">
                          {bk.property_name || bk.buyer_name}
                        </div>
                        <div className="re-feed-sub">
                          {bk.buyer_name} &bull; {formatShortDate(bk.booking_date || bk.created_at)}
                        </div>
                      </div>
                      <div className="re-feed-right">
                        <span className={`re-pill pill-${statusCls}`}>{statusRaw}</span>
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
          </div>
        </section>

        {/* ─── 5. Portfolio Directory, Tasks & Bar Breakdowns (Preserved Live Overview) ─── */}
        <div className="reh-row reh-row--secondary">
          <RealEstatePortfolio summary={summary} />
          <RealEstateTasksCard summary={summary} />
        </div>

        <section className="reh-section" aria-labelledby="reh-breakdown-title">
          <div className="reh-section-head">
            <h2 id="reh-breakdown-title" className="reh-section-title">Breakdown</h2>
            <p className="reh-section-note">Select a bar or row to open the matching list.</p>
          </div>
          <div className="reh-analytics">
            {summary ? (
              <DashboardCharts summary={summary} variant="bars" />
            ) : (
              [1, 2, 3].map((i) => (
                <div key={i} className="ui-card reh-panel-skeleton" aria-hidden="true">
                  <span className="reh-skel reh-skel--label" />
                  <span className="reh-skel reh-skel--bar" />
                  <span className="reh-skel reh-skel--bar" />
                  <span className="reh-skel reh-skel--bar" />
                </div>
              ))
            )}
          </div>
        </section>

        <section className="reh-section" aria-labelledby="reh-recent-title">
          <div className="reh-section-head">
            <h2 id="reh-recent-title" className="reh-section-title">Recent</h2>
          </div>
          <div className="reh-bottom">
            <section className="ui-card reh-activity">
              <div className="ui-card-head">
                <h3 className="ui-card-title">Recent activity</h3>
                {activities.length > 0 && (
                  <span className="ui-card-meta ui-num">Latest {activities.length}</span>
                )}
              </div>
              {activities.length === 0 ? (
                <div className="reh-activity-empty">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="12" cy="12" r="9" />
                    <path d="M12 7v5l3 2" />
                  </svg>
                  <p>No recent activity found.</p>
                </div>
              ) : (
                <ol className="reh-activity-list">
                  {activities.map((act) => {
                    const cut = act.description.indexOf(": ");
                    const head = cut > 0 ? act.description.slice(0, cut) : act.description;
                    const detail = cut > 0 ? act.description.slice(cut + 2) : "";
                    const timeCut = act.timestamp.lastIndexOf(", ");
                    const day = timeCut > 0 ? act.timestamp.slice(0, timeCut) : act.timestamp;
                    const clock = timeCut > 0 ? act.timestamp.slice(timeCut + 2) : "";
                    return (
                      <li key={act.id} className="reh-activity-item">
                        <span className="reh-activity-marker" aria-hidden="true" />
                        <div className="reh-activity-text">
                          <p className="reh-activity-head" title={act.description}>{head}</p>
                          {detail && <p className="reh-activity-detail">{detail}</p>}
                        </div>
                        {act.timestamp && (
                          <span className="reh-activity-time ui-num">
                            <span>{day}</span>
                            {clock && <span className="reh-activity-clock">{clock}</span>}
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ol>
              )}
            </section>

            <div className="reh-users">
              <RecentUsers users={users} variant="compact" />
            </div>
          </div>
        </section>
      </div>

      {/* Lead Form Modal */}
      {isLeadFormOpen && (
        <LeadFormModal
          onClose={() => setIsLeadFormOpen(false)}
          onSuccess={() => {
            setIsLeadFormOpen(false);
            loadAll();
          }}
        />
      )}
    </div>
  );
}
