import { Suspense, useState } from "react";
import RouteLoader from "../common/RouteLoader";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BuildingIcon,
  HomeIcon,
  MenuIcon,
  XIcon,
  LogOutIcon,
  MoonIcon,
  SunIcon,
} from "../common/SupportPortalIcons";
import ProfileDropdown from "../common/ProfileDropdown";
import {
  clearOwnerSession,
  getOwnerSessionInfo,
} from "../../services/ownerPortalService";
import { useTheme } from "../../context/ThemeContext";
import "../../pages/owner/OwnerPortal.css";

export default function OwnerPortalLayout() {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { ownerId, email } = getOwnerSessionInfo();

  const displayName = (email ? email.split("@")[0] : "") || "Property Owner";
  const initials = displayName.slice(0, 2).toUpperCase();

  const handleSignOut = () => {
    clearOwnerSession();
    navigate("/owner-portal/login", { replace: true });
  };

  return (
    <div className={`owner-portal-shell ${theme}`}>
      <aside className={`owner-sidebar ${mobileMenuOpen ? "open" : ""}`}>
        <div className="owner-sidebar-brand">
          <div className="owner-brand-mark">
            <BuildingIcon size={20} />
          </div>
          <div className="owner-brand-text">
            <strong>SCuilONE</strong>
            <span>Owner Portal</span>
          </div>
          <button
            type="button"
            className="owner-mobile-close"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
          >
            <XIcon size={18} />
          </button>
        </div>

        <nav className="owner-sidebar-nav" aria-label="Owner Portal Navigation">
          <NavLink
            to="/owner-portal/dashboard"
            className={({ isActive }) =>
              `owner-nav-link ${isActive ? "active" : ""}`
            }
            onClick={() => setMobileMenuOpen(false)}
          >
            <HomeIcon size={18} />
            <span>Statements &amp; Mandates</span>
          </NavLink>
        </nav>

        <div className="owner-sidebar-footer">
          <div className="owner-id-pill" title={ownerId}>
            <span className="label">Owner ID</span>
            <code>{ownerId ? `${ownerId.slice(0, 12)}…` : "—"}</code>
          </div>
          <button
            type="button"
            className="owner-sidebar-logout"
            onClick={handleSignOut}
          >
            <LogOutIcon size={16} />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      {mobileMenuOpen && (
        <div
          className="owner-sidebar-backdrop"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      <div className="owner-main-column">
        <header className="owner-topbar">
          <div className="owner-topbar-left">
            <button
              type="button"
              className="owner-mobile-trigger"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation"
            >
              <MenuIcon size={20} />
            </button>
            <div>
              <h1 className="owner-topbar-title">Property Owner Dashboard</h1>
              <p className="owner-topbar-sub">
                Track managed properties, rental payouts, and agency mandates
              </p>
            </div>
          </div>

          <div className="owner-topbar-right">
            <button
              type="button"
              className="owner-theme-btn"
              onClick={toggleTheme}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <SunIcon size={17} /> : <MoonIcon size={17} />}
            </button>

            <ProfileDropdown
              displayName={displayName}
              subtitle={email || `ID: ${ownerId.slice(0, 8)}`}
              badgeLabel="Property Owner"
              initials={initials}
              onMyProfile={() => navigate("/owner-portal/dashboard")}
              onSignOut={handleSignOut}
            />
          </div>
        </header>

        <main className="owner-main-content">
          <Suspense fallback={<RouteLoader inline />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
