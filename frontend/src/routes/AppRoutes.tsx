import { Suspense, lazy, useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Routes, Route, Navigate, useParams } from "react-router-dom";

import Login from "../pages/auth/Login";
import ProtectedRoute, { useVerifiedAuth } from "../components/layout/ProtectedRoute";
import { tryNormalizeIndustry } from "../utils/industryUtils";
import { isAgencyPortalSession } from "../utils/authRouting";
import {
  getSynchronouslyValidCachedSession,
  verifyExistingSession,
} from "../services/authSession";
import { hasDedicatedAgencyToken } from "../services/agencyAuthService";
import { getPlatformAccessToken } from "../services/platformApiClient";
import AuthErrorState from "../components/common/AuthErrorState";
import RouteLoader from "../components/common/RouteLoader";

/* Dedicated Activities page */

/* Dedicated Tasks page */

/* Keep these pages as placeholders */

import { getIndustryConfig } from "../config/industryConfig";

/* Customer Support & Customer Portal Modules */

/* Real Estate Agency Portal & Company Collaboration Modules */

/*
 * Route-level code splitting: only the login screen and the auth/routing shell are in the entry bundle.
 * Every other page, layout and portal is fetched the first time its route is opened.
 */
const Register = lazy(() => import("../pages/auth/Register"));
const MFA = lazy(() => import("../pages/auth/MFA"));
const ForgotPassword = lazy(() => import("../pages/auth/ForgotPassword"));
const VerifyResetOTP = lazy(() => import("../pages/auth/VerifyResetOTP"));
const ResetPassword = lazy(() => import("../pages/auth/ResetPassword"));
const CompleteProfile = lazy(() => import("../pages/auth/CompleteProfile"));
const AcceptInvitation = lazy(() => import("../pages/auth/AcceptInvitation"));
const PublicLeadCapture = lazy(() => import("../pages/public/PublicLeadCapture"));
const ChangeTemporaryPassword = lazy(() => import("../pages/auth/ChangeTemporaryPassword"));
const Workflows = lazy(() => import("../pages/workflows/Workflows"));
const DashboardLayout = lazy(() => import("../components/layout/DashboardLayout"));
const MFASetup = lazy(() => import("../pages/auth/MFASetup"));
const RealEstateDashboard = lazy(() => import("../pages/dashboard/RealEstateDashboard"));
const EducationConsultingDashboard = lazy(() => import("../pages/dashboard/EducationConsultingDashboard"));
const SoftwareCompanyDashboard = lazy(() => import("../pages/dashboard/SoftwareCompanyDashboard"));
const TrainingInstituteDashboard = lazy(() => import("../pages/dashboard/TrainingInstituteDashboard"));
const DigitalMarketingAgencyDashboard = lazy(() => import("../pages/dashboard/DigitalMarketingAgencyDashboard"));
const InsuranceAgencyDashboard = lazy(() => import("../pages/dashboard/InsuranceAgencyDashboard"));
const IndustryDashboard = lazy(() => import("../pages/dashboard/IndustryDashboard"));
const ManagerDashboard = lazy(() => import("../pages/dashboard/ManagerDashboard"));
const SalesDashboard = lazy(() => import("../pages/dashboard/SalesDashboard"));
const OperationsDashboard = lazy(() => import("../pages/dashboard/OperationsDashboard"));
const SupportDashboard = lazy(() => import("../pages/dashboard/SupportDashboard"));
const AuditorDashboard = lazy(() => import("../pages/dashboard/AuditorDashboard"));
const Users = lazy(() => import("../pages/users/Users"));
const Leads = lazy(() => import("../pages/leads/Leads"));
const LeadWorkspace = lazy(() => import("../pages/leads/LeadWorkspace"));
const Contacts = lazy(() => import("../pages/contacts/Contacts"));
const Accounts = lazy(() => import("../pages/accounts/Accounts"));
const Deals = lazy(() => import("../pages/deals/Deals"));
const MyProfile = lazy(() => import("../pages/profile/MyProfile"));
const CompanyProfile = lazy(() => import("../pages/company/CompanyProfile"));
const FormBuilder = lazy(() => import("../pages/form-builder/FormBuilder"));
const Pipelines = lazy(() => import("../pages/pipelines/Pipelines"));
const Activities = lazy(() => import("../pages/activities/Activities"));
const Tasks = lazy(() => import("../pages/tasks/Tasks"));
const IndustrySettings = lazy(() => import("../pages/settings/IndustrySettings"));
const Reports = lazy(() => import("../pages/dashboard/Reports"));
const Trash = lazy(() => import("../pages/trash/Trash"));
const CustomerBookingRequests = lazy(() => import("../pages/booking-workflow/CustomerBookingRequests"));
const Rentals = lazy(() => import("../pages/rentals/Rentals"));
const RentalAgreementDetail = lazy(() => import("../pages/rentals/RentalAgreementDetail"));
const CustomerPortalRentals = lazy(() => import("../pages/portal/CustomerPortalRentals"));
const CustomerPortalRentalDetail = lazy(() => import("../pages/portal/CustomerPortalRentalDetail"));
const CustomerBookingRequestDetail = lazy(() => import("../pages/booking-workflow/CustomerBookingRequestDetail"));
const InsightShortcuts = lazy(() => import("../components/dashboard/InsightShortcuts"));
const SalesForecast = lazy(() => import("../pages/forecast/SalesForecast"));
const LeadScoring = lazy(() => import("../pages/lead-scoring/LeadScoring"));
const CustomerChat = lazy(() => import("../pages/customer-chat/CustomerChat"));
const EmailLogs = lazy(() => import("../pages/emails/EmailLogs"));
const CustomFields = lazy(() => import("../pages/custom-fields/CustomFields"));
const Roles = lazy(() => import("../pages/roles/Roles"));
const Permissions = lazy(() => import("../pages/permissions/Permissions"));
const Projects = lazy(() => import("../pages/projects/Projects"));
const Buildings = lazy(() => import("../pages/buildings/Buildings"));
const Properties = lazy(() => import("../pages/properties/Properties"));
const BuyerRequirements = lazy(() => import("../pages/buyer-requirements/BuyerRequirements"));
const SiteVisits = lazy(() => import("../pages/site-visits/SiteVisits"));
const Bookings = lazy(() => import("../pages/bookings/Bookings"));
const Payments = lazy(() => import("../pages/payments/Payments"));
const AuditLogs = lazy(() => import("../pages/audit-logs/AuditLogs"));
const Documents = lazy(() => import("../pages/documents/Documents"));
const SoftwareRequirements = lazy(() => import("../pages/software/SoftwareRequirements"));
const SoftwareEstimates = lazy(() => import("../pages/software/SoftwareEstimates"));
const SoftwareContracts = lazy(() => import("../pages/software/SoftwareContracts"));
const SoftwareProjects = lazy(() => import("../pages/software/SoftwareProjects"));
const SoftwareSprints = lazy(() => import("../pages/software/SoftwareSprints"));
const SoftwareTimeTracking = lazy(() => import("../pages/software/SoftwareTimeTracking"));
const SoftwareDeliveryReports = lazy(() => import("../pages/software/SoftwareDeliveryReports"));
const SoftwareProjectDelivery = lazy(() => import("../pages/software/SoftwareProjectDelivery"));
const SoftwareSupportSla = lazy(() => import("../pages/software/SoftwareSupportSla"));
const SoftwareInvoices = lazy(() => import("../pages/software/SoftwareInvoices"));
const SalesTargetsPage = lazy(() => import("../pages/sales-targets/SalesTargetsPage"));
const TeamSalesTargetsPage = lazy(() => import("../pages/sales-targets/TeamSalesTargetsPage"));
const WebhooksPage = lazy(() => import("../pages/webhooks/WebhooksPage"));
const SoftwareMeetings = lazy(() => import("../pages/software/SoftwareMeetings"));
const SoftwareTaxSettings = lazy(() => import("../pages/software/SoftwareTaxSettings"));
const SupportTickets = lazy(() => import("../pages/support/SupportTickets"));
const CustomerPortalUsers = lazy(() => import("../pages/customer-portal/CustomerPortalUsers"));
const CustomerPortalProtectedRoute = lazy(() => import("../components/portal/CustomerPortalProtectedRoute"));
const CustomerPortalLayout = lazy(() => import("../components/portal/CustomerPortalLayout"));
const CustomerPortalLogin = lazy(() => import("../pages/portal/CustomerPortalLogin"));
const CustomerPortalForgotPassword = lazy(() => import("../pages/portal/CustomerPortalForgotPassword"));
const CustomerPortalResetPassword = lazy(() => import("../pages/portal/CustomerPortalResetPassword"));
const CustomerPortalActivate = lazy(() => import("../pages/portal/CustomerPortalActivate"));
const CustomerPortalDashboard = lazy(() => import("../pages/portal/CustomerPortalDashboard"));
const CustomerPortalEstimates = lazy(() => import("../pages/portal/CustomerPortalEstimates"));
const CustomerPortalContracts = lazy(() => import("../pages/portal/CustomerPortalContracts"));
const CustomerPortalProjects = lazy(() => import("../pages/portal/CustomerPortalProjects"));
const CustomerPortalInvoices = lazy(() => import("../pages/portal/CustomerPortalInvoices"));
const CustomerPortalDocuments = lazy(() => import("../pages/portal/CustomerPortalDocuments"));
const CustomerPortalTickets = lazy(() => import("../pages/portal/CustomerPortalTickets"));
const CustomerPortalTicketDetails = lazy(() => import("../pages/portal/CustomerPortalTicketDetails"));
const CustomerPortalRealEstate = lazy(() => import("../pages/portal/CustomerPortalRealEstate"));
const CustomerPortalProfile = lazy(() => import("../pages/portal/CustomerPortalProfile"));
const CustomerPortalNotificationsPage = lazy(() => import("../pages/portal/CustomerPortalNotificationsPage"));
const CustomerPortalBuyerRequirements = lazy(() => import("../pages/portal/CustomerPortalBuyerRequirements"));
const CustomerPortalBuyerRequirementDetail = lazy(() => import("../pages/portal/CustomerPortalBuyerRequirementDetail"));
const CustomerPortalShortlist = lazy(() => import("../pages/portal/CustomerPortalShortlist"));
const CustomerPortalBookingJourney = lazy(() => import("../pages/portal/CustomerPortalBookingJourney"));
const CustomerPortalBookingRequests = lazy(() => import("../pages/portal/CustomerPortalBookingRequests"));
const CustomerPortalBookingRequestDetail = lazy(() => import("../pages/portal/CustomerPortalBookingRequestDetail"));
const CustomerPortalChat = lazy(() => import("../pages/portal/CustomerPortalChat"));
const CustomerPortalSoftwareRequirements = lazy(() => import("../pages/portal/CustomerPortalSoftwareRequirements"));
const CustomerPortalWarranties = lazy(() => import("../pages/portal/CustomerPortalWarranties"));
const CustomerPortalChangeRequests = lazy(() => import("../pages/portal/CustomerPortalChangeRequests"));
const CustomerPortalAiAssistant = lazy(() => import("../pages/portal/CustomerPortalAiAssistant"));
const SubscriptionBilling = lazy(() => import("../pages/billing/SubscriptionBilling"));
const UnsubscribeReminder = lazy(() => import("../pages/billing/UnsubscribeReminder"));
const OwnerPortalProtectedRoute = lazy(() => import("../components/owner/OwnerPortalProtectedRoute"));
const OwnerPortalLayout = lazy(() => import("../components/owner/OwnerPortalLayout"));
const OwnerPortalLogin = lazy(() => import("../pages/owner/OwnerPortalLogin"));
const OwnerDashboard = lazy(() => import("../pages/owner/OwnerDashboard"));
const CrmOwnersConsole = lazy(() => import("../pages/owner/CrmOwnersConsole"));
const PlatformProtectedRoute = lazy(() => import("../components/platform/PlatformProtectedRoute"));
const PlatformLayout = lazy(() => import("../components/platform/PlatformLayout"));
const PlatformLogin = lazy(() => import("../pages/platform/PlatformLogin"));
const PlatformDashboardPage = lazy(() => import("../pages/platform/PlatformDashboardPage"));
const PlatformDashboardRoute = lazy(() => import("../pages/platform/PlatformDashboardRoute"));
const PlatformTenantsPage = lazy(() => import("../pages/platform/PlatformTenantsPage"));
const PlatformEmployeesTeamsPage = lazy(() => import("../pages/platform/PlatformEmployeesTeamsPage"));
const PlatformRolesPermissionsPage = lazy(() => import("../pages/platform/PlatformRolesPermissionsPage"));
const PlatformSupportKbPage = lazy(() => import("../pages/platform/PlatformSupportKbPage"));
const PlatformBillingSubsPage = lazy(() => import("../pages/platform/PlatformBillingSubsPage"));
const PlatformSalesFinancePage = lazy(() => import("../pages/platform/PlatformSalesFinancePage"));
const PlatformTechSecurityAuditPage = lazy(() => import("../pages/platform/PlatformTechSecurityAuditPage"));
const PlatformAnalyticsSettingsPage = lazy(() => import("../pages/platform/PlatformAnalyticsSettingsPage"));
const PlatformProfilePage = lazy(() => import("../pages/platform/PlatformProfilePage"));
const AgencyLayout = lazy(() => import("../components/agency/AgencyLayout"));
const AgencyLogin = lazy(() => import("../pages/agency/AgencyLogin"));
const AgencyOnboarding = lazy(() => import("../pages/agency/AgencyOnboarding"));
const AgencyDashboard = lazy(() => import("../pages/agency/AgencyDashboard"));
const AgencySharedProperties = lazy(() => import("../pages/agency/AgencySharedProperties"));
const AgencyLeads = lazy(() => import("../pages/agency/AgencyLeads"));
const AgencyRequirementsMatches = lazy(() => import("../pages/agency/AgencyRequirementsMatches"));
const AgencySiteVisitsOffers = lazy(() => import("../pages/agency/AgencySiteVisitsOffers"));
const AgencyBookings = lazy(() => import("../pages/agency/AgencyBookings"));
const AgencyConnections = lazy(() => import("../pages/agency/AgencyConnections"));
const AgencyCommissions = lazy(() => import("../pages/agency/AgencyCommissions"));
const AgencyTeam = lazy(() => import("../pages/agency/AgencyTeam"));
const AgencyNotifications = lazy(() => import("../pages/agency/AgencyNotifications"));
const AgencyUpgrade = lazy(() => import("../pages/agency/AgencyUpgrade"));
const CompanyAgencyCollaboration = lazy(() => import("../pages/agencies/CompanyAgencyCollaboration"));
const Help = lazy(() => import("../pages/dashboard/Placeholders").then((m) => ({ default: m.Help })));

function DashboardResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);

  if (!normalized) {
    return (
      <AuthErrorState
        title="Unsupported Industry"
        message={`The workspace industry "${industry || ""}" is not recognized. Please sign in again or contact support.`}
      />
    );
  }

  switch (normalized) {
    case "software-company":
      return <SoftwareCompanyDashboard />;
    case "education-consulting":
      return <EducationConsultingDashboard />;
    case "training-institute":
      return <TrainingInstituteDashboard />;
    case "digital-marketing-agency":
      return <DigitalMarketingAgencyDashboard />;
    case "insurance-agency":
      return <InsuranceAgencyDashboard />;
    case "real-estate":
      return <RealEstateDashboard />;
    default:
      return <IndustryDashboard />;
  }
}

/**
 * Opens a module page only for industries whose configuration (config/industryConfig.ts) enables it;
 * otherwise the user is sent back to their dashboard. Authorization itself stays with the backend.
 */
function IndustryModuleGate({ module, children }: { module: string; children: ReactNode }) {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (!normalized) {
    return <Navigate to="/empty" replace />;
  }
  if (!getIndustryConfig(normalized).modules.includes(module)) {
    return <Navigate to={`/${normalized}/dashboard`} replace />;
  }
  return <>{children}</>;
}

function ModuleRedirect({ target }: { target: string }) {
  const verifiedAuth = useVerifiedAuth();
  if (!verifiedAuth) {
    return <Navigate to="/login" replace />;
  }
  if (verifiedAuth.kind === "platform" || isAgencyPortalSession(verifiedAuth)) {
    return <Navigate to={verifiedAuth.destination} replace />;
  }

  const slug = verifiedAuth.industrySlug;
  if (!slug) {
    return <Navigate to={verifiedAuth.destination} replace />;
  }

  let finalTarget = target;
  if (slug === "software-company") {
    if (target === "projects") finalTarget = "software-projects";
    if (target === "buyer-requirements" || target === "requirements") finalTarget = "software-requirements";
    if (target === "estimates") finalTarget = "software-estimates";
    if (target === "contracts") finalTarget = "software-contracts";
    if (target === "sprints") finalTarget = "software-sprints";
    if (target === "time-tracking") finalTarget = "software-time-tracking";
    if (target === "delivery-reports") finalTarget = "software-delivery-reports";
    if (target === "invoices") finalTarget = "software-invoices";
  } else if (slug === "real-estate") {
    if (target === "requirements" || target === "software-requirements") finalTarget = "buyer-requirements";
    if (target === "software-projects") finalTarget = "projects";
  }
  return <Navigate to={`/${slug}/${finalTarget}`} replace />;
}

function ProjectsResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (normalized === "software-company") {
    return <Navigate to={`/software-company/software-projects`} replace />;
  }
  return (
    <DashboardLayout>
      <Projects />
    </DashboardLayout>
  );
}

function RequirementsResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (normalized === "software-company") {
    return <Navigate to={`/software-company/software-requirements`} replace />;
  }
  return (
    <DashboardLayout>
      <BuyerRequirements />
    </DashboardLayout>
  );
}

function EstimatesResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (normalized === "software-company") {
    return <Navigate to={`/software-company/software-estimates`} replace />;
  }
  return (
    <DashboardLayout>
      <SoftwareEstimates />
    </DashboardLayout>
  );
}

function ContractsResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (normalized === "software-company") {
    return <Navigate to={`/software-company/software-contracts`} replace />;
  }
  return (
    <DashboardLayout>
      <SoftwareContracts />
    </DashboardLayout>
  );
}

function SprintsResolver() {
  const { industry } = useParams();
  const normalized = tryNormalizeIndustry(industry);
  if (normalized === "software-company") {
    return <Navigate to={`/software-company/software-sprints`} replace />;
  }
  return (
    <DashboardLayout>
      <SoftwareSprints />
    </DashboardLayout>
  );
}

function RootRedirect() {
  const hasToken = Boolean(
    sessionStorage.getItem("access_token") ||
      localStorage.getItem("access_token") ||
      getPlatformAccessToken()
  );
  const hasAgencyToken = !hasToken && hasDedicatedAgencyToken();

  const initialCached = hasToken ? getSynchronouslyValidCachedSession() : null;
  const [status, setStatus] = useState<
    "loading" | "redirect" | "unauthenticated" | "error"
  >(() => {
    if (hasAgencyToken) return "redirect";
    if (!hasToken) return "unauthenticated";
    if (initialCached) return "redirect";
    return "loading";
  });
  const [destination, setDestination] = useState<string>(
    hasAgencyToken ? "/agency/dashboard" : initialCached?.destination ?? "/login"
  );
  const [errorMessage, setErrorMessage] = useState<string>("");

  useEffect(() => {
    if (!hasToken) {
      setStatus("unauthenticated");
      return;
    }

    let active = true;
    const resolve = async () => {
      const result = await verifyExistingSession();
      if (!active) return;

      if (result.status === "authenticated") {
        setDestination(result.session.destination);
        setStatus("redirect");
      } else if (result.status === "unauthenticated") {
        setStatus("unauthenticated");
      } else {
        setErrorMessage(result.message);
        setStatus("error");
      }
    };

    void resolve();
    return () => {
      active = false;
    };
  }, [hasToken]);

  if (status === "loading") {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: "#0b1120",
          color: "#f8fafc",
          fontSize: "14px",
        }}
      >
        Redirecting to your workspace...
      </div>
    );
  }

  if (status === "error") {
    return (
      <AuthErrorState
        title="Access Denied"
        message={errorMessage}
        loginPath="/login"
      />
    );
  }

  if (status === "redirect") {
    return <Navigate to={destination} replace />;
  }

  return <Navigate to="/login" replace />;
}

