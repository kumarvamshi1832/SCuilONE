import { ReactNode, Suspense, useState, useEffect, useCallback, useRef, useMemo } from "react";
import RouteLoader from "../common/RouteLoader";

import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { motion, AnimatePresence, useReducedMotion, MotionConfig } from "motion/react";

import { useTheme } from "../../context/ThemeContext";

import { getTenantDetails } from "../../services/dashboardService";
import { getCompanyDetails } from "../../services/companyService";
import MyStoreDropdown from "./MyStoreDropdown";

import { getMyProfile } from "../../services/profileService";

import { TenantDetails } from "../../types/dashboard";

import {

  getNotifications,

  markNotificationAsRead,

  markAllNotificationsAsRead,

  type NotificationItem,

} from "../../services/notificationService";

import "./DashboardLayout.css";
import "../../styles/crm-screens.css";
import "../../styles/crm-dialogs.css";
import "../../styles/ws-real-estate.css";
import "../../styles/ws-software-repaint.css";
import "../../styles/ws-software.css";
import "../../styles/ws-software-dashboard.css";

import { getIndustryConfig, normalizeIndustrySlug } from "../../config/industryConfig";
import { getIndustryDisplayName } from "../../utils/industryUtils";
import { useVerifiedAuth } from "./ProtectedRoute";
import { signOutAndRedirect } from "../../services/authSession";
import { hasPaidAgencyCrmSession } from "../../services/agencyAuthService";
import { classifyCrmRole } from "../../utils/authRouting";
import { roleFallbackAllows } from "../../utils/modulePermissions";
import { hasExtraPermission } from "../../utils/extraModulePermissions";
import GlobalSearch from "../search/GlobalSearch";
import ProfileDropdown from "../common/ProfileDropdown";
import { NEW_NOTIFICATIONS_EVENT } from "../../utils/requestOrdering";

interface DashboardLayoutProps {

  children: ReactNode;

}

type NavItem = {
  label: string;
  path: string;
  icon: string;
};

interface MenuGroupConfig {
  id: string;
  title: string;
  icon: string;
  routes: string[];
}

const CRM_SIDEBAR_COLLAPSED_KEY = "scuilone_crm_sidebar_collapsed";

const MENU_GROUPS: MenuGroupConfig[] = [
  {
    id: "sales-crm",
    title: "Sales & CRM",
    icon: "M20 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2z M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16",
    routes: [
      "/leads",
      "/contacts",
      "/accounts",
      "/deals",
      "/pipelines",
      "/buyer-requirements",
      "/lead-scoring",
      "/emails",
    ],
  },
  {
    id: "software-delivery",
    title: "Software Delivery",
    icon: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8",
    routes: [
      "/software-requirements",
      "/software-estimates",
      "/software-contracts",
      "/software-projects",
      "/software-sprints",
      "/software-time-tracking",
      "/software-delivery-reports",
      "/software-project-delivery",
      "/software-support-sla",
      "/software-invoices",
    ],
  },
  {
    id: "property-management",
    title: "Property Management",
    icon: "M3 21h18 M3 7l9-4 9 4v14H3V7z M9 10v2 M9 16v2 M15 10v2 M15 16v2",
    routes: [
      "/projects",
      "/buildings",
      "/properties",
    ],
  },
  {
    id: "operations",
    title: "Operations",
    icon: "M9 11l3 3L22 4 M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11",
    routes: [
      "/site-visits",
      "/activities",
      "/tasks",
    ],
  },
  {
    id: "transactions",
    title: "Transactions",
    icon: "M2 7h20v13a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7z M2 4a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v2H2V4z M4 12h4v2H4v-2z",
    routes: [
      "/bookings",
      "/customer-booking-requests",
      "/rentals",
      "/owner-dashboard",
      "/agencies",
      "/payments",
      "/documents",
    ],
  },
  {
    id: "customer-support",
    title: "Customer Support",
    icon: "M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z",
    routes: [
      "/support-tickets",
      "/customer-chat",
    ],
  },
  {
    id: "reports-automation",
    title: "Reports & Automation",
    icon: "M18 20V10 M12 20V4 M6 20v-4",
    routes: [
      "/reports",
      "/forecast",
      "/workflows",
    ],
  },
  {
    id: "administration",
    title: "Administration",
    icon: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
    routes: [
      "/users",
      "/customer-portal-users",
      "/roles",
      "/subscription",
      "/settings",
      "/form-builder",
      "/custom-fields",
      "/audit-logs",
      "/trash",
    ],
  },
];

