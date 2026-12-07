import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { useTheme } from "../../context/ThemeContext";
import {
  CheckIcon,
  ChevronDownIcon,
  LogOutIcon,
  MoonIcon,
  SettingsIcon,
  SunIcon,
  UserIcon,
} from "./SupportPortalIcons";
import "./ProfileDropdown.css";

interface ProfileDropdownProps {
  displayName: string;
  subtitle?: string;
  badgeLabel?: string;
  avatarUrl?: string | null;
  initials?: string;
  onMyProfile: () => void;
  onAccountSettings?: () => void;
  onSignOut: () => void;
  className?: string;
  /** Extra class for the menu panel, which renders in a portal outside the trigger. */
  menuClassName?: string;
}

export default function ProfileDropdown({
  displayName,
  subtitle,
  badgeLabel,
  avatarUrl,
  initials,
  onMyProfile,
  onAccountSettings,
  onSignOut,
  className = "",
  menuClassName = "",
}: ProfileDropdownProps) {
  const { theme, setTheme } = useTheme();
  const location = useLocation();
  const [isOpen, setIsOpen] = useState(false);
  const [imgFailed, setImgFailed] = useState(false);
  const [menuStyle, setMenuStyle] = useState<{
    top: number;
    left: number;
    width: number;
    maxHeight: number;
  }>({ top: 64, left: 12, width: 288, maxHeight: 480 });
  const wrapperRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const updateMenuPosition = useCallback(() => {
    const triggerEl = triggerRef.current;
    if (!triggerEl) return;

    const rect = triggerEl.getBoundingClientRect();
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const width = Math.min(288, Math.max(220, viewportWidth - 24));
    const alignedLeft = rect.right - width;
    const clampedLeft = Math.min(
      Math.max(12, alignedLeft),
      Math.max(12, viewportWidth - width - 12)
    );
    const top = Math.max(8, rect.bottom + 8);
    const maxHeight = Math.max(180, viewportHeight - top - 12);

    setMenuStyle({ top, left: clampedLeft, width, maxHeight });
  }, []);

  useEffect(() => {
    setImgFailed(false);
  }, [avatarUrl]);

  useEffect(() => {
    setIsOpen(false);
  }, [location.pathname]);

  useLayoutEffect(() => {
    if (!isOpen) return;
    updateMenuPosition();
  }, [isOpen, updateMenuPosition]);

  useEffect(() => {
    if (!isOpen) return;

    const handleOutside = (event: MouseEvent | TouchEvent) => {
      const target = event.target as Node;
      if (
        wrapperRef.current &&
        !wrapperRef.current.contains(target) &&
        (!dropdownRef.current || !dropdownRef.current.contains(target))
      ) {
        setIsOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsOpen(false);
      }
    };

    const handleReposition = () => {
      updateMenuPosition();
    };

    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("touchstart", handleOutside);
    window.addEventListener("keydown", handleEscape);
    window.addEventListener("resize", handleReposition);
    window.addEventListener("scroll", handleReposition, true);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("touchstart", handleOutside);
      window.removeEventListener("keydown", handleEscape);
      window.removeEventListener("resize", handleReposition);
      window.removeEventListener("scroll", handleReposition, true);
    };
  }, [isOpen, updateMenuPosition]);

  const computedInitials =
    initials ||
    (() => {
      const parts = displayName.trim().split(/\s+/).filter(Boolean);
      const first = parts[0] || "";
      const second = parts[1] || "";
      if (first && second) {
        return (first.charAt(0) + second.charAt(0)).toUpperCase();
      }
      if (first && first.length >= 2) {
        return first.slice(0, 2).toUpperCase();
      }
      return (first.charAt(0) || "U").toUpperCase();
    })();

  const renderAvatar = () => (
    <span className="sc-profile-avatar" aria-hidden="true">
      {avatarUrl && !imgFailed ? (
        <img
          src={avatarUrl}
          alt=""
          className="sc-profile-avatar-img"
          onError={() => setImgFailed(true)}
        />
      ) : (
        computedInitials
      )}
    </span>
  );

  const dropdownNode = isOpen ? (
    <div
      ref={dropdownRef}
      className={`sc-profile-dropdown sc-profile-dropdown-portal ${theme} ${menuClassName}`.trim()}
      role="menu"
      aria-label="Account menu"
      style={{
        position: "fixed",
        top: `${menuStyle.top}px`,
        left: `${menuStyle.left}px`,
        width: `${menuStyle.width}px`,
        maxHeight: `${menuStyle.maxHeight}px`,
      }}
    >
      <div className="sc-profile-summary">
        {renderAvatar()}
        <div className="sc-profile-summary-meta">
          <span className="sc-profile-summary-name">{displayName}</span>
          {subtitle && <span className="sc-profile-summary-email">{subtitle}</span>}
          {badgeLabel && <span className="sc-profile-summary-badge">{badgeLabel}</span>}
        </div>
      </div>

      <div className="sc-profile-section">
        <button
          type="button"
          role="menuitem"
          className="sc-profile-item"
          onClick={() => {
            setIsOpen(false);
            onMyProfile();
          }}
        >
          <UserIcon size={16} />
          <span>My Profile</span>
        </button>

        {onAccountSettings && (
          <button
            type="button"
            role="menuitem"
            className="sc-profile-item"
            onClick={() => {
              setIsOpen(false);
              onAccountSettings();
            }}
          >
            <SettingsIcon size={16} />
            <span>Account Settings</span>
          </button>
        )}
      </div>

      <div className="sc-profile-divider" />

      <div className="sc-profile-appearance">
        <div className="sc-profile-appearance-label">Appearance</div>
        <div className="sc-profile-theme-grid" role="group" aria-label="Theme selection">
          <button
            type="button"
            className={`sc-profile-theme-btn ${theme === "light" ? "active" : ""}`}
            aria-pressed={theme === "light"}
            onClick={() => setTheme("light")}
          >
            <SunIcon size={14} />
            <span>Light Theme</span>
            {theme === "light" && <CheckIcon size={12} />}
          </button>
          <button
            type="button"
            className={`sc-profile-theme-btn ${theme === "dark" ? "active" : ""}`}
            aria-pressed={theme === "dark"}
            onClick={() => setTheme("dark")}
          >
            <MoonIcon size={14} />
            <span>Dark Theme</span>
            {theme === "dark" && <CheckIcon size={12} />}
          </button>
        </div>
      </div>

      <div className="sc-profile-divider" />

      <div className="sc-profile-section">
        <button
          type="button"
          role="menuitem"
          className="sc-profile-item danger"
          onClick={() => {
            setIsOpen(false);
            onSignOut();
          }}
        >
          <LogOutIcon size={16} />
          <span>Sign Out</span>
        </button>
      </div>
    </div>
  ) : null;

  return (
    <div className={`sc-profile-menu-wrap ${className}`.trim()} ref={wrapperRef}>
      <button
        ref={triggerRef}
        type="button"
        className="sc-profile-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label={`${displayName} account menu`}
        title={subtitle ? `${displayName} (${subtitle})` : displayName}
      >
        {renderAvatar()}
        <span className="sc-profile-trigger-text">
          <span className="sc-profile-trigger-name">{displayName}</span>
          {subtitle && <span className="sc-profile-trigger-sub">{subtitle}</span>}
        </span>
        <ChevronDownIcon
          size={14}
          className={`sc-profile-chevron ${isOpen ? "open" : ""}`}
        />
      </button>

      {dropdownNode && typeof document !== "undefined"
        ? createPortal(dropdownNode, document.body)
        : dropdownNode}
    </div>
  );
}