export default function AppRoutes() {
  return (
    <BrowserRouter>
      <Suspense fallback={<RouteLoader />}>
      <Routes>
        {/* Authentication Routes */}
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route
          path="/agency/register"
          element={
            <Register
              defaultIndustry="Real Estate"
              defaultBusinessType="real_estate_agency"
              mode="agency"
            />
          }
        />
        <Route path="/mfa" element={<MFA />} />
        <Route path="/mfa-setup" element={<MFASetup />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/verify-reset-otp" element={<VerifyResetOTP />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/accept-invitation" element={<AcceptInvitation />} />
        <Route path="/set-password" element={<AcceptInvitation />} />
        <Route path="/complete-profile" element={<CompleteProfile />} />
        <Route path="/change-password" element={<ChangeTemporaryPassword />} />
        <Route path="/unsubscribe" element={<UnsubscribeReminder />} />

        {/* Public lead capture: anonymous, no CRM / portal / agency / owner session. */}
        <Route path="/public/leads/:tenantSlug" element={<PublicLeadCapture />} />
        <Route path="/public-url" element={<PublicLeadCapture />} />
        <Route path="/public-url/:tenantSlug" element={<PublicLeadCapture />} />

        {/* Customer Portal Public Auth Routes */}
        <Route path="/portal/login" element={<CustomerPortalLogin />} />
        <Route path="/customer_portal/login" element={<CustomerPortalLogin />} />
        <Route path="/customer-portal/login" element={<CustomerPortalLogin />} />

        <Route path="/portal/forgot-password" element={<CustomerPortalForgotPassword />} />
        <Route path="/customer_portal/forgot-password" element={<CustomerPortalForgotPassword />} />
        <Route path="/customer-portal/forgot-password" element={<CustomerPortalForgotPassword />} />

        <Route path="/portal/reset-password" element={<CustomerPortalResetPassword />} />
        <Route path="/customer_portal/reset-password" element={<CustomerPortalResetPassword />} />
        <Route path="/customer-portal/reset-password" element={<CustomerPortalResetPassword />} />

        <Route path="/portal/activate" element={<CustomerPortalActivate />} />
        <Route path="/customer_portal/activate" element={<CustomerPortalActivate />} />
        <Route path="/customer-portal/activate" element={<CustomerPortalActivate />} />

        {/* Customer Portal Authenticated Routes (Isolated from internal CRM) */}
        <Route path="/portal" element={<CustomerPortalProtectedRoute />}>
          <Route element={<CustomerPortalLayout />}>
            <Route index element={<Navigate to="/portal/dashboard" replace />} />
            <Route path="dashboard" element={<CustomerPortalDashboard />} />
            <Route path="estimates" element={<CustomerPortalEstimates />} />
            <Route path="contracts" element={<CustomerPortalContracts />} />
            <Route path="projects" element={<CustomerPortalProjects />} />
            <Route path="invoices" element={<CustomerPortalInvoices />} />
            <Route path="documents" element={<CustomerPortalDocuments />} />
            <Route path="tickets" element={<CustomerPortalTickets />} />
            <Route path="tickets/:ticketId" element={<CustomerPortalTicketDetails />} />
            <Route path="properties" element={<CustomerPortalRealEstate initialTab="properties" />} />
            <Route path="bookings" element={<CustomerPortalRealEstate initialTab="bookings" />} />
            <Route path="site-visits" element={<CustomerPortalRealEstate initialTab="visits" />} />
            <Route path="real-estate" element={<CustomerPortalRealEstate />} />
            <Route path="rentals" element={<CustomerPortalRentals />} />
            <Route path="rentals/:agreementId" element={<CustomerPortalRentalDetail />} />
            <Route path="profile" element={<CustomerPortalProfile />} />
            <Route path="notifications" element={<CustomerPortalNotificationsPage />} />
            <Route path="buyer-requirements" element={<CustomerPortalBuyerRequirements />} />
            <Route path="buyer-requirements/:requirementId" element={<CustomerPortalBuyerRequirementDetail />} />
            <Route path="shortlist" element={<CustomerPortalShortlist />} />
            <Route path="booking-journey" element={<CustomerPortalBookingJourney />} />
            <Route path="booking-requests" element={<CustomerPortalBookingRequests />} />
            <Route path="booking-requests/:requestId" element={<CustomerPortalBookingRequestDetail />} />
            <Route path="chat" element={<CustomerPortalChat />} />
            <Route path="software-requirements" element={<CustomerPortalSoftwareRequirements />} />
            <Route path="warranties" element={<CustomerPortalWarranties />} />
            <Route path="change-requests" element={<CustomerPortalChangeRequests />} />
            <Route path="ai-assistant" element={<CustomerPortalAiAssistant />} />
          </Route>
        </Route>

        {/* Customer Portal Route Aliases */}
        <Route path="/customer-portal" element={<CustomerPortalProtectedRoute />}>
          <Route element={<CustomerPortalLayout />}>
            <Route index element={<Navigate to="/portal/dashboard" replace />} />
            <Route path="dashboard" element={<CustomerPortalDashboard />} />
            <Route path="estimates" element={<CustomerPortalEstimates />} />
            <Route path="contracts" element={<CustomerPortalContracts />} />
            <Route path="projects" element={<CustomerPortalProjects />} />
            <Route path="invoices" element={<CustomerPortalInvoices />} />
            <Route path="documents" element={<CustomerPortalDocuments />} />
            <Route path="tickets" element={<CustomerPortalTickets />} />
            <Route path="tickets/:ticketId" element={<CustomerPortalTicketDetails />} />
            <Route path="properties" element={<CustomerPortalRealEstate initialTab="properties" />} />
            <Route path="bookings" element={<CustomerPortalRealEstate initialTab="bookings" />} />
            <Route path="site-visits" element={<CustomerPortalRealEstate initialTab="visits" />} />
            <Route path="real-estate" element={<CustomerPortalRealEstate />} />
            <Route path="rentals" element={<CustomerPortalRentals />} />
            <Route path="rentals/:agreementId" element={<CustomerPortalRentalDetail />} />
            <Route path="profile" element={<CustomerPortalProfile />} />
            <Route path="notifications" element={<CustomerPortalNotificationsPage />} />
            <Route path="buyer-requirements" element={<CustomerPortalBuyerRequirements />} />
            <Route path="buyer-requirements/:requirementId" element={<CustomerPortalBuyerRequirementDetail />} />
            <Route path="shortlist" element={<CustomerPortalShortlist />} />
            <Route path="booking-journey" element={<CustomerPortalBookingJourney />} />
            <Route path="booking-requests" element={<CustomerPortalBookingRequests />} />
            <Route path="booking-requests/:requestId" element={<CustomerPortalBookingRequestDetail />} />
            <Route path="chat" element={<CustomerPortalChat />} />
            <Route path="software-requirements" element={<CustomerPortalSoftwareRequirements />} />
            <Route path="warranties" element={<CustomerPortalWarranties />} />
            <Route path="change-requests" element={<CustomerPortalChangeRequests />} />
            <Route path="ai-assistant" element={<CustomerPortalAiAssistant />} />
          </Route>
        </Route>
        <Route path="/customer_portal" element={<CustomerPortalProtectedRoute />}>
          <Route element={<CustomerPortalLayout />}>
            <Route index element={<Navigate to="/portal/dashboard" replace />} />
            <Route path="dashboard" element={<CustomerPortalDashboard />} />
            <Route path="estimates" element={<CustomerPortalEstimates />} />
            <Route path="contracts" element={<CustomerPortalContracts />} />
            <Route path="projects" element={<CustomerPortalProjects />} />
            <Route path="invoices" element={<CustomerPortalInvoices />} />
            <Route path="documents" element={<CustomerPortalDocuments />} />
            <Route path="tickets" element={<CustomerPortalTickets />} />
            <Route path="tickets/:ticketId" element={<CustomerPortalTicketDetails />} />
            <Route path="properties" element={<CustomerPortalRealEstate initialTab="properties" />} />
            <Route path="bookings" element={<CustomerPortalRealEstate initialTab="bookings" />} />
            <Route path="site-visits" element={<CustomerPortalRealEstate initialTab="visits" />} />
            <Route path="real-estate" element={<CustomerPortalRealEstate />} />
            <Route path="rentals" element={<CustomerPortalRentals />} />
            <Route path="rentals/:agreementId" element={<CustomerPortalRentalDetail />} />
            <Route path="profile" element={<CustomerPortalProfile />} />
            <Route path="notifications" element={<CustomerPortalNotificationsPage />} />
            <Route path="buyer-requirements" element={<CustomerPortalBuyerRequirements />} />
            <Route path="buyer-requirements/:requirementId" element={<CustomerPortalBuyerRequirementDetail />} />
            <Route path="shortlist" element={<CustomerPortalShortlist />} />
            <Route path="booking-journey" element={<CustomerPortalBookingJourney />} />
            <Route path="booking-requests" element={<CustomerPortalBookingRequests />} />
            <Route path="booking-requests/:requestId" element={<CustomerPortalBookingRequestDetail />} />
            <Route path="chat" element={<CustomerPortalChat />} />
            <Route path="software-requirements" element={<CustomerPortalSoftwareRequirements />} />
            <Route path="warranties" element={<CustomerPortalWarranties />} />
            <Route path="change-requests" element={<CustomerPortalChangeRequests />} />
            <Route path="ai-assistant" element={<CustomerPortalAiAssistant />} />
          </Route>
        </Route>

        {/* Property Owner Portal (Public Login + Protected Owner Dashboard) */}
        <Route path="/owner-portal/login" element={<OwnerPortalLogin />} />
        <Route path="/owner-portal" element={<OwnerPortalProtectedRoute />}>
          <Route element={<OwnerPortalLayout />}>
            <Route index element={<Navigate to="/owner-portal/dashboard" replace />} />
            <Route path="dashboard" element={<OwnerDashboard />} />
          </Route>
        </Route>

        {/* Real Estate Agency Portal Routes (Free External & Paid Agency Workspaces) */}
        <Route path="/agency/login" element={<AgencyLogin />} />
        <Route path="/agency/onboard" element={<AgencyOnboarding />} />
        <Route path="/agency" element={<AgencyLayout />}>
          <Route index element={<Navigate to="/agency/dashboard" replace />} />
          <Route path="dashboard" element={<AgencyDashboard />} />
          <Route path="properties" element={<AgencySharedProperties />} />
          <Route path="leads" element={<AgencyLeads />} />
          <Route path="requirements" element={<AgencyRequirementsMatches />} />
          <Route path="site-visits" element={<AgencySiteVisitsOffers initialTab="visits" />} />
          <Route path="offers" element={<AgencySiteVisitsOffers initialTab="offers" />} />
          <Route path="bookings" element={<AgencyBookings />} />
          <Route path="connections" element={<AgencyConnections />} />
          <Route path="commissions" element={<AgencyCommissions />} />
          <Route path="team" element={<AgencyTeam />} />
          <Route path="notifications" element={<AgencyNotifications />} />
          <Route path="upgrade" element={<AgencyUpgrade />} />
        </Route>

        {/* Platform Staff Public & Protected Portal (Isolated from Tenant CRM) */}
        <Route path="/platform/login" element={<PlatformLogin />} />
        <Route element={<PlatformProtectedRoute />}>
          <Route
            path="/platform/change-password"
            element={<PlatformLogin initialStep="change_password" />}
          />
        </Route>
        <Route path="/platform" element={<PlatformProtectedRoute />}>
          <Route element={<PlatformLayout />}>
            <Route index element={<Navigate to="/platform/dashboard" replace />} />
            <Route path="dashboard" element={<PlatformDashboardRoute />} />
            <Route
              path="dashboards/:scope/:roleKey/:industryKey?"
              element={<PlatformDashboardPage />}
            />
            <Route path="tenants" element={<PlatformTenantsPage />} />
            <Route path="employees" element={<PlatformEmployeesTeamsPage />} />
            <Route path="roles" element={<PlatformRolesPermissionsPage />} />
            <Route path="support" element={<PlatformSupportKbPage />} />
            <Route path="billing" element={<PlatformBillingSubsPage />} />
            <Route path="finance" element={<PlatformSalesFinancePage />} />
            <Route path="operations" element={<PlatformTechSecurityAuditPage />} />
            <Route path="audit" element={<Navigate to="/platform/operations?tab=audit" replace />} />
            <Route path="audit-trail" element={<Navigate to="/platform/operations?tab=audit" replace />} />
            <Route path="audit-logs" element={<Navigate to="/platform/operations?tab=audit" replace />} />
            <Route path="analytics" element={<PlatformAnalyticsSettingsPage />} />
            <Route path="profile" element={<PlatformProfilePage />} />
          </Route>
        </Route>

        {/* Protected Routes */}
        <Route element={<ProtectedRoute />}>
          <Route
            path="/manager/dashboard"
            element={
              <DashboardLayout>
                <ManagerDashboard />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />
          <Route
            path="/sales/dashboard"
            element={
              <DashboardLayout>
                <SalesDashboard />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />
          <Route
            path="/operations/dashboard"
            element={
              <DashboardLayout>
                <OperationsDashboard />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />
          <Route
            path="/support/dashboard"
            element={
              <DashboardLayout>
                <SupportDashboard />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />
          <Route
            path="/auditor/dashboard"
            element={
              <DashboardLayout>
                <AuditorDashboard />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/dashboard"
            element={
              <DashboardLayout>
                <DashboardResolver />
                <InsightShortcuts />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/users"
            element={
              <DashboardLayout>
                <Users />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/leads"
            element={
              <DashboardLayout>
                <Leads />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/leads/:leadId"
            element={
              <DashboardLayout>
                <LeadWorkspace />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/contacts"
            element={
              <DashboardLayout>
                <Contacts />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/accounts"
            element={
              <DashboardLayout>
                <Accounts />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/deals"
            element={
              <DashboardLayout>
                <Deals />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/tasks"
            element={
              <DashboardLayout>
                <Tasks />
              </DashboardLayout>
            }
          />

          {/* Dedicated Activities Page */}
          <Route
            path="/:industry/activities"
            element={
              <DashboardLayout>
                <Activities />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/reports"
            element={
              <DashboardLayout>
                <Reports />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/forecast"
            element={
              <IndustryModuleGate module="forecast">
                <DashboardLayout>
                  <SalesForecast />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/lead-scoring"
            element={
              <IndustryModuleGate module="lead-scoring">
                <DashboardLayout>
                  <LeadScoring />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/rentals"
            element={
              <IndustryModuleGate module="rentals">
                <DashboardLayout>
                  <Rentals />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/rentals/:agreementId"
            element={
              <IndustryModuleGate module="rentals">
                <DashboardLayout>
                  <RentalAgreementDetail />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/owner-dashboard"
            element={
              <IndustryModuleGate module="owner-dashboard">
                <DashboardLayout>
                  <CrmOwnersConsole />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/customer-booking-requests"
            element={
              <IndustryModuleGate module="customer-booking-requests">
                <DashboardLayout>
                  <CustomerBookingRequests />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/customer-booking-requests/:requestId"
            element={
              <IndustryModuleGate module="customer-booking-requests">
                <DashboardLayout>
                  <CustomerBookingRequestDetail />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/trash"
            element={
              <IndustryModuleGate module="trash">
                <DashboardLayout>
                  <Trash />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/customer-chat"
            element={
              <IndustryModuleGate module="customer-chat">
                <DashboardLayout>
                  <CustomerChat />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/emails"
            element={
              <IndustryModuleGate module="emails">
                <DashboardLayout>
                  <EmailLogs />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/custom-fields"
            element={
              <IndustryModuleGate module="custom-fields">
                <DashboardLayout>
                  <CustomFields />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/roles"
            element={
              <DashboardLayout>
                <Roles />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/permissions"
            element={
              // "permissions" is no longer in any industry's module list, so this redirects to the dashboard.
              // Backend permission APIs and RBAC enforcement are unaffected.
              <IndustryModuleGate module="permissions">
                <DashboardLayout>
                  <Permissions />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/settings"
            element={
              <DashboardLayout>
                <IndustrySettings />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/profile"
            element={
              <DashboardLayout>
                <MyProfile />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/pipelines"
            element={
              <DashboardLayout>
                <Pipelines />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/workflows"
            element={
              <DashboardLayout>
                <Workflows />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/form-builder"
            element={
              <DashboardLayout>
                <FormBuilder />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/projects"
            element={<ProjectsResolver />}
          />

          <Route
            path="/:industry/buildings"
            element={
              <DashboardLayout>
                <Buildings />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/properties"
            element={
              <DashboardLayout>
                <Properties />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/buyer-requirements"
            element={<RequirementsResolver />}
          />

          <Route
            path="/:industry/requirements"
            element={<RequirementsResolver />}
          />

          <Route
            path="/:industry/estimates"
            element={<EstimatesResolver />}
          />

          <Route
            path="/:industry/contracts"
            element={<ContractsResolver />}
          />

          <Route
            path="/:industry/sprints"
            element={<SprintsResolver />}
          />

          <Route
            path="/:industry/site-visits"
            element={
              <DashboardLayout>
                <SiteVisits />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/bookings"
            element={
              <DashboardLayout>
                <Bookings />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/payments"
            element={
              <DashboardLayout>
                <Payments />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/audit-logs"
            element={
              <DashboardLayout>
                <AuditLogs />
              </DashboardLayout>
            }
          />

          <Route
            path="/documents"
            element={
              <DashboardLayout>
                <Documents />
              </DashboardLayout>
            }
          />

          {/* Software Company Industry Routes */}
          <Route
            path="/:industry/software-requirements"
            element={
              <DashboardLayout>
                <SoftwareRequirements />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-estimates"
            element={
              <DashboardLayout>
                <SoftwareEstimates />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-contracts"
            element={
              <DashboardLayout>
                <SoftwareContracts />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-projects"
            element={
              <DashboardLayout>
                <SoftwareProjects />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-sprints"
            element={
              <DashboardLayout>
                <SoftwareSprints />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-time-tracking"
            element={
              <DashboardLayout>
                <SoftwareTimeTracking />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-delivery-reports"
            element={
              <DashboardLayout>
                <SoftwareDeliveryReports />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/software-project-delivery"
            element={
              <IndustryModuleGate module="software-project-delivery">
                <DashboardLayout>
                  <SoftwareProjectDelivery />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/software-support-sla"
            element={
              <IndustryModuleGate module="software-support-sla">
                <DashboardLayout>
                  <SoftwareSupportSla />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/software-invoices"
            element={
              <DashboardLayout>
                <SoftwareInvoices />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/sales-targets"
            element={
              <IndustryModuleGate module="sales-targets">
                <DashboardLayout>
                  <SalesTargetsPage />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/sales-targets/team"
            element={
              <IndustryModuleGate module="sales-targets">
                <DashboardLayout>
                  <TeamSalesTargetsPage />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/software-meetings"
            element={
              <IndustryModuleGate module="software-meetings">
                <DashboardLayout>
                  <SoftwareMeetings />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/software-tax"
            element={
              <IndustryModuleGate module="software-tax">
                <DashboardLayout>
                  <SoftwareTaxSettings />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />
          <Route
            path="/:industry/webhooks"
            element={
              <IndustryModuleGate module="webhooks">
                <DashboardLayout>
                  <WebhooksPage />
                </DashboardLayout>
              </IndustryModuleGate>
            }
          />

          <Route
            path="/:industry/documents"
            element={
              <DashboardLayout>
                <Documents />
              </DashboardLayout>
            }
          />

          {/* Customer Support & Customer Portal CRM Admin Routes */}
          <Route
            path="/:industry/support-tickets"
            element={
              <DashboardLayout>
                <SupportTickets />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/customer-portal/users"
            element={
              <DashboardLayout>
                <CustomerPortalUsers />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/customer-portal-users"
            element={
              <DashboardLayout>
                <CustomerPortalUsers />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/company"
            element={
              <DashboardLayout>
                <CompanyProfile />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/mystore"
            element={
              <DashboardLayout>
                <CompanyProfile />
              </DashboardLayout>
            }
          />

          <Route
            path="/help"
            element={
              <DashboardLayout>
                <Help />
              </DashboardLayout>
            }
          />

          <Route
            path="/:industry/help"
            element={
              <DashboardLayout>
                <Help />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/subscription"
            element={
              <DashboardLayout>
                <SubscriptionBilling />
              </DashboardLayout>
            }
          />
          <Route
            path="/:industry/billing"
            element={
              <DashboardLayout>
                <SubscriptionBilling />
              </DashboardLayout>
            }
          />

          {/* Naked Module Routes (auto-redirect to active industry slug) */}
          <Route path="/leads" element={<ModuleRedirect target="leads" />} />
          <Route path="/contacts" element={<ModuleRedirect target="contacts" />} />
          <Route path="/accounts" element={<ModuleRedirect target="accounts" />} />
          <Route path="/deals" element={<ModuleRedirect target="deals" />} />
          <Route path="/projects" element={<ModuleRedirect target="projects" />} />
          <Route path="/buildings" element={<ModuleRedirect target="buildings" />} />
          <Route path="/properties" element={<ModuleRedirect target="properties" />} />
          <Route path="/buyer-requirements" element={<ModuleRedirect target="buyer-requirements" />} />
          <Route path="/requirements" element={<ModuleRedirect target="requirements" />} />
          <Route path="/estimates" element={<ModuleRedirect target="estimates" />} />
          <Route path="/contracts" element={<ModuleRedirect target="contracts" />} />
          <Route path="/sprints" element={<ModuleRedirect target="sprints" />} />
          <Route path="/software-requirements" element={<ModuleRedirect target="software-requirements" />} />
          <Route path="/software-estimates" element={<ModuleRedirect target="software-estimates" />} />
          <Route path="/software-contracts" element={<ModuleRedirect target="software-contracts" />} />
          <Route path="/software-projects" element={<ModuleRedirect target="software-projects" />} />
          <Route path="/software-sprints" element={<ModuleRedirect target="software-sprints" />} />
          <Route path="/software-time-tracking" element={<ModuleRedirect target="software-time-tracking" />} />
          <Route path="/software-delivery-reports" element={<ModuleRedirect target="software-delivery-reports" />} />
          <Route path="/software-project-delivery" element={<ModuleRedirect target="software-project-delivery" />} />
          <Route path="/software-support-sla" element={<ModuleRedirect target="software-support-sla" />} />
          <Route path="/software-invoices" element={<ModuleRedirect target="software-invoices" />} />
          <Route path="/sales-targets" element={<ModuleRedirect target="sales-targets" />} />
          <Route path="/webhooks" element={<ModuleRedirect target="webhooks" />} />
          <Route path="/software-meetings" element={<ModuleRedirect target="software-meetings" />} />
          <Route path="/software-tax" element={<ModuleRedirect target="software-tax" />} />
          <Route path="/support-tickets" element={<ModuleRedirect target="support-tickets" />} />
          <Route path="/customer-portal/users" element={<ModuleRedirect target="customer-portal/users" />} />
          <Route path="/customer-portal-users" element={<ModuleRedirect target="customer-portal-users" />} />
          <Route path="/time-tracking" element={<ModuleRedirect target="time-tracking" />} />
          <Route path="/delivery-reports" element={<ModuleRedirect target="delivery-reports" />} />
          <Route path="/invoices" element={<ModuleRedirect target="invoices" />} />
          <Route path="/site-visits" element={<ModuleRedirect target="site-visits" />} />
          <Route path="/bookings" element={<ModuleRedirect target="bookings" />} />
          <Route path="/payments" element={<ModuleRedirect target="payments" />} />
          <Route path="/activities" element={<ModuleRedirect target="activities" />} />
          <Route path="/tasks" element={<ModuleRedirect target="tasks" />} />
          <Route path="/reports" element={<ModuleRedirect target="reports" />} />
          <Route path="/forecast" element={<ModuleRedirect target="forecast" />} />
          <Route path="/lead-scoring" element={<ModuleRedirect target="lead-scoring" />} />
          <Route path="/trash" element={<ModuleRedirect target="trash" />} />
          <Route path="/customer-chat" element={<ModuleRedirect target="customer-chat" />} />
          <Route path="/emails" element={<ModuleRedirect target="emails" />} />
          <Route path="/custom-fields" element={<ModuleRedirect target="custom-fields" />} />
          <Route path="/customer-booking-requests" element={<ModuleRedirect target="customer-booking-requests" />} />
          <Route path="/rentals" element={<ModuleRedirect target="rentals" />} />
          <Route
            path="/:industry/agencies"
            element={
              <DashboardLayout>
                <CompanyAgencyCollaboration />
              </DashboardLayout>
            }
          />
          <Route path="/agencies" element={<ModuleRedirect target="agencies" />} />
          <Route path="/pipelines" element={<ModuleRedirect target="pipelines" />} />
          <Route path="/workflows" element={<ModuleRedirect target="workflows" />} />
          <Route path="/form-builder" element={<ModuleRedirect target="form-builder" />} />
          <Route path="/users" element={<ModuleRedirect target="users" />} />
          <Route path="/roles" element={<ModuleRedirect target="roles" />} />
          <Route path="/permissions" element={<ModuleRedirect target="permissions" />} />
          <Route path="/settings" element={<ModuleRedirect target="settings" />} />
          <Route path="/audit-logs" element={<ModuleRedirect target="audit-logs" />} />
          <Route path="/profile" element={<ModuleRedirect target="profile" />} />
          <Route path="/company" element={<ModuleRedirect target="company" />} />
          <Route path="/mystore" element={<ModuleRedirect target="mystore" />} />
          <Route path="/subscription" element={<ModuleRedirect target="subscription" />} />
          <Route path="/billing" element={<ModuleRedirect target="subscription" />} />
        </Route>

        {/* Empty Route */}
        <Route path="/empty" element={<div />} />

        {/* Default Route */}
        <Route path="/" element={<RootRedirect />} />

        {/* Unknown Routes */}
        <Route path="*" element={<RootRedirect />} />
      </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
