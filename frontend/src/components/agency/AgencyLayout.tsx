import { Fragment, Suspense, useCallback, useEffect, useRef, useState } from "react";
import RouteLoader from "../common/RouteLoader";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import axios from "axios";
import {
  isAgencyLoggedIn,
  hasDedicatedAgencyToken,
  hasPaidAgencyCrmSession,
  hasSessionScopedAgencyAuth,
  getAgencyAccessToken,
  getAgencyMe,
  getAgencyMember,
  getCachedAgencyActorMe,
  updateCachedAgencyActorMe,
  agencyLogout,
} from "../../services/agencyAuthService";
import { signOutAndRedirect } from "../../services/authSession";
import { agencyListNotifications } from "../../services/agencyCollaborationService";
import type { AgencyActorMeResponse } from "../../types/agency";
import { useTheme } from "../../context/ThemeContext";
import { AGENCY_ACTIVITY_EVENT } from "../../hooks/useLiveRefresh";
import ProfileDropdown from "../common/ProfileDropdown";
import {
  BuildingIcon,
  BellIcon,
  LogOutIcon,
  MenuIcon,
  XIcon,
  SunIcon,
  MoonIcon,
  ChevronRightIcon,
} from "../common/SupportPortalIcons";
import {
  LayoutDashboard,
  Building2,
  Users,
  ClipboardList,
  CalendarCheck,
  Tag,
  KeyRound,
  Handshake,
  Wallet,
  UsersRound,
  Bell,
  Sparkles,
  Briefcase,
} from "lucide-react";
import { isPaidAgencyWorkspaceMode } from "../../utils/paidAgencyDashboard";
import { AGENCY_CRM_WORKSPACE_PATH } from "../../utils/agencyCrmWorkspace";
import { useAgencySidebarCounts } from "../../hooks/useAgencySidebarCounts";
import { getAgencyNavBadge } from "../../utils/agencySidebarCounts";
import "./AgencyLayout.css";
import "./AgencyPremium.css";
import "./AgencySidebarBadges.css";

type AgencyAuthStatus = "initializing" | "authenticated" | "unauthenticated" | "error";

/** Must match the sidebar's off-canvas breakpoint in AgencyLayout.css. */
const MOBILE_DRAWER_MAX_WIDTH = 768;
/** Remembers the desktop rail/expanded choice between visits (display preference only). */
const SIDEBAR_COLLAPSED_KEY = "scuilone_agency_sidebar_collapsed";
/** Sidebar icons share one size and stroke so the rail reads as a single set. */
const NAV_ICON = { size: 18, strokeWidth: 1.9, "aria-hidden": true } as const;
/** A route change or a return to the tab re-reads the unread badge only if it is older than this. */
const UNREAD_MIN_GAP_MS = 10000;

function readInitialSidebarCollapsed(): boolean {
  if (window.innerWidth <= 1024) return true;
  try {
    return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "1";
  } catch {
    return false;
  }
}

