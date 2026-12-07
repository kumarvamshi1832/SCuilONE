import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getMyProfile } from "../../services/profileService";
import RealEstateSummary, {
  RealEstatePortfolio,
  RealEstateTasksCard,
} from "../../components/dashboard/RealEstateSummary";
import RecentUsers from "../../components/dashboard/RecentUsers";
import { getDashboardSummary, getRecentActivities } from "../../services/dashboardService";
import { getUsers } from "../../services/userService";
import { DashboardSummary, Activity } from "../../types/dashboard";
import { User } from "../../types/user";
import LeadFormModal from "../../components/leads/LeadFormModal";
import DashboardCharts from "../../components/dashboard/DashboardCharts";
import { normalizeIndustry } from "../../utils/industryUtils";
import { hasPaidAgencyCrmSession } from "../../services/agencyAuthService";
import "./RealEstateDashboard.css";
import "./RealEstateHome.css";

export default function RealEstateDashboard() {
  const navigate = useNavigate();
  const { industry } = useParams();

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [isLeadFormOpen, setIsLeadFormOpen] = useState(false);
  const [user, setUser] = useState<{ name: string; role: string } | null>(null);
  const [profileName, setProfileName] = useState("");
  // Display only: the "More" shortcuts menu in the page header.
  const [isMoreOpen, setIsMoreOpen] = useState(false);
  const moreRef = useRef<HTMLDivElement>(null);

  const getBasePath = () => {
    if (industry) return `/${normalizeIndustry(industry)}`;
    const tenantStr = sessionStorage.getItem("tenant");
    if (tenantStr) {
      try {
        const t = JSON.parse(tenantStr);
        if (t?.industry) return `/${normalizeIndustry(t.industry)}`;
      } catch (e) {}
    }
    return "/real-estate";
  };

  const basePath = getBasePath();

  const hasPermission = (permission: string): boolean => {
    const userStr = sessionStorage.getItem("user");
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

  useEffect(() => {
    const refreshSummary = () => {
      getDashboardSummary().then(setSummary);
      getRecentActivities().then(setActivities);
    };

    refreshSummary();
    getUsers().then(setUsers);

    window.addEventListener("crm:activity-updated", refreshSummary);

    const storedUser = sessionStorage.getItem("user");
    if (storedUser) {
      try {
        const parsed = JSON.parse(storedUser);
        setUser({
          name: parsed.first_name || parsed.full_name || parsed.name || "User",
          role: parsed.role || "Tenant Admin",
        });
      } catch (e) {
        setUser({ name: "User", role: "Tenant Admin" });
      }
    } else {
      setUser({ name: "User", role: "Tenant Admin" });
    }

    return () => {
      window.removeEventListener("crm:activity-updated", refreshSummary);
    };
  }, []);

  useEffect(() => {
    getMyProfile()
      .then((profile) => setProfileName(profile.full_name || ""))
      .catch((error) => console.error("Failed to load profile:", error));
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
    weekday: "long",
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date());

  return (
    <div className="real-estate-dashboard reh">
      {/* Layout container. The lead form dialog stays outside it on purpose: a size container
          becomes the containing block for fixed-position children. */}
      <div className="reh-body">
      {/* ─── Overview band: title, the existing quick actions, won revenue and the pipeline ─── */}
      <section className="reh-band" aria-labelledby="reh-title">
      <header className="reh-head">
        <div className="reh-head-text">
          <p className="reh-eyebrow">
            <time>{currentDateFormatted}</time>
            <span className="reh-eyebrow-sep" aria-hidden="true">·</span>
            <span>Welcome back, {profileName || user?.name || "User"}</span>
          </p>
          <h1 id="reh-title" className="reh-title">
            {canOpenAgencyPortal ? "CRM Workspace" : "Portfolio overview"}
          </h1>
        </div>

        <div className="reh-actions">
          {canCreateLead && (
            <button
              type="button"
              className="ui-btn ui-btn--primary"
              onClick={() => setIsLeadFormOpen(true)}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
              <span>Create Lead</span>
            </button>
          )}

          {canCreateProperty && (
            <button
              type="button"
              className="ui-btn"
              onClick={() => navigate(`${basePath}/properties`)}
            >
              <span>Add New Property</span>
            </button>
          )}

          {canScheduleVisit && (
            <button
              type="button"
              className="ui-btn"
              onClick={() => navigate(`${basePath}/site-visits`)}
            >
              <span>Schedule Visit</span>
            </button>
          )}

          {hasShortcuts && (
            <div className="reh-more" ref={moreRef}>
              <button
                type="button"
                className="ui-btn ui-btn--icon"
                aria-haspopup="menu"
                aria-expanded={isMoreOpen}
                aria-label="More shortcuts"
                title="More shortcuts"
                onClick={() => setIsMoreOpen((open) => !open)}
              >
                <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <circle cx="5" cy="12" r="1.8" />
                  <circle cx="12" cy="12" r="1.8" />
                  <circle cx="19" cy="12" r="1.8" />
                </svg>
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
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                        <line x1="16" y1="13" x2="8" y2="13" />
                        <line x1="16" y1="17" x2="8" y2="17" />
                      </svg>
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
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                        <path d="M18 20V10 M12 20V4 M6 20v-4" />
                      </svg>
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
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                        <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                        <polyline points="9 22 9 12 15 12 15 22" />
                      </svg>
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
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                        <rect width="16" height="20" x="4" y="2" rx="2" />
                        <path d="M9 22v-4h6v4" />
                        <path d="M8 6h.01M16 6h.01M8 10h.01M16 10h.01M8 14h.01M16 14h.01" />
                      </svg>
                      <span>Agency Portal</span>
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      <RealEstateSummary summary={summary} />
      </section>

      {/* ─── Inventory and directory, tasks ─── */}
      <div className="reh-row reh-row--secondary">
        <RealEstatePortfolio summary={summary} />
        <RealEstateTasksCard summary={summary} />
      </div>

      {/* ─── Breakdowns: lead status, deals by stage, account status ─── */}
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

      {/* ─── Recent activity and recent users ─── */}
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
                // The service joins title and description as "Title: description"; show the
                // title as the lead line and the rest beneath it. Display only.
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
            getDashboardSummary().then(setSummary);
            getRecentActivities().then(setActivities);
          }}
        />
      )}
    </div>
  );
}