export default function DashboardLayout({

  children,

}: DashboardLayoutProps) {

  const { theme, toggleTheme } = useTheme();

  const location = useLocation();

  const navigate = useNavigate();

  const { industry } = useParams();

  const verifiedAuth = useVerifiedAuth();

  const verifiedIndustry =
    verifiedAuth?.kind === "crm" && verifiedAuth.industrySlug
      ? verifiedAuth.industrySlug
      : "";

  const tenantStr = sessionStorage.getItem("tenant");

  let tenantIndustry = verifiedIndustry;

  if (!tenantIndustry && tenantStr) {
    try {
      const tenantData = JSON.parse(tenantStr);
      if (typeof tenantData?.industry === "string" && tenantData.industry.trim()) {
        tenantIndustry = normalizeIndustrySlug(tenantData.industry);
      }
    } catch {
      // Ignore invalid tenant data.
    }
  }

  if (!tenantIndustry) {
    const userStr = sessionStorage.getItem("user");
    if (userStr) {
      try {
        const userData = JSON.parse(userStr);
        if (userData?.tenant?.industry) {
          tenantIndustry = normalizeIndustrySlug(userData.tenant.industry);
        } else if (userData?.industry) {
          tenantIndustry = normalizeIndustrySlug(userData.industry);
        }
      } catch {
        // Ignore invalid user data.
      }
    }
  }

  const isSoftwareRoute =
    industry === "software-company" ||
    industry === "software_company" ||
    industry === "software-services" ||
    industry === "software_services" ||
    industry === "software services" ||
    industry === "it-consulting" ||
    location.pathname.startsWith("/software-company") ||
    location.pathname.startsWith("/software-");

  const isRealEstateRoute =
    industry === "real-estate" ||
    location.pathname.startsWith("/real-estate") ||
    location.pathname.startsWith("/buyer-requirements");

  const currentIndustry =
    verifiedIndustry ||
    (isSoftwareRoute
      ? "software-company"
      : isRealEstateRoute
      ? "real-estate"
      : industry
      ? normalizeIndustrySlug(industry)
      : tenantIndustry);

  const industryConfig = getIndustryConfig(currentIndustry);

  const basePath = `/${currentIndustry || "real-estate"}`;

  const isSoftware = currentIndustry === "software-company" || currentIndustry === "software_company";
  const prefersReduced = useReducedMotion();

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const [unreadCount, setUnreadCount] = useState(0);
  const [isBellRinging, setIsBellRinging] = useState(false);
  const prevUnreadCountRef = useRef<number | null>(null);

  useEffect(() => {
    if (prevUnreadCountRef.current !== null && unreadCount > prevUnreadCountRef.current) {
      setIsBellRinging(true);
      const timer = setTimeout(() => setIsBellRinging(false), 850);
      return () => clearTimeout(timer);
    }
    prevUnreadCountRef.current = unreadCount;
  }, [unreadCount]);

  const [isNotificationOpen, setIsNotificationOpen] = useState(false);
  const [isNotificationLoading, setIsNotificationLoading] = useState(false);
  const [notificationError, setNotificationError] = useState("");

  const notificationWrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isNotificationOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (
        notificationWrapperRef.current &&
        !notificationWrapperRef.current.contains(event.target as Node)
      ) {
        setIsNotificationOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsNotificationOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isNotificationOpen]);

  const formatNotificationTime = (dateStr: string) => {
    try {
      const date = new Date(dateStr);
      if (isNaN(date.getTime())) return dateStr;
      return date.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    } catch {
      return dateStr;
    }
  };

  const [brandLogoFailed, setBrandLogoFailed] = useState(false);

  const [tenant, setTenant] = useState<TenantDetails | null>(() => {
    try {
      const stored =
        sessionStorage.getItem("tenant") || localStorage.getItem("tenant");
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed && typeof parsed === "object") return parsed;
      }
      const userStr =
        sessionStorage.getItem("user") || localStorage.getItem("user");
      if (userStr) {
        const parsedUser = JSON.parse(userStr);
        if (parsedUser?.tenant && typeof parsedUser.tenant === "object") {
          return parsedUser.tenant;
        }
        if (parsedUser?.company) {
          return {
            id: parsedUser.tenant_id || "",
            name: parsedUser.company,
            industry: parsedUser.industry || "",
          };
        }
      }
    } catch {}
    return null;
  });

  const authenticatedIndustry = useMemo(() => {
    // 1. From tenant state (fetched via getTenantDetails or updated)
    if (tenant?.industry && typeof tenant.industry === "string" && tenant.industry.trim()) {
      return tenant.industry.trim();
    }

    // 2. From sessionStorage 'tenant'
    try {
      const rawSessionTenant = sessionStorage.getItem("tenant");
      if (rawSessionTenant) {
        const parsed = JSON.parse(rawSessionTenant);
        if (typeof parsed?.industry === "string" && parsed.industry.trim()) {
          return parsed.industry.trim();
        }
      }
    } catch {
      // Ignore invalid JSON
    }

    // 3. From sessionStorage 'user'
    try {
      const rawSessionUser = sessionStorage.getItem("user");
      if (rawSessionUser) {
        const parsedUser = JSON.parse(rawSessionUser);
        if (typeof parsedUser?.tenant?.industry === "string" && parsedUser.tenant.industry.trim()) {
          return parsedUser.tenant.industry.trim();
        }
        if (typeof parsedUser?.industry === "string" && parsedUser.industry.trim()) {
          return parsedUser.industry.trim();
        }
      }
    } catch {
      // Ignore invalid JSON
    }

    // 4. From route param if present
    if (industry && typeof industry === "string" && industry.trim()) {
      return industry.trim();
    }

    return null;
  }, [tenant?.industry, industry]);

  const industrySubtitle = useMemo(() => {
    const targetInd = industry || currentIndustry || authenticatedIndustry || tenantIndustry;
    if (targetInd) {
      const displayName = getIndustryDisplayName(targetInd);
      return displayName ? displayName.toUpperCase() : "CRM";
    }
    return "CRM";
  }, [industry, currentIndustry, authenticatedIndustry, tenantIndustry]);

  const [user, setUser] = useState<{

    name: string;

    role: string;

    email?: string;

  } | null>(null);

  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  // CRM Collapsible Sidebar state (collapsed by default, remembered across navigation in session)
  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try {
      const saved = sessionStorage.getItem(CRM_SIDEBAR_COLLAPSED_KEY);
      if (saved !== null) {
        return saved === "true";
      }
    } catch {
      // Fallback if sessionStorage is inaccessible
    }
    return true; // Collapsed by default across CRM modules
  });

  const handleToggleSidebar = () => {
    setIsCollapsed((prev) => {
      const next = !prev;
      try {
        sessionStorage.setItem(CRM_SIDEBAR_COLLAPSED_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  };

  const [profilePhoto, setProfilePhoto] = useState<string | null>(null);
  const consecutiveNotificationErrors = useRef(0);
  // Notification ids from the previous poll; null until the first load so opening the
  // dashboard does not count everything as new.
  const seenNotificationIds = useRef<Set<string> | null>(null);

  const loadNotifications = useCallback(async (force = false) => {
    if (!sessionStorage.getItem("user") && !localStorage.getItem("user")) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }

    if (force) {
      consecutiveNotificationErrors.current = 0;
    } else if (consecutiveNotificationErrors.current >= 3) {
      return;
    }

    setIsNotificationLoading(true);
    setNotificationError("");

    try {
      const response = await getNotifications(20, 0);
      setNotifications(response.items);
      setUnreadCount(response.unread_count);
      consecutiveNotificationErrors.current = 0;
      // Tell open request lists (agency, customer, site visit requests) to reload so a request
      // that just arrived shows at the top without a manual refresh.
      const previous = seenNotificationIds.current;
      if (previous && response.items.some((item) => !previous.has(item.id))) {
        window.dispatchEvent(new CustomEvent(NEW_NOTIFICATIONS_EVENT));
      }
      seenNotificationIds.current = new Set(response.items.map((item) => item.id));
    } catch (error: any) {
      consecutiveNotificationErrors.current += 1;
      if (consecutiveNotificationErrors.current <= 1) {
        console.warn("Notifications temporarily unavailable:", error?.message || "Internal server error");
      }
      setNotificationError(
        error?.response?.status === 403
          ? "You do not have permission to view notifications."
          : "Unable to load notifications."
      );
    } finally {
      setIsNotificationLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadNotifications();

    const intervalId = window.setInterval(() => {
      if (typeof document === "undefined" || document.visibilityState === "visible") {
        void loadNotifications();
      }
    }, 30000);

    const handleVisibility = () => {
      if (document.visibilityState === "visible") {
        void loadNotifications();
      }
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [loadNotifications]);

  useEffect(() => {

    let isMounted = true;

    const loadProfile = async () => {

      try {

        const profile = await getMyProfile();

        if (isMounted) {

          setProfilePhoto(profile.photo_url || null);

          setUser((previousUser) => ({

            name:

              profile.full_name ||

              previousUser?.name ||

              "User",

            role:

              verifiedAuth?.role ||

              profile.role ||

              previousUser?.role ||

              "",

            email:
              profile.email ||
              previousUser?.email ||
              "",

          }));

        }

      } catch (error) {

        console.error("Failed to load profile:", error);

      }

    };

    void loadProfile();

    return () => {

      isMounted = false;

    };

  }, []);

  useEffect(() => {

    let isMounted = true;

    const syncTenant = () => {
      getTenantDetails()
        .then((details) => {
          if (isMounted) {
            setTenant(details);
          }
        })
        .catch(() => {
          if (isMounted) {
            setTenant(null);
          }
        });
    };

    void syncTenant();

    window.addEventListener("storage", syncTenant);
    window.addEventListener("crm:tenant-updated", syncTenant);
    window.addEventListener("crm:account-switched", syncTenant);

    return () => {
      isMounted = false;
      window.removeEventListener("storage", syncTenant);
      window.removeEventListener("crm:tenant-updated", syncTenant);
      window.removeEventListener("crm:account-switched", syncTenant);
    };

  }, [location.pathname, industry]);

  useEffect(() => {
    setBrandLogoFailed(false);
  }, [tenant?.logo_url]);

  useEffect(() => {
    let isMounted = true;
    const syncCompanyLogoFromServer = () => {
      getCompanyDetails()
        .then((companyInfo) => {
          if (!isMounted || !companyInfo) return;
          setTenant((prev) => ({
            id: companyInfo.id || prev?.id || "",
            name: companyInfo.name || prev?.name || "Unknown",
            industry: companyInfo.industry || prev?.industry || "",
            logo_url: companyInfo.logo_url ?? null,
          }));
        })
        .catch(() => {});
    };
    syncCompanyLogoFromServer();
    window.addEventListener("crm:tenant-updated", syncCompanyLogoFromServer);
    window.addEventListener("crm:account-switched", syncCompanyLogoFromServer);
    return () => {
      isMounted = false;
      window.removeEventListener("crm:tenant-updated", syncCompanyLogoFromServer);
      window.removeEventListener("crm:account-switched", syncCompanyLogoFromServer);
    };
  }, []);

  useEffect(() => {
    const storedUser = sessionStorage.getItem("user");

    if (storedUser) {

      try {

        const parsed = JSON.parse(storedUser);

        const parsedRole =

          typeof parsed.role === "string"

            ? parsed.role

            : parsed.role?.name ||

            parsed.role_name ||

            verifiedAuth?.role ||

            "";

        setUser({

          name:

            parsed.full_name ||

            parsed.first_name ||

            parsed.name ||

            "User",

          role: parsedRole,

          email: parsed.email || "",

        });

      } catch {

        setUser({

          name: "User",

          role: verifiedAuth?.role || "",

        });

      }

    } else {

      setUser({

        name: "User",

        role: verifiedAuth?.role || "",

      });

    }

  }, [verifiedAuth]);

  const handleLogout = async () => {

    await signOutAndRedirect();

    setNotifications([]);

    setUnreadCount(0);

    setIsNotificationOpen(false);

    navigate("/login", { replace: true });

  };

  const handleMarkAllAsRead = async () => {

    setNotificationError("");

    try {

      await markAllNotificationsAsRead();

      setNotifications((previous) =>

        previous.map((item) => ({

          ...item,

          is_read: true,

        }))

      );

      setUnreadCount(0);

    } catch (error) {

      console.error("Failed to mark notifications as read:", error);

      setNotificationError("Could not mark all notifications as read.");

    }

  };

  const handleNotificationClick = async (item: NotificationItem) => {
    setNotificationError("");

    if (!item.is_read) {
      try {
        await markNotificationAsRead(item.id);
        setNotifications((previous) =>
          previous.map((notification) =>
            notification.id === item.id
              ? { ...notification, is_read: true }
              : notification
          )
        );
        setUnreadCount((count) => Math.max(0, count - 1));
      } catch (error: any) {
        console.error("Failed to mark notification as read:", error);
      }
    }

    setIsNotificationOpen(false);

    if (item.related_module) {
      const moduleName = item.related_module.toLowerCase();
      const recordId = item.related_record_id;
      const encodedId = recordId ? encodeURIComponent(recordId) : "";

      const routeMap: Record<string, string> = {
        lead: "leads",
        leads: "leads",
        contact: "contacts",
        contacts: "contacts",
        account: "accounts",
        accounts: "accounts",
        deal: "deals",
        deals: "deals",
        task: "tasks",
        tasks: "tasks",
        activity: "activities",
        activities: "activities",
        project: isSoftware ? "software-projects" : "projects",
        projects: isSoftware ? "software-projects" : "projects",
        building: "buildings",
        buildings: "buildings",
        property: "properties",
        properties: "properties",
        buyer_requirement: "buyer-requirements",
        buyer_requirements: "buyer-requirements",
        "buyer-requirements": "buyer-requirements",
        site_visit: "site-visits",
        site_visits: "site-visits",
        "site-visits": "site-visits",
        customer_site_visit_feedback: "site-visits",
        booking: "bookings",
        bookings: "bookings",
        customer_booking_cancellations: "bookings",
        property_handover: "bookings",
        property_handovers: "bookings",
        payment: "payments",
        payments: "payments",
        payment_refund: "payments",
        payment_refunds: "payments",
        property_offer: "agencies",
        property_offers: "agencies",
        agency_sale_booking_requests: "agencies",
        company_agency_connections: "agencies",
        agency_agreement_versions: "agencies",
        document: "documents",
        documents: "documents",
        audit_log: "audit-logs",
        audit_logs: "audit-logs",
        "audit-logs": "audit-logs",
        support_ticket: "support-tickets",
        support_tickets: "support-tickets",
        support_ticket_comments: "support-tickets",
        customer_property_service_requests: "support-tickets",
        software_requirement: "software-requirements",
        software_requirements: "software-requirements",
        software_estimate: "software-estimates",
        software_estimates: "software-estimates",
        software_contract: "software-contracts",
        software_contracts: "software-contracts",
        software_project: "software-projects",
        software_projects: "software-projects",
        software_technical_milestones: "software-project-delivery",
        software_project_handovers: "software-project-delivery",
        software_change_request: "software-project-delivery",
        software_change_requests: "software-project-delivery",
        software_invoice: "software-invoices",
        software_invoices: "software-invoices",
        software_invoice_payments: "software-invoices",
        software_meeting: "software-meetings",
        software_meetings: "software-meetings",
        software_warranty: "software-support-sla",
        software_warranties: "software-support-sla",
        software_amc: "software-support-sla",
        software_amcs: "software-support-sla",
        rental_payments: "rentals",
        rental_inspections: "rentals",
        rental_exit_requests: "rentals",
        rental_agreement_revisions: "rentals",
        rental_booking_requests: "rentals",
        rental_payment_schedules: "rentals",
        subscription: "subscription",
        subscriptions: "subscription",
      };

      const route = routeMap[moduleName];

      if (moduleName === "customer_booking_requests" && recordId) {
        navigate(`${basePath}/customer-booking-requests/${encodedId}`);
      } else if (moduleName === "customer_booking_requests" || moduleName === "customer_portal_journey_files") {
        navigate(`${basePath}/customer-booking-requests`);
      } else if (moduleName === "customer_chat") {
        navigate(recordId ? `${basePath}/customer-chat?conversation=${encodedId}` : `${basePath}/customer-chat`);
      } else if ((moduleName === "rental_agreement" || moduleName === "rental_agreements") && recordId) {
        navigate(`${basePath}/rentals/${encodedId}`);
      } else if (moduleName === "rental_agreement" || moduleName === "rental_agreements") {
        navigate(`${basePath}/rentals`);
      } else if (moduleName === "property_offer" || moduleName === "property_offers") {
        const isPortalOffer =
          item.notification_type === "customer_portal" ||
          item.message?.toLowerCase().includes("customer");
        if (isPortalOffer) {
          navigate(recordId ? `${basePath}/buyer-requirements?recordId=${encodedId}` : `${basePath}/buyer-requirements`);
        } else {
          navigate(recordId ? `${basePath}/agencies?tab=offers&recordId=${encodedId}` : `${basePath}/agencies?tab=offers`);
        }
      } else if (moduleName === "agency_sale_booking_requests") {
        navigate(recordId ? `${basePath}/agencies?tab=booking-requests&recordId=${encodedId}` : `${basePath}/agencies?tab=booking-requests`);
      } else if (moduleName === "company_agency_connections" || moduleName === "agency_agreement_versions") {
        navigate(recordId ? `${basePath}/agencies?tab=connections&recordId=${encodedId}` : `${basePath}/agencies?tab=connections`);
      } else if (route) {
        navigate(recordId ? `${basePath}/${route}?recordId=${encodedId}` : `${basePath}/${route}`);
      }
    }
  };

  const authoritativeRole = verifiedAuth?.role || user?.role || "";
  const crmRole = classifyCrmRole(authoritativeRole);

  const isManager = crmRole === "MANAGER";
  const isSales = crmRole === "SALES_USER";
  const isOps = crmRole === "OPERATIONS_USER";
  const isSupport = crmRole === "SUPPORT_USER";
  const isAuditor = crmRole === "AUDITOR";

  const hasPermission = (permission: string): boolean => {
    const targetUser: Record<string, unknown> | null =
      verifiedAuth?.kind === "crm" ? verifiedAuth.user : null;

    if (verifiedAuth?.kind === "crm") {
      if (verifiedAuth.crmRole === "TENANT_ADMIN") {
        return true;
      }
      if (
        targetUser &&
        (targetUser.is_superuser === true || targetUser.is_admin === true)
      ) {
        return true;
      }
    } else {
      const userStr =
        sessionStorage.getItem("user") || localStorage.getItem("user");
      if (!userStr) {
        return false;
      }
      try {
        const storedUser = JSON.parse(userStr);
        const rawRole =
          typeof storedUser.role === "string"
            ? storedUser.role
            : storedUser?.role?.name || storedUser?.role_name || "";
        if (
          storedUser.is_superuser === true ||
          storedUser.is_admin === true ||
          classifyCrmRole(rawRole) === "TENANT_ADMIN"
        ) {
          return true;
        }
      } catch {
        return false;
      }
    }

    const sourceUser = targetUser ?? (() => {
      try {
        const userStr =
          sessionStorage.getItem("user") || localStorage.getItem("user");
        return userStr ? (JSON.parse(userStr) as Record<string, unknown>) : null;
      } catch {
        return null;
      }
    })();

    if (!sourceUser) {
      return false;
    }

    let permissions: any[] = [];
    if (Array.isArray(sourceUser.permissions)) {
      permissions = sourceUser.permissions;
    } else if (
      sourceUser.role &&
      typeof sourceUser.role === "object" &&
      Array.isArray((sourceUser.role as Record<string, unknown>).permissions)
    ) {
      permissions = (sourceUser.role as Record<string, unknown>)
        .permissions as any[];
    } else if (Array.isArray(sourceUser.role_permissions)) {
      permissions = sourceUser.role_permissions;
    }
    const explicitMatch = permissions.some((item) => {
      const pName = typeof item === "string" ? item : item?.name || "";
      const lower = pName.toLowerCase().trim();
      const target = permission.toLowerCase().trim();
      return (
        lower === target ||
        lower === "all" ||
        lower === "*" ||
        lower.startsWith(target.split(".")[0] + ".*")
      );
    });
    if (explicitMatch) return true;

    // The verified CRM session carries the role but no permission list. For Accounts/Deals,
    // use the same role-based fallback as the pages so the sidebar and page checks agree.
    if (permissions.length === 0) {
      const fallback = roleFallbackAllows(permission, authoritativeRole);
      if (fallback !== null) return fallback;
    }
    return false;
  };

  const getNavItems = (): NavItem[] => {

    const dashboardIcon =

      "M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z";

    const peopleIcon =

      "M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2 M9 7a4 4 0 1 0 0-8 4 4 0 0 0 0 8z";

    const accountIcon =

      "M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z";

    const dealIcon =

      "M12 2v20 M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6";

    const activityIcon = "M22 12h-4l-3 9L9 3l-3 9H2";

    const reportIcon = "M18 20V10 M12 20V4 M6 20v-4";

    const pipelineIcon =

      "M3 3h7v7H3z M14 3h7v7h-7z M8.5 14h7v7h-7z M6.5 10v2h5.5v2 M17.5 10v2h-5v2";

    const roleIcon =

      "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z";

    const userIcon = peopleIcon;

    const workflowIcon =

      "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z M10 7h4 M7 10v4 M14 17h-4";

    const settingsIcon =
      "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 2 2 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0l.06.06a2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z";

    const projectIcon =
      "M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5";

    const buildingIcon =
      "M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18M6 22H3m3 0h12m0 0h3M9 6h2m-2 4h2m-2 4h2m-2 4h2m4-12h2m-2 4h2m-2 4h2m-2 4h2";

    const propertyIcon =
      "M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M9 22V12h6v10";

    const buyerRequirementIcon =
      "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2 M9 2h6a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1z M9 12l2 2 4-4";

    const siteVisitIcon =
      "M21 10H3 M16 2v4 M8 2v4 M7 21h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2z M9 15l2 2 4-4";

    const bookingIcon =
      "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8";

    const paymentIcon =
      "M2 7h20v13a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7zm0-3a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v2H2V4zm2 8h4v2H4v-2z";

    const auditLogIcon =
      "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4";

    const documentIcon =
      "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8";

    const isRealEstate = currentIndustry === "real-estate";
    const isSoftware = currentIndustry === "software-company" || currentIndustry === "software_company";
    const softwareRequirementIcon = "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8";
    const softwareEstimateIcon = "M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2z";
    const softwareContractIcon = "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8";
    const softwareProjectIcon = "M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z";
    const softwareSprintIcon = "M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83M2 12h4m12 0h4M4.93 19.07l2.83-2.83m8.48-8.48l2.83-2.83";
    const softwareTimeIcon = "M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm1 10.5V7a1 1 0 0 0-2 0v6a1 1 0 0 0 .5.87l4.5 2.6a1 1 0 0 0 1-1.74z";
    const softwareReportIcon = "M18 20V10 M12 20V4 M6 20v-4";
    const softwareInvoiceIcon = "M2 7h20v13a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7z M2 4a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v2H2V4z M4 12h4v2H4v-2z";
    const supportTicketIcon = "M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z";
    const customerPortalIcon = "M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2 M9 7a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M23 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75";

    // Software delivery lifecycle + warranty/AMC/SLA support. Shown only to roles whose backend permissions allow
    // reading them (software_project.view / software_contract.view / support_ticket.view).
    const softwareLifecycleNav = (): NavItem[] => {
      const items: NavItem[] = [];
      if (hasPermission("software_project.view")) {
        items.push({
          label: "Project Delivery",
          path: `${basePath}/software-project-delivery`,
          // Own glyph: the folder already marks Projects.
          icon: "M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z M3.27 6.96L12 12.01l8.73-5.05 M12 22.08V12",
        });
      }
      if (
        hasPermission("software_project.view") ||
        hasPermission("software_contract.view") ||
        hasPermission("support_ticket.view")
      ) {
        items.push({
          label: "Support & SLA",
          path: `${basePath}/software-support-sla`,
          // Own glyph (a timer, for SLA): the lifebuoy already marks Support Tickets.
          icon: "M10 2h4 M12 14l3-3 M12 22a8 8 0 1 0 0-16 8 8 0 0 0 0 16z",
        });
      }
      return items;
    };

    const pipelineItem: NavItem = {
      label: industryConfig.pipelineLabel,
      path: `${basePath}/pipelines`,
      icon: pipelineIcon,
    };

    const workflowItem: NavItem = {
      label: "Workflows",
      path: `${basePath}/workflows`,
      icon: workflowIcon,
    };

    // Lead Scoring, Sales Forecast and Trash: shown only when the industry configuration enables the
    // module AND the user holds the matching permission (backend still authorizes every request).
    const insightNavItems = (): NavItem[] => {
      const enabled = industryConfig.modules;
      const items: NavItem[] = [];
      // Own targets are open to every CRM user; the team view inside the page needs sales_target.manage.
      if (enabled.includes("sales-targets")) {
        items.push({
          label: "Sales Targets",
          path: `${basePath}/sales-targets`,
          icon: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12z M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
        });
      }
      if (enabled.includes("software-meetings") && hasExtraPermission("activity.view")) {
        items.push({
          label: "Meetings & Calls",
          path: `${basePath}/software-meetings`,
          icon: "M19 4H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2z M16 2v4 M8 2v4 M3 10h18",
        });
      }
      if (enabled.includes("software-tax") && hasPermission("software_invoice.view")) {
        items.push({
          label: "GST & Tax",
          path: `${basePath}/software-tax`,
          icon: "M4 2h16v20l-3-2-2.5 2-2.5-2-2.5 2L7 20l-3 2z M9 15l6-6 M9.5 9.5h.01 M14.5 14.5h.01",
        });
      }
      if (enabled.includes("webhooks") && hasPermission("webhook.manage")) {
        items.push({
          label: "Webhooks",
          path: `${basePath}/webhooks`,
          icon: "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71 M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71",
        });
      }
      if (enabled.includes("lead-scoring") && hasPermission("lead.view")) {
        items.push({
          label: "Lead Scoring",
          path: `${basePath}/lead-scoring`,
          icon: "M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z",
        });
      }
      if (enabled.includes("forecast") && hasPermission("forecast.view")) {
        items.push({
          label: "Sales Forecast",
          path: `${basePath}/forecast`,
          icon: "M3 17l6-6 4 4 8-8 M14 7h7v7",
        });
      }
      if (enabled.includes("customer-booking-requests") && hasPermission("booking.view")) {
        items.push({
          label: "Customer Booking Requests",
          path: `${basePath}/customer-booking-requests`,
          icon: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M9 15l2 2 4-4",
        });
      }
      if (enabled.includes("rentals") && hasPermission("booking.view")) {
        items.push({
          label: "Rentals & Leases",
          path: `${basePath}/rentals`,
          icon: "M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1V11z",
        });
      }
      if (enabled.includes("owner-dashboard") && (hasPermission("property.view") || hasPermission("account.view"))) {
        items.push({
          label: "Owner Dashboard",
          path: `${basePath}/owner-dashboard`,
          icon: "M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M9 22V12h6v10",
        });
      }
      if (enabled.includes("trash") && hasPermission("trash.view")) {
        items.push({
          label: "Trash",
          path: `${basePath}/trash`,
          icon: "M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v6 M14 11v6",
        });
      }
      if (enabled.includes("customer-chat") && hasPermission("customer_chat.access")) {
        items.push({
          label: "Customer Chat",
          path: `${basePath}/customer-chat`,
          icon: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
        });
      }
      if (enabled.includes("emails") && hasPermission("email.view")) {
        items.push({
          label: "Emails",
          path: `${basePath}/emails`,
          icon: "M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z M22 6l-10 7L2 6",
        });
      }
      if (enabled.includes("custom-fields") && hasPermission("custom_field.view")) {
        items.push({
          label: "Custom Fields",
          path: `${basePath}/custom-fields`,
          icon: "M12 5v14 M5 12h14 M3 3h18v18H3z",
        });
      }
      return items;
    };

    // Software menus for Manager, Sales and Operations; the other roles list Support Tickets themselves.
    const softwareSupportNav = (): NavItem[] =>
      isSoftware && hasPermission("support_ticket.view")
        ? [{ label: "Support Tickets", path: `${basePath}/support-tickets`, icon: supportTicketIcon }]
        : [];

    if (isManager) {
      const managerNav: NavItem[] = [
        { label: "Dashboard", path: "/manager/dashboard", icon: dashboardIcon },
        { label: industryConfig.leadLabel, path: `${basePath}/leads`, icon: peopleIcon },
        { label: industryConfig.contactLabel, path: `${basePath}/contacts`, icon: peopleIcon },
        { label: industryConfig.accountLabel, path: `${basePath}/accounts`, icon: accountIcon },
        { label: industryConfig.dealLabel, path: `${basePath}/deals`, icon: dealIcon },
        pipelineItem,
      ];

      if (isRealEstate) {
        managerNav.push(
          { label: "Projects", path: `${basePath}/projects`, icon: projectIcon },
          { label: "Buildings", path: `${basePath}/buildings`, icon: buildingIcon },
          { label: "Properties", path: `${basePath}/properties`, icon: propertyIcon },
          { label: "Requirements", path: `${basePath}/buyer-requirements`, icon: buyerRequirementIcon },
          { label: "Site Visits", path: `${basePath}/site-visits`, icon: siteVisitIcon },
          { label: "Bookings", path: `${basePath}/bookings`, icon: bookingIcon },
          { label: "Payments", path: `${basePath}/payments`, icon: paymentIcon },
        );
      }

      if (isSoftware) {
        managerNav.push(
          { label: "Requirements", path: `${basePath}/software-requirements`, icon: softwareRequirementIcon },
          { label: "Estimates", path: `${basePath}/software-estimates`, icon: softwareEstimateIcon },
          { label: "Contracts", path: `${basePath}/software-contracts`, icon: softwareContractIcon },
          { label: "Projects", path: `${basePath}/software-projects`, icon: softwareProjectIcon },
          { label: "Sprints", path: `${basePath}/software-sprints`, icon: softwareSprintIcon },
          { label: "Time Tracking", path: `${basePath}/software-time-tracking`, icon: softwareTimeIcon },
          { label: "Delivery Reports", path: `${basePath}/software-delivery-reports`, icon: softwareReportIcon },
          ...softwareLifecycleNav(),
          { label: "Invoices & Billing", path: `${basePath}/software-invoices`, icon: softwareInvoiceIcon },
        );
      }

      managerNav.push(
        { label: "Documents", path: `${basePath}/documents`, icon: documentIcon },
        { label: "Activities", path: `${basePath}/activities`, icon: activityIcon },
        { label: "Reports", path: `${basePath}/reports`, icon: reportIcon },
        workflowItem,
      );

      if (isRealEstate || hasPermission("audit.view")) {
        managerNav.push({ label: "Audit Logs", path: `${basePath}/audit-logs`, icon: auditLogIcon });
      }

      managerNav.push(...softwareSupportNav(), ...insightNavItems());

      return managerNav;
    }

    if (isSales) {
      const salesNav: NavItem[] = [
        { label: "Dashboard", path: "/sales/dashboard", icon: dashboardIcon },
      ];

      if (hasPermission("lead.view")) {
        salesNav.push({ label: industryConfig.leadLabel, path: `${basePath}/leads`, icon: peopleIcon });
      }

      if (hasPermission("contact.view")) {
        salesNav.push({ label: industryConfig.contactLabel, path: `${basePath}/contacts`, icon: peopleIcon });
      }

      if (hasPermission("account.view")) {
        salesNav.push({ label: industryConfig.accountLabel, path: `${basePath}/accounts`, icon: accountIcon });
      }

      if (hasPermission("deal.view")) {
        salesNav.push({ label: industryConfig.dealLabel, path: `${basePath}/deals`, icon: dealIcon });
      }

      if (hasPermission("pipeline.view")) salesNav.push(pipelineItem);

      if (isRealEstate) {
        if (hasPermission("project.view") || hasPermission("projects")) {
          salesNav.push({ label: "Projects", path: `${basePath}/projects`, icon: projectIcon });
        }
        if (hasPermission("building.view") || hasPermission("buildings")) {
          salesNav.push({ label: "Buildings", path: `${basePath}/buildings`, icon: buildingIcon });
        }
        if (hasPermission("property.view") || hasPermission("properties")) {
          salesNav.push({ label: "Properties", path: `${basePath}/properties`, icon: propertyIcon });
        }
        if (hasPermission("buyer_requirement.view") || hasPermission("buyer_requirements")) {
          salesNav.push({ label: "Requirements", path: `${basePath}/buyer-requirements`, icon: buyerRequirementIcon });
        }
        if (hasPermission("site_visit.view") || hasPermission("site_visits")) {
          salesNav.push({ label: "Site Visits", path: `${basePath}/site-visits`, icon: siteVisitIcon });
        }
        if (hasPermission("booking.view") || hasPermission("bookings")) {
          salesNav.push({ label: "Bookings", path: `${basePath}/bookings`, icon: bookingIcon });
        }
        if (hasPermission("booking.payment.view") || hasPermission("payments")) {
          salesNav.push({ label: "Payments", path: `${basePath}/payments`, icon: paymentIcon });
        }
      }

      if (hasPermission("document.view") || hasPermission("documents") || isRealEstate) {
        salesNav.push({ label: "Documents", path: `${basePath}/documents`, icon: documentIcon });
      }

      if (hasPermission("task.view")) {
        salesNav.push({ label: "Tasks", path: `${basePath}/tasks`, icon: activityIcon });
      }

      salesNav.push(...softwareSupportNav(), ...insightNavItems());

      return salesNav;
    }

    if (isOps) {
      const opsNav: NavItem[] = [
        { label: "Dashboard", path: "/operations/dashboard", icon: dashboardIcon },
      ];

      if (hasPermission("lead.view")) {
        opsNav.push({ label: industryConfig.leadLabel, path: `${basePath}/leads`, icon: peopleIcon });
      }

      if (hasPermission("contact.view")) {
        opsNav.push({ label: industryConfig.contactLabel, path: `${basePath}/contacts`, icon: peopleIcon });
      }

      if (hasPermission("account.view")) {
        opsNav.push({ label: industryConfig.accountLabel, path: `${basePath}/accounts`, icon: accountIcon });
      }

      if (hasPermission("deal.view")) {
        opsNav.push({ label: industryConfig.dealLabel, path: `${basePath}/deals`, icon: dealIcon });
      }

      if (hasPermission("pipeline.view")) opsNav.push(pipelineItem);

      if (isRealEstate) {
        if (hasPermission("project.view") || hasPermission("projects")) {
          opsNav.push({ label: "Projects", path: `${basePath}/projects`, icon: projectIcon });
        }
        if (hasPermission("building.view") || hasPermission("buildings")) {
          opsNav.push({ label: "Buildings", path: `${basePath}/buildings`, icon: buildingIcon });
        }
        if (hasPermission("property.view") || hasPermission("properties")) {
          opsNav.push({ label: "Properties", path: `${basePath}/properties`, icon: propertyIcon });
        }
        if (hasPermission("buyer_requirement.view") || hasPermission("buyer_requirements")) {
          opsNav.push({ label: "Requirements", path: `${basePath}/buyer-requirements`, icon: buyerRequirementIcon });
        }
        if (hasPermission("site_visit.view") || hasPermission("site_visits")) {
          opsNav.push({ label: "Site Visits", path: `${basePath}/site-visits`, icon: siteVisitIcon });
        }
        if (hasPermission("booking.view") || hasPermission("bookings")) {
          opsNav.push({ label: "Bookings", path: `${basePath}/bookings`, icon: bookingIcon });
        }
        if (hasPermission("booking.payment.view") || hasPermission("payments")) {
          opsNav.push({ label: "Payments", path: `${basePath}/payments`, icon: paymentIcon });
        }
      }

      if (hasPermission("document.view") || hasPermission("documents") || isRealEstate) {
        opsNav.push({ label: "Documents", path: `${basePath}/documents`, icon: documentIcon });
      }

      if (hasPermission("task.view")) {
        opsNav.push({ label: "Tasks", path: `${basePath}/tasks`, icon: activityIcon });
      }

      opsNav.push(...softwareSupportNav(), ...insightNavItems());

      return opsNav;
    }

    if (isSupport || isAuditor) {
      const customNav: NavItem[] = [
        {
          label: "Dashboard",
          path: isSupport ? "/support/dashboard" : "/auditor/dashboard",
          icon: dashboardIcon,
        },
      ];

      if (hasPermission("lead.view")) {
        customNav.push({ label: industryConfig.leadLabel, path: `${basePath}/leads`, icon: peopleIcon });
      }

      if (hasPermission("contact.view")) {
        customNav.push({ label: industryConfig.contactLabel, path: `${basePath}/contacts`, icon: peopleIcon });
      }

      if (hasPermission("account.view")) {
        customNav.push({ label: industryConfig.accountLabel, path: `${basePath}/accounts`, icon: accountIcon });
      }

      if (hasPermission("deal.view")) {
        customNav.push({ label: industryConfig.dealLabel, path: `${basePath}/deals`, icon: dealIcon });
      }

      if (hasPermission("pipeline.view")) customNav.push(pipelineItem);

      if (isRealEstate) {
        if (isAuditor || hasPermission("project.view")) {
          customNav.push({ label: "Projects", path: `${basePath}/projects`, icon: projectIcon });
        }
        if (isAuditor || hasPermission("building.view")) {
          customNav.push({ label: "Buildings", path: `${basePath}/buildings`, icon: buildingIcon });
        }
        if (isAuditor || hasPermission("property.view")) {
          customNav.push({ label: "Properties", path: `${basePath}/properties`, icon: propertyIcon });
        }
        if (isAuditor || hasPermission("buyer_requirement.view")) {
          customNav.push({ label: "Requirements", path: `${basePath}/buyer-requirements`, icon: buyerRequirementIcon });
        }
        if (isAuditor || hasPermission("site_visit.view")) {
          customNav.push({ label: "Site Visits", path: `${basePath}/site-visits`, icon: siteVisitIcon });
        }
        if (isAuditor || hasPermission("booking.view")) {
          customNav.push({ label: "Bookings", path: `${basePath}/bookings`, icon: bookingIcon });
        }
        if (isAuditor || hasPermission("booking.payment.view") || hasPermission("payments")) {
          customNav.push({ label: "Payments", path: `${basePath}/payments`, icon: paymentIcon });
        }
      }

      if (isAuditor || hasPermission("document.view") || hasPermission("documents")) {
        customNav.push({ label: "Documents", path: `${basePath}/documents`, icon: documentIcon });
      }

      if (hasPermission("task.view")) {
        customNav.push({ label: "Tasks", path: `${basePath}/tasks`, icon: activityIcon });
      }

      if (hasPermission("activity.view")) {
        customNav.push({ label: "Activities", path: `${basePath}/activities`, icon: activityIcon });
      }

      if (hasPermission("user.view")) {
        customNav.push({ label: "Users", path: `${basePath}/users`, icon: userIcon });
      }
      if (hasPermission("customer_portal.invite")) {
        customNav.push({ label: "Customer Portal Users", path: `${basePath}/customer-portal-users`, icon: customerPortalIcon });
      }

      if (hasPermission("role.view")) {
        customNav.push({ label: "Roles", path: `${basePath}/roles`, icon: roleIcon });
      }

      if (hasPermission("report.view")) {
        customNav.push({ label: "Reports", path: `${basePath}/reports`, icon: reportIcon });
      }

      if (isAuditor || hasPermission("audit.view")) {
        customNav.push({ label: "Audit Logs", path: `${basePath}/audit-logs`, icon: auditLogIcon });
      }

      if (hasPermission("support_ticket.view") || isSupport || isManager) {
        customNav.push({ label: "Support Tickets", path: `${basePath}/support-tickets`, icon: supportTicketIcon });
      }

      if (isSupport && hasPermission("settings")) {
        customNav.push({ label: "Settings", path: `${basePath}/settings`, icon: settingsIcon });
      }

      customNav.push(...insightNavItems());

      return customNav;
    }

    if (isSoftware) {
      return [
        { label: "Dashboard", path: `${basePath}/dashboard`, icon: dashboardIcon },
        { label: "Leads", path: `${basePath}/leads`, icon: peopleIcon },
        { label: "Contacts", path: `${basePath}/contacts`, icon: peopleIcon },
        { label: "Accounts", path: `${basePath}/accounts`, icon: accountIcon },
        { label: "Deals", path: `${basePath}/deals`, icon: dealIcon },
        { label: "Activities", path: `${basePath}/activities`, icon: activityIcon },
        { label: "Requirements", path: `${basePath}/software-requirements`, icon: softwareRequirementIcon },
        { label: "Estimates", path: `${basePath}/software-estimates`, icon: softwareEstimateIcon },
        { label: "Contracts", path: `${basePath}/software-contracts`, icon: softwareContractIcon },
        { label: "Projects", path: `${basePath}/software-projects`, icon: softwareProjectIcon },
        { label: "Sprints", path: `${basePath}/software-sprints`, icon: softwareSprintIcon },
        { label: "Time Tracking", path: `${basePath}/software-time-tracking`, icon: softwareTimeIcon },
        { label: "Delivery Reports", path: `${basePath}/software-delivery-reports`, icon: softwareReportIcon },
        ...softwareLifecycleNav(),
        { label: "Invoices & Billing", path: `${basePath}/software-invoices`, icon: softwareInvoiceIcon },
        { label: "Support Tickets", path: `${basePath}/support-tickets`, icon: supportTicketIcon },
        { label: "Reports & Analytics", path: `${basePath}/reports`, icon: reportIcon },
        { label: "Users", path: `${basePath}/users`, icon: userIcon },
        ...(hasPermission("customer_portal.invite")
          ? [
              {
                label: "Customer Portal Users",
                path: `${basePath}/customer-portal-users`,
                icon: customerPortalIcon,
              },
            ]
          : []),
        { label: "Roles", path: `${basePath}/roles`, icon: roleIcon },
        { label: "Settings", path: `${basePath}/settings`, icon: settingsIcon },
        {
          label: "Subscription & Billing",
          path: `${basePath}/subscription`,
          icon: "M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 0 0 3-3V8a3 3 0 0 0-3-3H6a3 3 0 0 0-3 3v8a3 3 0 0 0 3 3z",
        },
        {
          label: "Form Builder",
          path: `${basePath}/form-builder`,
          icon: "M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01",
        },
        { label: "Audit Logs", path: `${basePath}/audit-logs`, icon: auditLogIcon },
        ...insightNavItems(),
      ];
    }

    const defaultNav: NavItem[] = [
      { label: "Dashboard", path: `${basePath}/dashboard`, icon: dashboardIcon },
      { label: industryConfig.leadLabel, path: `${basePath}/leads`, icon: peopleIcon },
      { label: industryConfig.contactLabel, path: `${basePath}/contacts`, icon: peopleIcon },
      { label: industryConfig.accountLabel, path: `${basePath}/accounts`, icon: accountIcon },
      { label: industryConfig.dealLabel, path: `${basePath}/deals`, icon: dealIcon },
      pipelineItem,
    ];

    if (isRealEstate) {
      defaultNav.push(
        { label: "Projects", path: `${basePath}/projects`, icon: projectIcon },
        { label: "Buildings", path: `${basePath}/buildings`, icon: buildingIcon },
        { label: "Properties", path: `${basePath}/properties`, icon: propertyIcon },
        { label: "Requirements", path: `${basePath}/buyer-requirements`, icon: buyerRequirementIcon },
        { label: "Site Visits", path: `${basePath}/site-visits`, icon: siteVisitIcon },
        { label: "Bookings", path: `${basePath}/bookings`, icon: bookingIcon },
        { label: "Agencies", path: `${basePath}/agencies`, icon: buildingIcon },
        { label: "Owner Dashboard", path: `${basePath}/owner-dashboard`, icon: propertyIcon },
        { label: "Payments", path: `${basePath}/payments`, icon: paymentIcon },
      );
    }

    if (isSoftware) {
      defaultNav.push(
        { label: "Requirements", path: `${basePath}/software-requirements`, icon: softwareRequirementIcon },
        { label: "Estimates", path: `${basePath}/software-estimates`, icon: softwareEstimateIcon },
        { label: "Contracts", path: `${basePath}/software-contracts`, icon: softwareContractIcon },
        { label: "Projects", path: `${basePath}/software-projects`, icon: softwareProjectIcon },
        { label: "Sprints", path: `${basePath}/software-sprints`, icon: softwareSprintIcon },
        { label: "Time Tracking", path: `${basePath}/software-time-tracking`, icon: softwareTimeIcon },
        { label: "Delivery Reports", path: `${basePath}/software-delivery-reports`, icon: softwareReportIcon },
        ...softwareLifecycleNav(),
        { label: "Invoices & Billing", path: `${basePath}/software-invoices`, icon: softwareInvoiceIcon },
        { label: "Support Tickets", path: `${basePath}/support-tickets`, icon: supportTicketIcon },
      );
    }

    defaultNav.push(
      { label: "Support Tickets", path: `${basePath}/support-tickets`, icon: supportTicketIcon },
      { label: "Documents", path: `${basePath}/documents`, icon: documentIcon },
      { label: "Activities", path: `${basePath}/activities`, icon: activityIcon },
      { label: "Tasks", path: `${basePath}/tasks`, icon: activityIcon },
      { label: "Reports", path: `${basePath}/reports`, icon: reportIcon },
      { label: "Users", path: `${basePath}/users`, icon: userIcon },
      ...(hasPermission("customer_portal.invite")
        ? [
            {
              label: "Customer Portal Users",
              path: `${basePath}/customer-portal-users`,
              icon: customerPortalIcon,
            },
          ]
        : []),
      { label: "Roles", path: `${basePath}/roles`, icon: roleIcon },
      { label: "Settings", path: `${basePath}/settings`, icon: settingsIcon },
      {
        label: "Subscription & Billing",
        path: `${basePath}/subscription`,
        icon: "M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 0 0 3-3V8a3 3 0 0 0-3-3H6a3 3 0 0 0-3 3v8a3 3 0 0 0 3 3z",
      },
      {
        label: "Form Builder",
        path: `${basePath}/form-builder`,
        icon: "M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01",
      },
      workflowItem,
    );

    if (isRealEstate || hasPermission("audit.view")) {
      defaultNav.push({ label: "Audit Logs", path: `${basePath}/audit-logs`, icon: auditLogIcon });
    }

    defaultNav.push(...insightNavItems());

    return defaultNav;

  };

  const navItems = useMemo(() => getNavItems(), [
    currentIndustry,
    isManager,
    isSales,
    isOps,
    isSupport,
    isAuditor,
    industryConfig,
    basePath,
  ]);

  // A paid agency uses this layout as its CRM Workspace and needs a way back to its portal.
  const showAgencyPortalLink = hasPaidAgencyCrmSession();

  const isActiveNavItem = (path: string): boolean => {
    if (path === "/") {
      return location.pathname === "/";
    }
    if (path.endsWith("/customer-portal-users")) {
      return (
        location.pathname.endsWith("/customer-portal-users") ||
        location.pathname.endsWith("/customer-portal/users") ||
        location.pathname.includes("/customer-portal-users/") ||
        location.pathname.includes("/customer-portal/users/")
      );
    }
    return (
      location.pathname === path ||
      location.pathname.startsWith(`${path}/`)
    );
  };

  // Display only: name of the page that is open, shown in the header next to the workspace name.
  const currentPageLabel =
    navItems.find((item) => isActiveNavItem(item.path))?.label ||
    (location.pathname.endsWith("/help") ? "Help" : "");

  // Dynamic menu groups based on active industry
  const menuGroups: MenuGroupConfig[] = useMemo(() => {
    if (isSoftware) {
      return [
        {
          id: "sales-crm",
          title: "Sales & CRM",
          icon: "M20 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2z M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16",
          routes: [
            "/leads",
            "/contacts",
            "/accounts",
            "/deals",
            "/activities",
            "/sales-targets",
            "/software-meetings",
            "/lead-scoring",
            "/forecast",
            "/emails",
          ],
        },
        {
          id: "software-delivery",
          title: "Software Delivery",
          icon: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8",
          routes: [
            "/software-requirements",
            "/software-estimates",
            "/software-contracts",
            "/software-projects",
            "/software-sprints",
            "/software-time-tracking",
            "/software-delivery-reports",
            "/software-project-delivery",
            "/software-support-sla",
            "/software-invoices",
          ],
        },
        {
          id: "customer-support",
          title: "Customer Support",
          icon: "M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z",
          routes: [
            "/support-tickets",
            "/customer-chat",
          ],
        },
        {
          id: "administration",
          title: "Administration",
          icon: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
          routes: [
            "/users",
            "/customer-portal-users",
            "/roles",
            "/subscription",
            "/settings",
            "/form-builder",
            "/custom-fields",
            "/software-tax",
            "/webhooks",
            "/audit-logs",
            "/trash",
          ],
        },
      ];
    }
    return MENU_GROUPS;
  }, [isSoftware]);

  // Standalone dashboard item
  const dashboardItem = navItems.find((item) => item.path.endsWith("/dashboard"));

  // Standalone reports item
  const reportsItem = useMemo(() => {
    const item = navItems.find((item) => item.path.endsWith("/reports"));
    if (item && isSoftware) {
      return { ...item, label: "Reports & Analytics" };
    }
    return item;
  }, [navItems, isSoftware]);

  // Build the grouped items array based on permitted navItems in exact required order
  const groupedMenu = useMemo(() => {
    return menuGroups.map((group) => {
      const items = group.routes
        .map((routeSuffix) => navItems.find((item) => item.path.endsWith(routeSuffix)))
        .filter((item): item is NavItem => Boolean(item));
      return { group, items };
    }).filter(({ items }) => items.length > 0);
  }, [navItems, menuGroups]);

  // Find extra items not in dashboard or any group (if any)
  const extraItems = useMemo(() => {
    return navItems.filter((item) => {
      if (item.path.endsWith("/dashboard") || (isSoftware && item.path.endsWith("/reports"))) return false;
      return !menuGroups.some((g) => g.routes.some((r) => item.path.endsWith(r)));
    });
  }, [navItems, menuGroups, isSoftware]);

  // Collapsible dropdown state - auto-expanded only for the active group
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    menuGroups.forEach((group) => {
      const hasActive = group.routes.some(
        (r) =>
          location.pathname.endsWith(r) ||
          location.pathname.includes(`${r}/`) ||
          (r === "/customer-portal-users" &&
            (location.pathname.endsWith("/customer-portal/users") ||
              location.pathname.includes("/customer-portal/users/")))
      );
      if (hasActive) {
        initial[group.id] = true;
      }
    });
    return initial;
  });

  const prevPathnameRef = useRef(location.pathname);

  // Automatically expand group matching active route ONLY on route navigation
  useEffect(() => {
    if (prevPathnameRef.current !== location.pathname) {
      prevPathnameRef.current = location.pathname;
      menuGroups.forEach((group) => {
        const hasActive = group.routes.some((routeSuffix) => {
          const item = navItems.find((n) => n.path.endsWith(routeSuffix));
          return (
            item &&
            (location.pathname === item.path ||
              location.pathname.startsWith(`${item.path}/`) ||
              (routeSuffix === "/customer-portal-users" &&
                (location.pathname.endsWith("/customer-portal/users") ||
                  location.pathname.includes("/customer-portal/users/"))))
          );
        });
        if (hasActive) {
          setOpenGroups((prev) => ({ ...prev, [group.id]: true }));
        }
      });
    }
  }, [location.pathname, navItems, menuGroups]);

const toggleGroup = (groupId: string) => {
  setOpenGroups((prev) => ({
    ...prev,
    [groupId]: !prev[groupId],
  }));
};

const handleGroupHeaderClick = (groupId: string) => {
  if (isCollapsed) {
    setIsCollapsed(false);
    try {
      sessionStorage.setItem(CRM_SIDEBAR_COLLAPSED_KEY, "false");
    } catch {
      // Ignore
    }
    setOpenGroups((prev) => ({
      ...prev,
      [groupId]: true,
    }));
  } else {
    toggleGroup(groupId);
  }
};

const renderGroupSection = (group: MenuGroupConfig, items: NavItem[]) => {
  const isOpen = Boolean(openGroups[group.id]);
  const hasActiveChild = items.some((item) => isActiveNavItem(item.path));

  return (
    <div key={group.id} className="nav-group-section">
      <button
        type="button"
        className={`nav-group-header ${hasActiveChild ? "has-active" : ""}`}
        onClick={() => handleGroupHeaderClick(group.id)}
        aria-expanded={isOpen}
        title={isCollapsed ? group.title : undefined}
      >
        <svg
          className="nav-icon"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d={group.icon} />
        </svg>
        <span className="nav-group-title">{group.title}</span>
        <svg
          className={`nav-group-chevron ${isOpen ? "open" : ""}`}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <polyline points="9 18 15 12 9 6" />
        </svg>
        {isCollapsed && (
          <span className="sidebar-floating-tooltip">{group.title}</span>
        )}
      </button>

      <AnimatePresence initial={false}>
        {isOpen && (
          <motion.div
            className="nav-group-children"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{
              duration: prefersReduced ? 0 : 0.22,
              ease: [0.16, 1, 0.3, 1],
            }}
            style={{ overflow: "hidden" }}
          >
            {items.map((item) => {
              const active = isActiveNavItem(item.path);
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`nav-subitem ${active ? "active" : ""}`}
                  onClick={() => setIsSidebarOpen(false)}
                >
                  <svg
                    className="nav-subitem-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d={item.icon} />
                  </svg>
                  <span className="nav-subitem-label">{item.label}</span>
                </Link>
              );
            })}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

return (
  <MotionConfig reducedMotion="never">
    <div className={`dashboard-wrapper ${theme}${currentIndustry ? ` ws-${currentIndustry}` : ""}`}>

      {isSidebarOpen && (
        <div

          className="sidebar-overlay"

          onClick={() => setIsSidebarOpen(false)}

        />

      )}

      <aside className={`dashboard-sidebar ${isCollapsed ? "collapsed" : "expanded"} ${isSidebarOpen ? "open" : ""}`}>
        <div className="sidebar-brand">
          <div className="sidebar-brand-top">
            <div className="brand-logo-container">
              <div
                className="brand-logo-text"
                style={{ display: "flex", alignItems: "center", gap: "10px", minWidth: 0 }}
              >
                {tenant?.logo_url && !brandLogoFailed ? (
                  <>
                    <img
                      src={tenant.logo_url}
                      alt={tenant.name || "Company Logo"}
                      className="brand-custom-logo"
                      onError={() => setBrandLogoFailed(true)}
                    />
                    <h2
                      className="brand-full-heading brand-company-heading"
                      style={{ margin: 0 }}
                      title={tenant.name}
                    >
                      {tenant.name && tenant.name !== "Unknown" ? tenant.name : "SCuilONE"}
                    </h2>
                  </>
                ) : (
                  <>
                    {currentIndustry === "education-consulting" && (
                      <svg
                        className="brand-icon"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        style={{
                          marginRight: "8px",
                          width: "24px",
                          height: "24px",
                          flexShrink: 0,
                        }}
                      >
                        <path d="M22 10v6M2 10l10-5 10 5-10 5z" />
                        <path d="M6 12v5c3 3 9 3 12 0v-5" />
                      </svg>
                    )}

                    <h2 className="brand-full-heading" style={{ margin: 0 }}>
                      <span className="text-blue">SCuil</span>
                      <span className="text-white">ONE</span>
                    </h2>
                  </>
                )}
              </div>
            </div>

            <button
              type="button"
              className="sidebar-toggle-btn"
              onClick={handleToggleSidebar}
              title={isCollapsed ? "Expand Menu" : "Collapse Menu"}
              aria-label={isCollapsed ? "Expand Menu" : "Collapse Menu"}
            >
              <svg
                className={`sidebar-toggle-arrow ${isCollapsed ? "collapsed" : "expanded"}`}
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <polyline points="15 18 9 12 15 6" />
              </svg>
            </button>
          </div>

          <div
            className="brand-subtitle"
            title={industrySubtitle}
            style={{
              paddingLeft:
                currentIndustry === "education-consulting" ? "32px" : "0",
            }}
          >
            {industrySubtitle}
          </div>
        </div>

        <nav className="sidebar-nav">
          {/* Standalone Dashboard Item */}
          {dashboardItem && (
            <Link
              to={dashboardItem.path}
              className={`nav-standalone-item ${
                isActiveNavItem(dashboardItem.path) ? "active" : ""
              }`}
              onClick={() => setIsSidebarOpen(false)}
              title={isCollapsed ? dashboardItem.label : undefined}
            >
              <svg
                className="nav-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d={dashboardItem.icon} />
              </svg>
              <span className="nav-item-label">{dashboardItem.label}</span>
              {isCollapsed && (
                <span className="sidebar-floating-tooltip">{dashboardItem.label}</span>
              )}
            </Link>
          )}

          {showAgencyPortalLink && (
            <Link
              to="/agency/dashboard"
              className="nav-standalone-item"
              onClick={() => setIsSidebarOpen(false)}
              title={isCollapsed ? "Agency Portal" : undefined}
            >
              <svg
                className="nav-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M6 2h12a2 2 0 0 1 2 2v18H4V4a2 2 0 0 1 2-2z M9 22v-4h6v4 M8 6h.01 M16 6h.01 M8 10h.01 M16 10h.01 M8 14h.01 M16 14h.01" />
              </svg>
              <span className="nav-item-label">Agency Portal</span>
              {isCollapsed && (
                <span className="sidebar-floating-tooltip">Agency Portal</span>
              )}
            </Link>
          )}

          {/* Navigation Items */}
          {isSoftware ? (
            <>
              {/* Sales & CRM */}
              {groupedMenu.find((g) => g.group.id === "sales-crm") &&
                renderGroupSection(
                  groupedMenu.find((g) => g.group.id === "sales-crm")!.group,
                  groupedMenu.find((g) => g.group.id === "sales-crm")!.items
                )}

              {/* Software Delivery */}
              {groupedMenu.find((g) => g.group.id === "software-delivery") &&
                renderGroupSection(
                  groupedMenu.find((g) => g.group.id === "software-delivery")!.group,
                  groupedMenu.find((g) => g.group.id === "software-delivery")!.items
                )}

              {/* Customer Support */}
              {groupedMenu.find((g) => g.group.id === "customer-support") &&
                renderGroupSection(
                  groupedMenu.find((g) => g.group.id === "customer-support")!.group,
                  groupedMenu.find((g) => g.group.id === "customer-support")!.items
                )}

              {/* Standalone Reports & Analytics */}
              {reportsItem && (
                <Link
                  to={reportsItem.path}
                  className={`nav-standalone-item ${
                    isActiveNavItem(reportsItem.path) ? "active" : ""
                  }`}
                  onClick={() => setIsSidebarOpen(false)}
                  title={isCollapsed ? reportsItem.label : undefined}
                >
                  <svg
                    className="nav-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d={reportsItem.icon} />
                  </svg>
                  <span className="nav-item-label">{reportsItem.label}</span>
                  {isCollapsed && (
                    <span className="sidebar-floating-tooltip">{reportsItem.label}</span>
                  )}
                </Link>
              )}

              {/* Administration */}
              {groupedMenu.find((g) => g.group.id === "administration") &&
                renderGroupSection(
                  groupedMenu.find((g) => g.group.id === "administration")!.group,
                  groupedMenu.find((g) => g.group.id === "administration")!.items
                )}
            </>
          ) : (
            <>
              {groupedMenu.map(({ group, items }) => renderGroupSection(group, items))}
              {extraItems.map((item) => (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`nav-standalone-item ${
                    isActiveNavItem(item.path) ? "active" : ""
                  }`}
                  onClick={() => setIsSidebarOpen(false)}
                  title={isCollapsed ? item.label : undefined}
                >
                  <svg
                    className="nav-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d={item.icon} />
                  </svg>
                  <span className="nav-item-label">{item.label}</span>
                  {isCollapsed && (
                    <span className="sidebar-floating-tooltip">{item.label}</span>
                  )}
                </Link>
              ))}
            </>
          )}
        </nav>

        <div className="sidebar-bottom">
          {!isCollapsed && reportsItem && (currentIndustry === "software-company" || currentIndustry === "real-estate") && (
            <div className="sidebar-promo-card">
              <div className="sidebar-promo-top">
                <div className="sidebar-promo-copy">
                  <div className="sidebar-promo-title">
                    {currentIndustry === "real-estate" ? (
                      <>
                        Grow Your <span>Real Estate Business</span>
                      </>
                    ) : (
                      <>
                        Grow Your Business with <span>SCuilONE</span>
                      </>
                    )}
                  </div>
                </div>
                <svg
                  className="sidebar-promo-rocket"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z" />
                  <path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z" />
                  <path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0" />
                  <path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5" />
                </svg>
              </div>
              <Link
                to={reportsItem.path}
                className="sidebar-promo-btn"
                onClick={() => setIsSidebarOpen(false)}
              >
                View Reports &rarr;
              </Link>
            </div>
          )}

          <Link
            to={`${basePath}/help`}
            className={`nav-item ${location.pathname.endsWith("/help") ? "active" : ""}`}
            onClick={() => setIsSidebarOpen(false)}
            title={isCollapsed ? "Help" : undefined}
          >
            <svg
              className="nav-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <circle cx="12" cy="12" r="10" />
              <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
            <span className="nav-item-label">Help</span>
            {isCollapsed && <span className="sidebar-floating-tooltip">Help</span>}
          </Link>

          <button
            type="button"
            className="nav-item logout-btn"
            onClick={handleLogout}
            title={isCollapsed ? "Logout" : undefined}
          >
            <svg
              className="nav-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            <span className="nav-item-label">Logout</span>
            {isCollapsed && <span className="sidebar-floating-tooltip">Logout</span>}
          </button>
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="dashboard-header">
          <div className="header-left">
            <button

              className="mobile-menu-btn"

              onClick={() => setIsSidebarOpen(true)}

              aria-label="Open Menu"
            >
              <svg

                viewBox="0 0 24 24"

                fill="none"

                stroke="currentColor"

                strokeWidth="2"

                strokeLinecap="round"

                strokeLinejoin="round"
              >
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>

            <MyStoreDropdown
              tenant={tenant}
              currentIndustry={currentIndustry}
            />

            {currentPageLabel && (
              <span className="header-page-title" aria-current="page">
                {currentPageLabel}
              </span>
            )}

            <GlobalSearch
              placeholder={
                currentIndustry === "education-consulting"
                  ? "Search leads, students, universities..."
                  : "Search leads, contacts, accounts, deals..."
              }
            />
          </div>

          <div className="header-right">
            <button

              className="theme-toggle"

              onClick={toggleTheme}

              aria-label={

                theme === "light"

                  ? "Switch to dark mode"

                  : "Switch to light mode"

              }
            >

              {theme === "light" ? (
                <svg

                  viewBox="0 0 24 24"

                  fill="none"

                  stroke="currentColor"

                  strokeWidth="2"

                  strokeLinecap="round"

                  strokeLinejoin="round"
                >
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>

              ) : (
                <svg

                  viewBox="0 0 24 24"

                  fill="none"

                  stroke="currentColor"

                  strokeWidth="2"

                  strokeLinecap="round"

                  strokeLinejoin="round"
                >
                  <circle cx="12" cy="12" r="5" />
                  <line x1="12" y1="1" x2="12" y2="3" />
                  <line x1="12" y1="21" x2="12" y2="23" />
                  <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
                  <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
                  <line x1="1" y1="12" x2="3" y2="12" />
                  <line x1="21" y1="12" x2="23" y2="12" />
                  <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
                  <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
                </svg>

              )}
            </button>

            <div className="notification-wrapper" ref={notificationWrapperRef}>
              <button
                type="button"
                className={`notification-btn ${isBellRinging ? "bell-ringing" : ""}`}
                aria-label={`Notifications${
                  unreadCount ? `, ${unreadCount} unread` : ""
                }`}
                aria-expanded={isNotificationOpen}
                onClick={() => {
                  const willOpen = !isNotificationOpen;
                  setIsNotificationOpen(willOpen);
                  if (willOpen) {
                    void loadNotifications(true);
                  }
                }}
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                  <path d="M13.73 21a2 2 0 0 1-3.46 0" />
                </svg>

                {unreadCount > 0 && (
                  <span className="notification-badge">
                    {unreadCount > 99 ? "99+" : unreadCount}
                  </span>
                )}
              </button>

              <AnimatePresence>
                {isNotificationOpen && (
                  <motion.div
                    className="notification-panel"
                    role="dialog"
                    aria-label="Notifications panel"
                    initial={{ opacity: 0, y: prefersReduced ? 0 : -10, scale: prefersReduced ? 1 : 0.96 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: prefersReduced ? 0 : -8, scale: prefersReduced ? 1 : 0.97 }}
                    transition={{ duration: prefersReduced ? 0 : 0.2, ease: [0.16, 1, 0.3, 1] }}
                  >
                  <div className="notification-panel-header">
                    <div className="notification-header-row">
                      <h3 className="notification-heading">Notifications</h3>
                      <button
                        type="button"
                        className="notification-close-btn"
                        onClick={() => setIsNotificationOpen(false)}
                        aria-label="Close notifications"
                        title="Close"
                      >
                        <svg
                          width="14"
                          height="14"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2.5"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          aria-hidden="true"
                        >
                          <line x1="18" y1="6" x2="6" y2="18" />
                          <line x1="6" y1="6" x2="18" y2="18" />
                        </svg>
                      </button>
                    </div>

                    <div className="notification-sub-bar">
                      <span className="notification-unread-count">
                        {unreadCount} unread
                      </span>
                      <button
                        type="button"
                        className="notification-mark-all"
                        disabled={unreadCount === 0}
                        onClick={() => void handleMarkAllAsRead()}
                        title="Mark all notifications as read"
                      >
                        Mark all read
                      </button>
                    </div>
                  </div>

                  {notificationError && (
                    <p className="notification-error" role="alert">
                      {notificationError}
                    </p>
                  )}

                  {isNotificationLoading && notifications.length === 0 ? (
                    <div className="notification-empty" role="status">
                      <div className="notification-spinner" aria-hidden="true" />
                      <span>Loading notifications...</span>
                    </div>
                  ) : notifications.length === 0 ? (
                    <div className="notification-empty" role="status">
                      <span className="notification-empty-icon" aria-hidden="true">
                        ♧
                      </span>
                      <strong>You're all caught up</strong>
                      <p>New notifications will appear here.</p>
                    </div>
                  ) : (
                    <div
                      className="notification-list"
                      role="feed"
                      aria-label="Notification list"
                    >
                      {notifications.map((item) => (
                        <button
                          type="button"
                          key={item.id}
                          className={`notification-item ${
                            item.is_read ? "is-read" : "is-unread"
                          }`}
                          onClick={() => void handleNotificationClick(item)}
                        >
                          <span
                            className="notification-item-icon"
                            aria-hidden="true"
                          >
                            {item.is_read ? "○" : "●"}
                          </span>

                          <span className="notification-item-content">
                            <strong className="notification-item-title">
                              {item.title}
                            </strong>
                            <span className="notification-item-msg">
                              {item.message}
                            </span>
                            <small className="notification-item-time">
                              {formatNotificationTime(item.created_at)}
                            </small>
                          </span>

                          {!item.is_read && (
                            <span
                              className="notification-unread-dot"
                              aria-label="Unread notification"
                            />
                          )}
                        </button>
                      ))}
                    </div>
                  )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            <ProfileDropdown
              displayName={user?.name || "User"}
              subtitle={user?.email || verifiedAuth?.role || user?.role || ""}
              badgeLabel={verifiedAuth?.role || user?.role || undefined}
              avatarUrl={profilePhoto}
              initials={user?.name?.charAt(0).toUpperCase() || "U"}
              onMyProfile={() => navigate(`${basePath}/profile`)}
              onAccountSettings={() => navigate(`${basePath}/settings`)}
              onSignOut={() => {
                void signOutAndRedirect();
              }}
            />
          </div>
        </header>

        <div className="dashboard-content">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: prefersReduced ? 0 : 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: prefersReduced ? 0 : 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="dashboard-page-transition-wrapper"
            style={{ width: "100%", minWidth: 0 }}
          >
            <Suspense fallback={<RouteLoader inline />}>
              {children}
            </Suspense>
          </motion.div>
        </div>
      </main>
    </div >
  </MotionConfig>
);

}