export default function AgencyLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { theme, setTheme, toggleTheme } = useTheme();
  const contentRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    contentRef.current?.scrollTo({ top: 0 });
  }, [location.pathname]);

  const [agencyMe, setAgencyMe] = useState<AgencyActorMeResponse | null>(() =>
    getCachedAgencyActorMe()
  );
  const [authStatus, setAuthStatus] = useState<AgencyAuthStatus>(() =>
    isAgencyLoggedIn() ? "initializing" : "unauthenticated"
  );
  const [authErrorMessage, setAuthErrorMessage] = useState<string>("");
  const [activeHeaderModal, setActiveHeaderModal] = useState<"profile" | "settings" | null>(null);
  const [isCollapsed, setIsCollapsed] = useState<boolean>(readInitialSidebarCollapsed);

  const toggleSidebar = useCallback(() => {
    setIsCollapsed((prev) => {
      const next = !prev;
      if (window.innerWidth > 1024) {
        try {
          localStorage.setItem(SIDEBAR_COLLAPSED_KEY, next ? "1" : "0");
        } catch {
          /* ignore storage errors */
        }
      }
      return next;
    });
  }, []);

  // Phones: Escape closes the open drawer.
  useEffect(() => {
    if (isCollapsed) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && window.innerWidth <= MOBILE_DRAWER_MAX_WIDTH) setIsCollapsed(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isCollapsed]);

  // On phones the sidebar is an off-canvas drawer: close it once a destination is chosen.
  useEffect(() => {
    if (window.innerWidth <= MOBILE_DRAWER_MAX_WIDTH) setIsCollapsed(true);
  }, [location.pathname]);

  const activeToken = getAgencyAccessToken();
  const isDedicatedAgency = hasDedicatedAgencyToken();
  const agencyMember = isDedicatedAgency ? getAgencyMember() : null;

  let crmStoredUser: Record<string, unknown> | null = null;
  if (!isDedicatedAgency) {
    try {
      const crmStorage = sessionStorage.getItem("access_token") ? sessionStorage : localStorage;
      const rawUser = crmStorage.getItem("user");
      crmStoredUser = rawUser ? (JSON.parse(rawUser) as Record<string, unknown>) : null;
    } catch {
      crmStoredUser = null;
    }
  }

  const profileDisplayName =
    agencyMember?.full_name ||
    (typeof crmStoredUser?.full_name === "string" && crmStoredUser.full_name) ||
    (typeof crmStoredUser?.name === "string" && crmStoredUser.name) ||
    agencyMe?.display_name ||
    agencyMe?.email ||
    "Agency User";
  const profileEmail =
    agencyMe?.email ||
    agencyMember?.email ||
    (typeof crmStoredUser?.email === "string" ? crmStoredUser.email : "") ||
    "";

  const getInitials = (name: string) => {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    const first = parts[0];
    const second = parts[1];
    if (first && second && first[0] && second[0]) {
      return (first[0] + second[0]).toUpperCase();
    }
    return name.slice(0, 2).toUpperCase() || "A";
  };

  const [unreadNotifCount, setUnreadNotifCount] = useState<number>(0);
  const sidebarCounts = useAgencySidebarCounts(
    authStatus === "authenticated" && isAgencyLoggedIn() ? agencyMe?.agency_id || null : null
  );

  const layoutMountedRef = useRef(true);
  useEffect(() => {
    layoutMountedRef.current = true;
    return () => {
      layoutMountedRef.current = false;
    };
  }, []);
  const fetchUnreadCountRef = useRef<() => Promise<void>>(async () => {});

  // Newest unread notification seen by the poll below (undefined = not polled yet).
  const latestUnreadSeenRef = useRef<{ id: string; at: number } | null | undefined>(undefined);

  // One unread request at a time: the timer, a focus event, a route change and a
  // "notifications updated" event can all land together. Only the last of these means
  // the count itself just changed (something was marked read), so only it asks for a
  // follow-up when a request is already in flight; the others simply use that answer.
  const unreadInFlightRef = useRef(false);
  const unreadAgainRef = useRef(false);
  const unreadLastAtRef = useRef(0);

  const fetchUnreadCount = useCallback(async (options?: { afterChange?: boolean; minGapMs?: number }) => {
    if (!isAgencyLoggedIn()) return;
    if (unreadInFlightRef.current) {
      if (options?.afterChange) unreadAgainRef.current = true;
      return;
    }
    if (options?.minGapMs && Date.now() - unreadLastAtRef.current < options.minGapMs) return;
    unreadInFlightRef.current = true;
    try {
      const res = await agencyListNotifications(true, { skip: 0, limit: 1 });
      // Tell open screens when something new arrived, so they refresh from the
      // server without each running its own timer. Never fired on the first poll
      // or when the newest unread item merely changed because one was read.
      const newest = Array.isArray(res.items) ? res.items[0] : undefined;
      const newestAt = newest?.created_at ? new Date(newest.created_at).getTime() : NaN;
      const seen = latestUnreadSeenRef.current;
      const current = newest?.id ? { id: newest.id, at: Number.isFinite(newestAt) ? newestAt : 0 } : null;
      if (seen !== undefined && current && current.id !== seen?.id && current.at >= (seen?.at ?? 0)) {
        window.dispatchEvent(new CustomEvent(AGENCY_ACTIVITY_EVENT));
      }
      if (current || seen === undefined) latestUnreadSeenRef.current = current;
      setUnreadNotifCount(
        typeof res.unread_count === "number"
          ? res.unread_count
          : typeof res.total === "number"
            ? res.total
            : res.items?.length || 0
      );
    } catch {
      // The badge keeps its last value; the next poll tries again.
    } finally {
      unreadInFlightRef.current = false;
      unreadLastAtRef.current = Date.now();
      if (unreadAgainRef.current) {
        unreadAgainRef.current = false;
        if (layoutMountedRef.current) void fetchUnreadCountRef.current();
      }
    }
  }, []);
  fetchUnreadCountRef.current = fetchUnreadCount;

  // Refresh the badge when the agent moves to another screen, unless it was read
  // a moment ago (returning to the tab and navigating often happen together).
  useEffect(() => {
    void fetchUnreadCount({ minGapMs: UNREAD_MIN_GAP_MS });
  }, [fetchUnreadCount, location.pathname]);

  useEffect(() => {
    const handleNotifUpdate = () => {
      void fetchUnreadCount({ afterChange: true });
    };
    const handleVisibilityOrFocus = () => {
      if (document.visibilityState === "visible") {
        void fetchUnreadCount({ minGapMs: UNREAD_MIN_GAP_MS });
      }
    };
    window.addEventListener("agency:notifications-updated", handleNotifUpdate);
    window.addEventListener("focus", handleVisibilityOrFocus);
    document.addEventListener("visibilitychange", handleVisibilityOrFocus);
    const interval = setInterval(() => {
      if (document.visibilityState === "visible") {
        // Skipped when a route change or a return to the tab read it a moment ago.
        void fetchUnreadCount({ minGapMs: UNREAD_MIN_GAP_MS });
      }
    }, 30000);
    return () => {
      window.removeEventListener("agency:notifications-updated", handleNotifUpdate);
      window.removeEventListener("focus", handleVisibilityOrFocus);
      document.removeEventListener("visibilitychange", handleVisibilityOrFocus);
      clearInterval(interval);
    };
  }, [fetchUnreadCount]);

  const verifyAgencySession = useCallback(async (signal?: AbortSignal) => {
    if (!isAgencyLoggedIn()) {
      setAgencyMe(null);
      setAuthStatus("unauthenticated");
      return;
    }

    try {
      const me = await getAgencyMe(signal);
      if (signal?.aborted) return;
      setAgencyMe(me);
      updateCachedAgencyActorMe(me);
      setAuthErrorMessage("");
      setAuthStatus("authenticated");
    } catch (err: any) {
      if (
        signal?.aborted ||
        axios.isCancel(err) ||
        err?.code === "ERR_CANCELED" ||
        err?.name === "CanceledError" ||
        err?.name === "AbortError"
      ) {
        return;
      }

      const status = err?.response?.status;
      if (status === 401) {
        agencyLogout({ includePaidCrm: false });
        setAgencyMe(null);
        setAuthStatus("unauthenticated");
        return;
      }

      // Preserve the agency session on temporary 403/404/500, network failures, or offline states.
      if (getCachedAgencyActorMe() || isAgencyLoggedIn()) {
        setAuthStatus("authenticated");
      } else {
        setAuthErrorMessage(
          err?.response?.data?.detail ||
          "Unable to verify your agency session right now due to a temporary server or network error."
        );
        setAuthStatus("error");
      }
    }
  }, []);

  useEffect(() => {
    const cached = getCachedAgencyActorMe();
    if (cached) {
      setAgencyMe(cached);
      setAuthStatus("authenticated");
    } else {
      setAuthStatus(isAgencyLoggedIn() ? "initializing" : "unauthenticated");
    }
    const controller = new AbortController();
    void verifyAgencySession(controller.signal);
    return () => {
      controller.abort();
    };
  }, [activeToken, verifyAgencySession]);

  useEffect(() => {
    const handleAuthChange = (e?: Event) => {
      if (e instanceof StorageEvent) {
        // Tab-scoped sessions live in sessionStorage; cross-tab localStorage StorageEvents
        // must never override or log out a tab holding its own sessionStorage session.
        if (hasSessionScopedAgencyAuth()) {
          return;
        }
        // Only react to storage events on dedicated agency auth keys when using localStorage fallback.
        if (e.key && !e.key.startsWith("scuilone_agency_")) {
          return;
        }
      }
      if (!isAgencyLoggedIn()) {
        setAgencyMe(null);
        setAuthStatus("unauthenticated");
        return;
      }
      const cached = getCachedAgencyActorMe();
      if (cached) {
        setAgencyMe(cached);
        setAuthStatus("authenticated");
      }
      void verifyAgencySession();
    };

    window.addEventListener("agency:auth-changed", handleAuthChange);
    window.addEventListener("storage", handleAuthChange);
    return () => {
      window.removeEventListener("agency:auth-changed", handleAuthChange);
      window.removeEventListener("storage", handleAuthChange);
    };
  }, [verifyAgencySession]);

  const handleLogout = async () => {
    const isPaidCrm = hasPaidAgencyCrmSession();
    const logoutScope = hasSessionScopedAgencyAuth() ? "session" : "all";
    if (isPaidCrm) {
      await signOutAndRedirect();
    }
    agencyLogout({ includePaidCrm: isPaidCrm, scope: logoutScope });
    setAgencyMe(null);
    setAuthStatus("unauthenticated");
    navigate(isPaidCrm ? "/login" : "/agency/login", { replace: true });
  };

  if (authStatus === "unauthenticated" || !isAgencyLoggedIn()) {
    return <Navigate to="/agency/login" state={{ from: location }} replace />;
  }

  if (authStatus === "initializing") {
    return (
      <div className={`agency-layout agency-boot ${theme}`}>
        <div className="agency-boot-card" role="status">
          <span className="agency-boot-mark" aria-hidden="true">
            <BuildingIcon size={22} />
          </span>
          <span className="agency-boot-text">Verifying agency workspace session...</span>
          <span className="agency-boot-bar" aria-hidden="true" />
        </div>
      </div>
    );
  }

  if (authStatus === "error") {
    return (
      <div className={`agency-layout agency-boot ${theme}`}>
        <div role="alert" className="agency-card agency-boot-error">
          <h2>Unable to Load Workspace</h2>
          <p>{authErrorMessage || "Could not load your agency profile."}</p>
          <div className="agency-boot-actions">
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => {
                setAuthStatus("initializing");
                void verifyAgencySession();
              }}
            >
              Retry
            </button>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={handleLogout}
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>
    );
  }

  // The CRM Workspace belongs to paid agencies signed in with their own CRM session.
  // The route guard asks the server again before opening it.
  const showCrmWorkspace =
    isPaidAgencyWorkspaceMode(agencyMe?.operating_mode, isDedicatedAgency) &&
    hasPaidAgencyCrmSession();

  const navItems = [
    {
      name: "Dashboard",
      path: "/agency/dashboard",
      section: "Overview",
      icon: <LayoutDashboard {...NAV_ICON} />,
    },
    ...(showCrmWorkspace
      ? [
          {
            name: "CRM Workspace",
            path: AGENCY_CRM_WORKSPACE_PATH,
            icon: <Briefcase {...NAV_ICON} />,
          },
        ]
      : []),
    {
      name: "Shared Properties",
      path: "/agency/properties",
      section: "Sales pipeline",
      icon: <Building2 {...NAV_ICON} />,
    },
    {
      name: "Leads & Clients",
      path: "/agency/leads",
      icon: <Users {...NAV_ICON} />,
    },
    {
      name: "Requirements & Matches",
      path: "/agency/requirements",
      icon: <ClipboardList {...NAV_ICON} />,
    },
    {
      name: "Site Visits",
      path: "/agency/site-visits",
      icon: <CalendarCheck {...NAV_ICON} />,
    },
    {
      name: "Property Offers",
      path: "/agency/offers",
      icon: <Tag {...NAV_ICON} />,
    },
    {
      name: "Bookings",
      path: "/agency/bookings",
      icon: <KeyRound {...NAV_ICON} />,
    },
    {
      name: "Company Connections",
      path: "/agency/connections",
      section: "Partners & finance",
      icon: <Handshake {...NAV_ICON} />,
    },
    {
      name: "Commissions",
      path: "/agency/commissions",
      icon: <Wallet {...NAV_ICON} />,
    },
    {
      name: "Team Members",
      path: "/agency/team",
      icon: <UsersRound {...NAV_ICON} />,
    },
    {
      name: "Notifications",
      path: "/agency/notifications",
      section: "Account",
      icon: <Bell {...NAV_ICON} />,
    },
    {
      name: "Upgrade Plan",
      path: "/agency/upgrade",
      icon: <Sparkles {...NAV_ICON} />,
    },
  ];

  // Top-bar breadcrumb: the section and name of the screen that is open.
  let activeNavSection = "";
  let activeNavName = "";
  {
    let runningSection = "";
    for (const item of navItems) {
      if (item.section) runningSection = item.section;
      if (location.pathname === item.path || location.pathname.startsWith(`${item.path}/`)) {
        activeNavSection = runningSection;
        activeNavName = item.name;
      }
    }
  }
  const profileInitials = getInitials(profileDisplayName);
  const brandInitials = agencyMe?.display_name ? getInitials(agencyMe.display_name) : "";
  const profileSubtitle = profileEmail || agencyMe?.role || "Agent";

  return (
    <div className={`agency-layout ${theme}`}>
      {/* Phone-only backdrop behind the open sidebar drawer */}
      {!isCollapsed && (
        <div className="agency-sidebar-scrim" aria-hidden="true" onClick={() => setIsCollapsed(true)} />
      )}
      {/* Sidebar */}
      <aside className={`agency-sidebar ${isCollapsed ? "collapsed" : ""}`} aria-label="Agency navigation">
        <div className="agency-sidebar-head">
          <Link
            to="/agency/dashboard"
            className="agency-brand"
            title={isCollapsed ? agencyMe?.display_name || "Agency Workspace" : undefined}
          >
            <div className="agency-brand-icon" aria-hidden="true">
              {brandInitials || <BuildingIcon size={20} />}
            </div>
            {!isCollapsed && (
              <div className="agency-brand-text">
                <span className="agency-brand-name">
                  {agencyMe?.display_name || "Agency Workspace"}
                </span>
                <span className="agency-brand-mode">
                  {agencyMe?.operating_mode === "free_external"
                    ? "Free Collaboration"
                    : "Paid Workspace"}
                </span>
              </div>
            )}
          </Link>
          {!isCollapsed && (
            <button
              type="button"
              className="agency-sidebar-close"
              onClick={() => setIsCollapsed(true)}
              aria-label="Close navigation"
            >
              <XIcon size={18} />
            </button>
          )}
        </div>

        <nav className="agency-sidebar-nav" aria-label="Agency sections">
          {navItems.map((item) => {
            const countBadge = getAgencyNavBadge(item.path, sidebarCounts);
            return (
              <Fragment key={item.path}>
                {item.section && (
                  <div className="agency-nav-section" role="presentation">
                    {isCollapsed ? null : item.section}
                  </div>
                )}
                <NavLink
                  to={item.path}
                  className={({ isActive }) =>
                    `agency-nav-item ${isActive ? "active" : ""}`
                  }
                  title={
                    countBadge
                      ? `${item.name}: ${countBadge.description}`
                      : isCollapsed
                        ? item.name
                        : undefined
                  }
                >
                  <span className="agency-nav-icon">{item.icon}</span>
                  {!isCollapsed && <span className="agency-nav-label">{item.name}</span>}
                  {countBadge && (
                    <span
                      className={`agency-nav-count is-${countBadge.tone}`}
                      aria-label={countBadge.description}
                    >
                      {countBadge.label}
                    </span>
                  )}
                  {item.path === "/agency/notifications" && unreadNotifCount > 0 && (
                    <span className="agency-nav-badge" aria-label={`${unreadNotifCount} unread`}>
                      {unreadNotifCount > 99 ? "99+" : unreadNotifCount}
                    </span>
                  )}
                </NavLink>
              </Fragment>
            );
          })}
        </nav>

        <div className="agency-sidebar-foot">
          <button
            type="button"
            className="agency-sidebar-profile"
            onClick={() => setActiveHeaderModal("profile")}
            title={isCollapsed ? `${profileDisplayName} — view profile` : "View my profile"}
            aria-label={`Signed in as ${profileDisplayName}. View profile`}
          >
            <span className="agency-sidebar-avatar" aria-hidden="true">{profileInitials}</span>
            {!isCollapsed && (
              <span className="agency-sidebar-profile-text">
                <span className="agency-sidebar-profile-name">{profileDisplayName}</span>
                <span className="agency-sidebar-profile-sub">{profileSubtitle}</span>
              </span>
            )}
          </button>
          <button
            type="button"
            className="agency-logout-btn"
            onClick={handleLogout}
            title={isCollapsed ? "Sign out" : undefined}
            aria-label="Sign out"
          >
            <LogOutIcon size={16} />
            {!isCollapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      {/* Main Container */}
      <div className="agency-main">
        <header className="agency-header">
          <div className="agency-header-left">
            <button
              type="button"
              className="agency-toggle-btn"
              onClick={toggleSidebar}
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!isCollapsed}
            >
              <MenuIcon size={20} />
            </button>
            <div className="agency-header-crumbs" aria-label="Current location">
              <span className="agency-header-crumb">{activeNavSection || "Agency portal"}</span>
              <span className="agency-header-crumb-sep" aria-hidden="true">
                <ChevronRightIcon size={14} />
              </span>
              <span className="agency-header-title">{activeNavName || "Agency Collaboration Portal"}</span>
            </div>
          </div>

          <div className="agency-header-right">
            {/* Notification Bell Button */}
            <button
              type="button"
              className={`agency-header-icon-btn ${location.pathname === "/agency/notifications" ? "active" : ""}`}
              onClick={() => navigate("/agency/notifications")}
              aria-label={`Notifications${unreadNotifCount > 0 ? `, ${unreadNotifCount} unread` : ""}`}
              title={unreadNotifCount > 0 ? `${unreadNotifCount} unread notification${unreadNotifCount > 1 ? "s" : ""}` : "Notifications"}
            >
              <BellIcon size={19} />
              {unreadNotifCount > 0 && (
                <span className="agency-header-notif-badge">
                  {unreadNotifCount > 99 ? "99+" : unreadNotifCount}
                </span>
              )}
            </button>

            {/* Theme Toggle Button (Light / Dark) */}
            <button
              type="button"
              className="agency-header-theme-btn"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            >
              {theme === "dark" ? <SunIcon size={18} /> : <MoonIcon size={18} />}
            </button>

            <span className="agency-header-divider" aria-hidden="true" />

            {/* Profile Dropdown Pill */}
            <ProfileDropdown
              displayName={profileDisplayName}
              subtitle={profileSubtitle}
              initials={profileInitials}
              badgeLabel={
                agencyMe?.agency_code ? `#${agencyMe.agency_code}` : undefined
              }
              onMyProfile={() => setActiveHeaderModal("profile")}
              onAccountSettings={() => setActiveHeaderModal("settings")}
              onSignOut={handleLogout}
              menuClassName="ag-profile-menu"
            />
          </div>
        </header>

        <main ref={contentRef} className="agency-content">
          <Suspense fallback={<RouteLoader inline />}>
            <Outlet context={{ agencyMe }} />
          </Suspense>
        </main>
      </div>

      {/* My Profile Modal */}
      {activeHeaderModal === "profile" && (
        <div
          className="agency-modal-backdrop"
          onClick={() => setActiveHeaderModal(null)}
        >
          <div
            className="agency-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="agency-profile-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="agency-modal-head">
              <h3 id="agency-profile-modal-title">My Profile</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                aria-label="Close profile dialog"
                onClick={() => setActiveHeaderModal(null)}
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <div className="agency-profile-hero">
                <div className="agency-profile-hero-avatar">
                  {profileDisplayName
                    .trim()
                    .split(/\s+/)
                    .slice(0, 2)
                    .map((p: string) => p[0]?.toUpperCase() || "")
                    .join("") || "A"}
                </div>
                <div className="agency-profile-hero-text">
                  <div className="agency-profile-hero-name">{profileDisplayName}</div>
                  <div className="agency-profile-hero-email">
                    {profileEmail || "—"}
                  </div>
                </div>
              </div>

              <div className="agency-profile-detail-grid">
                <div className="agency-profile-detail-item">
                  <span>Agency Name</span>
                  <strong>{agencyMe?.display_name || "Agency Workspace"}</strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Agency ID</span>
                  <strong>
                    {agencyMe?.agency_code ? `#${agencyMe.agency_code}` : "—"}
                  </strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Role</span>
                  <strong className="agency-profile-role">
                    {(agencyMe?.role || agencyMember?.role || "agency_agent").replace(/_/g, " ")}
                  </strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Workspace Mode</span>
                  <strong>
                    {agencyMe?.operating_mode === "paid_tenant"
                      ? "Paid Workspace"
                      : "Free External Collaboration"}
                  </strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Agency Record ID</span>
                  <strong className="agency-break-all">
                    {agencyMe?.agency_id || "—"}
                  </strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Independent CRM</span>
                  <strong>
                    {agencyMe?.can_manage_independent_crm ? "Enabled" : "External Collaboration"}
                  </strong>
                </div>
              </div>
            </div>
            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => setActiveHeaderModal("settings")}
              >
                Account Settings
              </button>
              <button
                type="button"
                className="agency-btn-action"
                onClick={() => setActiveHeaderModal(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Account Settings Modal */}
      {activeHeaderModal === "settings" && (
        <div
          className="agency-modal-backdrop"
          onClick={() => setActiveHeaderModal(null)}
        >
          <div
            className="agency-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="agency-settings-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="agency-modal-head">
              <h3 id="agency-settings-modal-title">Account Settings</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                aria-label="Close account settings dialog"
                onClick={() => setActiveHeaderModal(null)}
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <div className="agency-profile-detail-grid">
                <div className="agency-profile-detail-item">
                  <span>Signed-In Email</span>
                  <strong>{profileEmail || "—"}</strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Workspace Mode</span>
                  <strong>
                    {agencyMe?.operating_mode === "paid_tenant"
                      ? "Paid SCuilONE Workspace"
                      : "Free Collaboration"}
                  </strong>
                </div>
              </div>

              <div className="agency-settings-block">
                <div className="agency-settings-label">Portal Appearance</div>
                <div className="agency-settings-theme-row">
                  <button
                    type="button"
                    className={`agency-settings-theme-btn ${theme === "light" ? "active" : ""}`}
                    onClick={() => setTheme("light")}
                  >
                    <SunIcon size={15} />
                    <span>Light Theme</span>
                  </button>
                  <button
                    type="button"
                    className={`agency-settings-theme-btn ${theme === "dark" ? "active" : ""}`}
                    onClick={() => setTheme("dark")}
                  >
                    <MoonIcon size={15} />
                    <span>Dark Theme</span>
                  </button>
                </div>
              </div>

              <div className="agency-settings-block">
                <div className="agency-settings-label">Workspace Management</div>
                <div className="agency-settings-links">
                  <button
                    type="button"
                    className="agency-btn-secondary"
                    onClick={() => {
                      setActiveHeaderModal(null);
                      navigate("/agency/team");
                    }}
                  >
                    Manage Team Members
                  </button>
                  <button
                    type="button"
                    className="agency-btn-secondary"
                    onClick={() => {
                      setActiveHeaderModal(null);
                      navigate("/agency/connections");
                    }}
                  >
                    Company Connections
                  </button>
                  {agencyMe?.operating_mode !== "paid_tenant" && (
                    <button
                      type="button"
                      className="agency-btn-action"
                      onClick={() => {
                        setActiveHeaderModal(null);
                        navigate("/agency/upgrade");
                      }}
                    >
                      Upgrade Plan
                    </button>
                  )}
                </div>
              </div>
            </div>
            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-action"
                onClick={() => setActiveHeaderModal(null)}
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
