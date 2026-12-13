import { useState, useEffect, useMemo, useCallback } from "react";
import { NEW_NOTIFICATIONS_EVENT, compareNewestFirst } from "../../utils/requestOrdering";
import NewRequestTag from "../../components/common/NewRequestTag";
import { useSearchParams } from "react-router-dom";
import {
  getSiteVisits,
  createSiteVisit,
} from "../../services/siteVisitService";
import {
  companySiteVisitDecision,
  companySiteVisitFeedback,
} from "../../services/agencyWorkflowService";
import { getNotifications, type NotificationItem } from "../../services/notificationService";
import {
  assessSiteVisitConflict,
} from "../../utils/agencyCollaborationView";
import { getBuyerRequirements } from "../../services/buyerRequirementService";
import { fetchApiMatchesForRequirement } from "../../services/propertyMatchService";
import { getProperties } from "../../services/propertyService";
import { getUsers } from "../../services/userService";
import { getLeads } from "../../services/leadService";
import { getContacts } from "../../services/contactService";
import { getDeals } from "../../services/dealService";
import { resolveModulePermissions } from "../../utils/modulePermissions";
import { parseBackendDate } from "../../utils/bookingJourney";
import { classifyCrmRole } from "../../utils/authRouting";
import type {
  SiteVisit,
  SiteVisitCreate,
} from "../../types/siteVisit";
import { SITE_VISIT_STATUSES } from "../../types/siteVisit";
import type { PropertyMatch } from "../../types/propertyMatch";
import type { Property } from "../../types/property";
import type { User } from "../../types/user";
import type { BuyerRequirement } from "../../types/buyerRequirement";
import type { Lead } from "../../types/lead";
import type { Contact } from "../../types/contact";
import type { Deal } from "../../types/deal";
import UpdateSiteVisitModal from "../../components/site-visits/UpdateSiteVisitModal";
import {
  SiteVisitCalendarCard,
  SiteVisitInsightsStack,
} from "../../components/site-visits/SiteVisitCalendarAndInsights";
import { SiteVisitDetailScreen } from "../../components/site-visits/SiteVisitDetailScreen";
import {
  SiteVisitScheduleScreen,
  type ScheduleFormState,
} from "../../components/site-visits/SiteVisitScheduleScreen";
import { Pagination } from "../../components/common/Pagination";
import { FollowUpBadge } from "../../components/site-visits/SiteVisitWidgets";
import "./SiteVisits.css";

type ScheduleFieldErrors = Partial<
  Record<"requirementId" | "matchId" | "visitDate" | "startTime" | "endTime", string>
>;

const EMPTY_SCHEDULE_FORM: ScheduleFormState = {
  requirementId: "",
  matchId: "",
  assignedTo: "",
  visitDate: "",
  startTime: "",
  endTime: "",
  visitInstructions: "",
  notifyCustomer: true,
  downloadCalendar: false,
};

const isPartnerAgencyVisit = (visit: SiteVisit): boolean =>
  !visit.property_match_id && !visit.is_own_listing_visit;

const ownListingVisitLabel = (visit: SiteVisit): string =>
  `${visit.status === "Requested" ? "Awaiting confirmation" : "From agency portal"}${
    visit.customer_name ? ` · ${visit.customer_name}` : ""
  }`;

const toLocalDate = (date: string, time: string): Date => new Date(`${date}T${time}`);

const todayInputValue = (): string => {
  const now = new Date();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${mm}-${dd}`;
};

const toDayKey = (d: Date): string => {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
};

const getInitials = (name: string): string => {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "CU";
  if (parts.length === 1) return parts[0]!.slice(0, 2).toUpperCase();
  return `${parts[0]![0]}${parts[parts.length - 1]![0]}`.toUpperCase();
};

const downloadVisitIcs = (title: string, location: string, start: Date, end: Date, notes?: string) => {
  const toIcsUtc = (d: Date) =>
    d.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  const ics = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//SCuilONE//SiteVisits//EN",
    "BEGIN:VEVENT",
    `DTSTART:${toIcsUtc(start)}`,
    `DTEND:${toIcsUtc(end)}`,
    `SUMMARY:${title.replace(/[\r\n]/g, " ")}`,
    `LOCATION:${location.replace(/[\r\n]/g, " ")}`,
    `DESCRIPTION:${(notes || "Property Site Visit").replace(/[\r\n]/g, "\\n")}`,
    "END:VEVENT",
    "END:VCALENDAR",
  ].join("\r\n");

  const blob = new Blob([ics], { type: "text/calendar;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "site-visit.ics";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
};

export default function SiteVisits() {
  const [siteVisits, setSiteVisits] = useState<SiteVisit[]>([]);
  const [properties, setProperties] = useState<Property[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [requirements, setRequirements] = useState<BuyerRequirement[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [allMatches, setAllMatches] = useState<PropertyMatch[]>([]);
  const [refsLoading, setRefsLoading] = useState(true);
  const [matchesLoadFailed, setMatchesLoadFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // View mode & Pagination
  const ITEMS_PER_PAGE = 8;
  const [viewMode, setViewMode] = useState<"table" | "grid">("table");
  const [currentPage, setCurrentPage] = useState(1);

  // Filters
  const [searchParams] = useSearchParams();
  const focusVisitId = searchParams.get("visitId") || "";
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [assignedFilter, setAssignedFilter] = useState("");
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [queueFilter, setQueueFilter] = useState<
    "all" | "requested" | "partner" | "completed"
  >("all");
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  // 3-screen orchestration: List Dashboard | Detail Screen | Schedule Screen
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [viewingVisit, setViewingVisit] = useState<SiteVisit | null>(null);
  const [editingVisit, setEditingVisit] = useState<SiteVisit | null>(null);
  const [editInitialStatus, setEditInitialStatus] = useState<string | undefined>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Schedule Site Visit form
  const [scheduleForm, setScheduleForm] = useState<ScheduleFormState>(EMPTY_SCHEDULE_FORM);
  const [fieldErrors, setFieldErrors] = useState<ScheduleFieldErrors>({});

  // Partner / Agency Visit Decision & Company Feedback modal
  const [partnerDecisionVisit, setPartnerDecisionVisit] = useState<SiteVisit | null>(null);
  const [partnerDecision, setPartnerDecision] = useState<"Approve" | "Reschedule" | "Reject">("Approve");
  const [partnerAssignedTo, setPartnerAssignedTo] = useState("");
  const [partnerInstructions, setPartnerInstructions] = useState("");
  const [partnerReason, setPartnerReason] = useState("");
  const [partnerStart, setPartnerStart] = useState("");
  const [partnerEnd, setPartnerEnd] = useState("");
  const [partnerFeedbackMode, setPartnerFeedbackMode] = useState(false);
  const [companyFeedbackText, setCompanyFeedbackText] = useState("");
  const [companyInterestLevel, setCompanyInterestLevel] = useState<
    "High" | "Medium" | "Low" | "Not Interested"
  >("High");
  const [companyMarkCompleted, setCompanyMarkCompleted] = useState(true);
  const [partnerConfirmed, setPartnerConfirmed] = useState(false);
  const [partnerBusy, setPartnerBusy] = useState(false);
  const [partnerError, setPartnerError] = useState<string | null>(null);

  // Toast
  const [toastMessage, setToastMessage] = useState<{
    text: string;
    type: "success" | "error";
  } | null>(null);

  const showToast = (text: string, type: "success" | "error" = "success") => {
    setToastMessage({ text, type });
    setTimeout(() => setToastMessage(null), 3500);
  };

  const formatApiError = (err: any, fallback: string): string => {
    const detail = err?.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (typeof first === "string") return first;
      if (first && typeof first.msg === "string") {
        const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : "";
        return field && field !== "body" && field !== "query" ? `${field}: ${first.msg}` : first.msg;
      }
    }
    if (detail && typeof detail === "object" && typeof detail.message === "string") {
      return detail.message;
    }
    return err?.message || fallback;
  };

  const userPermissions = useMemo(() => {
    const perms = resolveModulePermissions("site_visit");
    return { canCreate: perms.create, canUpdate: perms.update };
  }, []);

  const fetchAllProperties = useCallback(async (): Promise<Property[]> => {
    const collected: Property[] = [];
    const seen = new Set<string>();
    const PAGE = 100;
    for (let page = 0; page < 10; page++) {
      const batch = await getProperties({ limit: PAGE, skip: page * PAGE }).catch(() => [] as Property[]);
      for (const p of batch) {
        if (!seen.has(p.id)) {
          seen.add(p.id);
          collected.push(p);
        }
      }
      if (batch.length < PAGE) break;
    }
    return collected;
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      getBuyerRequirements().catch(() => [] as BuyerRequirement[]),
      getLeads().catch(() => [] as Lead[]),
      getContacts().catch(() => [] as Contact[]),
      fetchAllProperties(),
      getUsers().catch(() => [] as User[]),
      getDeals().catch(() => [] as Deal[]),
      getNotifications(100, 0).catch(() => ({
        items: [] as NotificationItem[],
        total: 0,
        unread_count: 0,
        limit: 100,
        offset: 0,
      })),
    ])
      .then(async ([reqs, leadList, contactList, props, usrList, dealList, notifRes]) => {
        if (cancelled) return;
        setRequirements(reqs);
        setLeads(leadList);
        setContacts(contactList);
        setProperties(props);
        setUsers(usrList);
        setDeals(dealList);
        setNotifications(Array.isArray(notifRes?.items) ? notifRes.items : []);

        let failed = false;
        const matchResults = await Promise.all(
          reqs.map((r) =>
            fetchApiMatchesForRequirement(r.id).catch(() => {
              failed = true;
              return [] as PropertyMatch[];
            })
          )
        );
        if (cancelled) return;
        setAllMatches(matchResults.flat());
        setMatchesLoadFailed(failed);
      })
      .finally(() => {
        if (!cancelled) setRefsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const leadMap = useMemo(() => {
    const map = new Map<string, string>();
    leads.forEach((l) => map.set(l.id, l.full_name || l.email || "Lead"));
    return map;
  }, [leads]);

  const contactMap = useMemo(() => {
    const map = new Map<string, string>();
    contacts.forEach((c) => map.set(c.id, c.full_name || c.email || "Contact"));
    return map;
  }, [contacts]);

  const eligibleAgents = useMemo(
    () =>
      users.filter((u) => {
        const status = String(u.status || "").toLowerCase();
        if (status && status !== "active") return false;
        return classifyCrmRole(u.role) !== "AUDITOR";
      }),
    [users]
  );

  const requirementLabel = useCallback(
    (r: BuyerRequirement): string => {
      const buyer =
        (r.lead_id ? leadMap.get(r.lead_id) : undefined) ||
        (r.contact_id ? contactMap.get(r.contact_id) : undefined) ||
        r.lead_name ||
        r.contact_name ||
        "Buyer";
      const where = r.preferred_city ? ` • ${r.preferred_city}` : "";
      return `${buyer} — ${r.property_type}${where}`;
    },
    [leadMap, contactMap]
  );

  const propertyMap = useMemo(() => {
    const map = new Map<string, Property>();
    properties.forEach((p) => map.set(p.id, p));
    return map;
  }, [properties]);

  const userMap = useMemo(() => {
    const map = new Map<string, string>();
    users.forEach((u) => map.set(u.id, u.full_name || u.email));
    return map;
  }, [users]);

  const matchMap = useMemo(() => {
    const map = new Map<string, PropertyMatch>();
    allMatches.forEach((m) => map.set(m.id, m));
    return map;
  }, [allMatches]);

  const customerInfoForMatch = useCallback(
    (
      matchId: string
    ): {
      name: string;
      phone: string;
      email: string | null;
      leadStatus: string | null;
      sourceLabel: string;
      contactId: string | null;
      leadId: string | null;
      accountId: string | null;
    } => {
      const match = matchMap.get(matchId);
      const requirement = match
        ? requirements.find((r) => r.id === match.buyer_requirement_id)
        : undefined;
      const lead = requirement?.lead_id
        ? leads.find((l) => l.id === requirement.lead_id)
        : undefined;
      const contact = requirement?.contact_id
        ? contacts.find((c) => c.id === requirement.contact_id)
        : undefined;
      return {
        name:
          lead?.full_name ||
          contact?.full_name ||
          requirement?.lead_name ||
          requirement?.contact_name ||
          "",
        phone: lead?.phone || contact?.phone || "",
        email: lead?.email || contact?.email || null,
        leadStatus: lead?.status || requirement?.status || null,
        sourceLabel: contact ? "Portal / Contact" : "Lead",
        contactId: requirement?.contact_id || null,
        leadId: requirement?.lead_id || null,
        accountId: lead?.account_id || contact?.account_id || null,
      };
    },
    [matchMap, requirements, leads, contacts]
  );

  const [matchVisits, setMatchVisits] = useState<SiteVisit[] | null>(null);
  useEffect(() => {
    if (!viewingVisit || !viewingVisit.property_match_id) {
      setMatchVisits(null);
      return;
    }
    let cancelled = false;
    getSiteVisits({ property_match_id: viewingVisit.property_match_id, limit: 100 })
      .then((rows) => !cancelled && setMatchVisits(rows))
      .catch(() => !cancelled && setMatchVisits(null));
    return () => {
      cancelled = true;
    };
  }, [viewingVisit]);

  const fetchVisitsList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getSiteVisits({
        status: statusFilter || undefined,
        assigned_to: assignedFilter || undefined,
        limit: 500,
        sort: "newest",
      });
      setSiteVisits(data);
    } catch (err: any) {
      console.error("Failed to load site visits:", err);
      setError(formatApiError(err, "Failed to load site visits."));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, assignedFilter]);

  useEffect(() => {
    void fetchVisitsList();
  }, [fetchVisitsList]);

  useEffect(() => {
    const onNewNotifications = () => void fetchVisitsList();
    window.addEventListener(NEW_NOTIFICATIONS_EVENT, onNewNotifications);
    return () => window.removeEventListener(NEW_NOTIFICATIONS_EVENT, onNewNotifications);
  }, [fetchVisitsList]);

  const stats = useMemo(() => {
    const total = siteVisits.length;
    const scheduled = siteVisits.filter((v) => v.status === "Scheduled").length;
    const completed = siteVisits.filter((v) => v.status === "Completed").length;
    const cancelled = siteVisits.filter(
      (v) => v.status === "Cancelled" || v.status === "No-show"
    ).length;
    const requested = siteVisits.filter((v) => v.status === "Requested").length;
    return { total, scheduled, completed, cancelled, requested };
  }, [siteVisits]);

  const partnerNotifByVisitId = useMemo(() => {
    const map = new Map<string, NotificationItem>();
    for (const n of notifications) {
      const mod = String(n.related_module || "").toLowerCase();
      if (n.related_record_id && (mod.includes("site_visit") || mod.includes("agency"))) {
        if (!map.has(n.related_record_id)) {
          map.set(n.related_record_id, n);
        }
      }
    }
    return map;
  }, [notifications]);

  const resolveVisitProperty = useCallback(
    (visit: SiteVisit): Property | null => {
      const directId =
        visit.property_id ||
        (visit.property_match_id ? matchMap.get(visit.property_match_id)?.property_id : undefined);
      if (directId && propertyMap.has(directId)) {
        return propertyMap.get(directId) || null;
      }
      if (visit.property_name) {
        return {
          id: directId || visit.id,
          name: visit.property_name,
          unit_number: visit.property_unit_number,
          address: visit.property_address || "",
          city: visit.property_city || "",
          state: visit.property_state || "",
          postal_code: visit.property_postal_code,
          price: visit.property_price ?? 0,
          bedrooms: visit.property_bedrooms,
          area: visit.property_area,
          area_unit: visit.property_area_unit || "sqft",
          property_type: visit.property_type || "Apartment",
          status: visit.property_status || "Available",
          primary_image_url: visit.property_primary_image_url || undefined,
        } as Partial<Property> as Property;
      }
      const notif = partnerNotifByVisitId.get(visit.id);
      if (notif) {
        const hay = `${notif.title} ${notif.message}`.toLowerCase();
        const found = properties.find((p) => p.name && hay.includes(p.name.toLowerCase()));
        if (found) return found;
      }
      return null;
    },
    [matchMap, partnerNotifByVisitId, properties, propertyMap]
  );

  const resolveVisitCustomerName = useCallback(
    (visit: SiteVisit): { name: string; phone: string } => {
      if (visit.customer_name) {
        return {
          name: visit.customer_name,
          phone: visit.customer_phone || "",
        };
      }
      if (visit.property_match_id) {
        const info = customerInfoForMatch(visit.property_match_id);
        return { name: info.name, phone: info.phone };
      }
      return {
        name: "",
        phone: visit.customer_phone || "",
      };
    },
    [customerInfoForMatch]
  );

  const filteredVisits = useMemo(() => {
    const base = siteVisits.filter((v) => {
      const isPartnerVisit = isPartnerAgencyVisit(v);
      if (queueFilter === "requested" && v.status !== "Requested") return false;
      if (queueFilter === "partner" && !isPartnerVisit) return false;
      if (queueFilter === "completed" && v.status !== "Completed") return false;

      if (selectedDate) {
        const dt = parseBackendDate(v.scheduled_start);
        if (!dt || toDayKey(dt) !== selectedDate) return false;
      }

      if (searchQuery) {
        const q = searchQuery.toLowerCase();
        const prop = resolveVisitProperty(v);
        const cust = resolveVisitCustomerName(v);
        const notif = partnerNotifByVisitId.get(v.id);
        const propName =
          prop?.name?.toLowerCase() || (isPartnerVisit ? `agency partner visit ${v.id}` : "");
        const city = prop?.city?.toLowerCase() || "";
        const agent = (v.assigned_to ? userMap.get(v.assigned_to) || "" : "").toLowerCase();
        const feedback = (v.buyer_feedback || "").toLowerCase();
        const outcome = (v.outcome || "").toLowerCase();
        const custText = `${cust.name} ${cust.phone}`.toLowerCase();
        const notifText = `${notif?.title || ""} ${notif?.message || ""}`.toLowerCase();

        if (
          !propName.includes(q) &&
          !city.includes(q) &&
          !agent.includes(q) &&
          !feedback.includes(q) &&
          !outcome.includes(q) &&
          !custText.includes(q) &&
          !notifText.includes(q) &&
          !v.id.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });

    return [...base].sort(compareNewestFirst);
  }, [
    siteVisits,
    queueFilter,
    selectedDate,
    searchQuery,
    resolveVisitProperty,
    resolveVisitCustomerName,
    partnerNotifByVisitId,
    userMap,
  ]);

  const conflictAssessmentByVisitId = useMemo(() => {
    const map = new Map<string, ReturnType<typeof assessSiteVisitConflict>>();
    const resolvePropId = (visitId: string) => {
      const v = siteVisits.find((item) => item.id === visitId);
      return v ? resolveVisitProperty(v)?.id : undefined;
    };
    for (const v of siteVisits) {
      map.set(
        v.id,
        assessSiteVisitConflict({
          allVisits: siteVisits,
          targetVisit: v,
          resolvedProperty: resolveVisitProperty(v),
          propertyIdLookup: resolvePropId,
        })
      );
    }
    return map;
  }, [siteVisits, resolveVisitProperty]);

  useEffect(() => {
    if (focusVisitId && siteVisits.length > 0) {
      const match = siteVisits.find((v) => v.id === focusVisitId);
      if (match) {
        if (isPartnerAgencyVisit(match)) setQueueFilter("partner");
        setViewingVisit(match);
      }
    }
  }, [focusVisitId, siteVisits]);

  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, statusFilter, assignedFilter, queueFilter, selectedDate]);

  const totalPages = Math.max(1, Math.ceil(filteredVisits.length / ITEMS_PER_PAGE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedVisits = useMemo(() => {
    const start = (safePage - 1) * ITEMS_PER_PAGE;
    return filteredVisits.slice(start, start + ITEMS_PER_PAGE);
  }, [filteredVisits, safePage]);

  const formatDateAndTime = (startStr: string, endStr: string) => {
    const start = parseBackendDate(startStr);
    const end = parseBackendDate(endStr);
    if (!start) return { date: startStr, time: "" };
    return {
      date: start.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      }),
      time: `${start.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}${
        end ? ` - ${end.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""
      }`,
    };
  };

  // ── Schedule Site Visit Screen ───────────────────────────────────────

  const schedulableRequirements = useMemo(() => {
    const withMatches = new Set(allMatches.map((m) => m.buyer_requirement_id));
    return requirements.filter((r) => withMatches.has(r.id));
  }, [requirements, allMatches]);

  const matchesForSelectedRequirement = useMemo(
    () => allMatches.filter((m) => m.buyer_requirement_id === scheduleForm.requirementId),
    [allMatches, scheduleForm.requirementId]
  );

  const selectedMatch = useMemo(
    () => allMatches.find((m) => m.id === scheduleForm.matchId) || null,
    [allMatches, scheduleForm.matchId]
  );

  const defaultAgentName = selectedMatch?.assigned_to
    ? userMap.get(selectedMatch.assigned_to) || "assigned salesperson"
    : null;

  const openScheduleScreen = () => {
    setScheduleForm(EMPTY_SCHEDULE_FORM);
    setFieldErrors({});
    setFormError(null);
    setViewingVisit(null);
    setIsCreateOpen(true);
  };

  const closeScheduleScreen = () => {
    if (submitting) return;
    setIsCreateOpen(false);
    setScheduleForm(EMPTY_SCHEDULE_FORM);
    setFieldErrors({});
    setFormError(null);
  };

  const updateScheduleField = <K extends keyof ScheduleFormState>(
    field: K,
    value: ScheduleFormState[K]
  ) => {
    setScheduleForm((prev) => {
      const next = { ...prev, [field]: value };
      if (field === "requirementId" && typeof value === "string") {
        const options = allMatches.filter((m) => m.buyer_requirement_id === value);
        next.matchId = options.length === 1 && options[0] ? options[0].id : "";
      }
      return next;
    });
    if (
      field === "requirementId" ||
      field === "matchId" ||
      field === "visitDate" ||
      field === "startTime" ||
      field === "endTime"
    ) {
      const errKey: keyof ScheduleFieldErrors = field;
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[errKey];
        if (errKey === "requirementId") delete next.matchId;
        if (errKey === "startTime") delete next.endTime;
        return next;
      });
    }
    setFormError(null);
  };

  const validateScheduleForm = (form: ScheduleFormState): ScheduleFieldErrors => {
    const errors: ScheduleFieldErrors = {};
    if (!form.requirementId) errors.requirementId = "Select a customer / lead.";
    if (!form.matchId) errors.matchId = "Select a property.";
    if (!form.visitDate) errors.visitDate = "Select the visit date.";
    if (!form.startTime) errors.startTime = "Select a start time.";
    if (!form.endTime) errors.endTime = "Select an end time.";

    if (form.visitDate && form.startTime && form.endTime) {
      const start = toLocalDate(form.visitDate, form.startTime);
      const end = toLocalDate(form.visitDate, form.endTime);
      if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
        errors.visitDate = "Enter a valid date and time.";
      } else if (end <= start) {
        errors.endTime = "End time must be after the start time.";
      }
    }
    return errors;
  };

  const handleCreateVisit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting) return;
    setFormError(null);

    const errors = validateScheduleForm(scheduleForm);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    const startDate = toLocalDate(scheduleForm.visitDate, scheduleForm.startTime);
    const endDate = toLocalDate(scheduleForm.visitDate, scheduleForm.endTime);

    setSubmitting(true);
    try {
      const payload: SiteVisitCreate = {
        property_match_id: scheduleForm.matchId,
        scheduled_start: startDate.toISOString(),
        scheduled_end: endDate.toISOString(),
        assigned_to: scheduleForm.assignedTo || null,
        visit_instructions: scheduleForm.visitInstructions.trim() || null,
        notify_customer: scheduleForm.notifyCustomer,
      };

      const created = await createSiteVisit(payload);

      if (scheduleForm.downloadCalendar) {
        const prop = selectedMatch ? propertyMap.get(selectedMatch.property_id) : null;
        const cust = selectedMatch ? customerInfoForMatch(selectedMatch.id) : null;
        downloadVisitIcs(
          `Site Visit: ${prop?.name || "Property"}${cust?.name ? ` (${cust.name})` : ""}`,
          [prop?.address, prop?.city, prop?.state].filter(Boolean).join(", ") || "Property Site",
          startDate,
          endDate,
          scheduleForm.visitInstructions
        );
      }

      setIsCreateOpen(false);
      setScheduleForm(EMPTY_SCHEDULE_FORM);
      setFieldErrors({});
      showToast(
        scheduleForm.notifyCustomer
          ? "Site visit scheduled and customer notified!"
          : "Site visit scheduled successfully!"
      );

      const hiddenByStatus = !!statusFilter && statusFilter !== created.status;
      const hiddenByAgent = !!assignedFilter && assignedFilter !== (created.assigned_to || "");
      if (hiddenByStatus) setStatusFilter("");
      if (hiddenByAgent) setAssignedFilter("");
      if (searchQuery) setSearchQuery("");
      if (selectedDate) setSelectedDate(null);
      if (hiddenByStatus || hiddenByAgent) return;
      await fetchVisitsList();
    } catch (err: any) {
      console.error("Create site visit error:", err);
      const status = err?.response?.status;
      const message = formatApiError(err, "Failed to schedule site visit.");
      setFormError(
        status === 409
          ? `Scheduling conflict: ${message}`
          : status === 403
          ? "You do not have permission to schedule site visits."
          : message
      );
    } finally {
      setSubmitting(false);
    }
  };

  // ── Partner Agency Decision ──────────────────────────────────────────

  const handleOpenPartnerDecision = (visit: SiteVisit, feedbackMode = false) => {
    setPartnerDecisionVisit(visit);
    setPartnerDecision("Approve");
    setPartnerAssignedTo(visit.assigned_to || "");
    setPartnerInstructions("");
    setPartnerReason("");
    setPartnerStart(visit.scheduled_start ? visit.scheduled_start.slice(0, 16) : "");
    setPartnerEnd(visit.scheduled_end ? visit.scheduled_end.slice(0, 16) : "");
    setPartnerFeedbackMode(feedbackMode);
    setCompanyFeedbackText("");
    setCompanyInterestLevel("High");
    setCompanyMarkCompleted(true);
    setPartnerConfirmed(false);
    setPartnerError(null);
  };

  const handleSubmitPartnerAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!partnerDecisionVisit) return;
    setPartnerError(null);
    if (!partnerConfirmed) {
      setPartnerError("Please confirm this action before submitting.");
      return;
    }

    if (partnerFeedbackMode) {
      if (!companyFeedbackText.trim()) {
        setPartnerError("Please enter company feedback for this visit.");
        return;
      }
      setPartnerBusy(true);
      try {
        const res = await companySiteVisitFeedback(partnerDecisionVisit.id, {
          feedback: companyFeedbackText.trim(),
          interest_level: companyInterestLevel,
          mark_completed: companyMarkCompleted,
        });
        setSiteVisits((prev) =>
          prev.map((v) => (v.id === res.id ? { ...v, status: res.status || v.status } : v))
        );
        setPartnerDecisionVisit(null);
        showToast("Company site visit feedback recorded.");
        await fetchVisitsList();
      } catch (err: any) {
        setPartnerError(formatApiError(err, "Failed to record company feedback."));
      } finally {
        setPartnerBusy(false);
      }
      return;
    }

    if (partnerDecision === "Reschedule") {
      if (!partnerStart || !partnerEnd) {
        setPartnerError("Provide both new start and end date/time to reschedule.");
        return;
      }
      if (new Date(partnerEnd) <= new Date(partnerStart)) {
        setPartnerError("Rescheduled end time must be after start time.");
        return;
      }
    }
    if (partnerDecision === "Reject" && !partnerReason.trim()) {
      setPartnerError("Please provide a brief rejection reason for the partner agency.");
      return;
    }

    setPartnerBusy(true);
    try {
      const res = await companySiteVisitDecision(partnerDecisionVisit.id, {
        decision: partnerDecision,
        assigned_to: partnerDecision !== "Reject" ? partnerAssignedTo || undefined : undefined,
        scheduled_start:
          partnerDecision === "Reschedule" ? new Date(partnerStart).toISOString() : undefined,
        scheduled_end:
          partnerDecision === "Reschedule" ? new Date(partnerEnd).toISOString() : undefined,
        visit_instructions: partnerInstructions.trim() || undefined,
        reason: partnerDecision === "Reject" ? partnerReason.trim() : undefined,
      });
      setSiteVisits((prev) =>
        prev.map((v) => (v.id === res.id ? { ...v, status: res.status || v.status } : v))
      );
      setPartnerDecisionVisit(null);
      showToast(
        `Partner visit ${partnerDecision.toLowerCase()}d (${res.company_approval_status}). Agency notified.`
      );
      await fetchVisitsList();
    } catch (err: any) {
      setPartnerError(formatApiError(err, "Failed to submit company decision."));
    } finally {
      setPartnerBusy(false);
    }
  };

  const getStatusBadgeClass = (status: string) => {
    switch (status) {
      case "Scheduled":
        return "badge-scheduled";
      case "Completed":
        return "badge-completed";
      case "Cancelled":
        return "badge-cancelled";
      case "Rescheduled":
        return "badge-rescheduled";
      case "Requested":
        return "badge-requested";
      default:
        return "badge-noshow";
    }
  };

  const renderToast = () =>
    toastMessage && (
      <div
        style={{
          position: "fixed",
          bottom: "24px",
          right: "24px",
          background: toastMessage.type === "error" ? "#e53e3e" : "#06b6d4",
          color: "#ffffff",
          padding: "12px 20px",
          borderRadius: "8px",
          boxShadow: "0 4px 12px rgba(0,0,0,0.15)",
          zIndex: 9999,
          fontWeight: 600,
        }}
      >
        {toastMessage.text}
      </div>
    );

  // ── Shared Modals (Update Visit + Partner Decision) ──────────────────
  const renderSharedModals = () => (
    <>
      {editingVisit && (
        <UpdateSiteVisitModal
          visit={editingVisit}
          initialStatusOverride={editInitialStatus}
          onClose={() => {
            setEditingVisit(null);
            setEditInitialStatus(undefined);
          }}
          onSaved={(updated) => {
            setSiteVisits((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
            if (viewingVisit && viewingVisit.id === updated.id) {
              setViewingVisit(updated);
            }
            showToast(
              updated.status === "Rescheduled"
                ? "Site visit rescheduled. The customer has been notified."
                : "Site visit updated."
            );
            setEditingVisit(null);
            setEditInitialStatus(undefined);
          }}
        />
      )}

      {partnerDecisionVisit && (
        <div
          className="modal-overlay"
          onClick={() => !partnerBusy && setPartnerDecisionVisit(null)}
        >
          <div
            className="modal-card"
            style={{ maxWidth: 620 }}
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div>
                <h2>
                  {partnerFeedbackMode
                    ? "Submit Company Inspection Feedback"
                    : "Partner Agency Site Visit Decision"}
                </h2>
                <div style={{ fontSize: "0.82rem", color: "#64748b" }}>
                  Visit #{partnerDecisionVisit.id.substring(0, 8).toUpperCase()}
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => !partnerBusy && setPartnerDecisionVisit(null)}
                aria-label="Close"
              >
                &times;
              </button>
            </div>
            <form onSubmit={handleSubmitPartnerAction}>
              <div className="modal-body">
                {partnerError && <div className="sv-form-alert">{partnerError}</div>}
                {(() => {
                  const notif = partnerNotifByVisitId.get(partnerDecisionVisit.id);
                  const prop = resolveVisitProperty(partnerDecisionVisit);
                  const assessment = conflictAssessmentByVisitId.get(partnerDecisionVisit.id);
                  const dt = formatDateAndTime(
                    partnerDecisionVisit.scheduled_start,
                    partnerDecisionVisit.scheduled_end
                  );
                  return (
                    <div
                      style={{
                        background: "rgba(15, 23, 42, 0.04)",
                        border: "1px solid rgba(148, 163, 184, 0.25)",
                        borderRadius: 10,
                        padding: "12px 14px",
                        marginBottom: 14,
                        fontSize: "0.85rem",
                      }}
                    >
                      <div style={{ fontWeight: 700, marginBottom: 4 }}>
                        {prop?.name || notif?.title || "Partner Agency Site Visit Request"}
                      </div>
                      <div>
                        <strong>Requested Window:</strong> {dt.date} {dt.time}
                      </div>
                      {(assessment?.hasEarlierRequestForSameSlot ||
                        (assessment?.conflictingVisitIds.length || 0) > 0) && (
                        <div style={{ marginTop: 6, color: "#b45309", fontWeight: 600 }}>
                          Overlap warning: {assessment?.conflictingVisitIds.length} active overlapping visit(s).
                        </div>
                      )}
                    </div>
                  );
                })()}

                <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
                  <button
                    type="button"
                    className={!partnerFeedbackMode ? "btn-primary" : "btn-secondary"}
                    onClick={() => setPartnerFeedbackMode(false)}
                    disabled={partnerBusy}
                  >
                    Approve / Reschedule / Reject
                  </button>
                  <button
                    type="button"
                    className={partnerFeedbackMode ? "btn-primary" : "btn-secondary"}
                    onClick={() => setPartnerFeedbackMode(true)}
                    disabled={partnerBusy}
                  >
                    Record Inspection Feedback
                  </button>
                </div>

                {partnerFeedbackMode ? (
                  <>
                    <div className="form-group">
                      <label htmlFor="sv-partner-interest">Buyer / Visit Interest Level</label>
                      <select
                        id="sv-partner-interest"
                        value={companyInterestLevel}
                        onChange={(e) => setCompanyInterestLevel(e.target.value as any)}
                        disabled={partnerBusy}
                      >
                        <option value="High">High</option>
                        <option value="Medium">Medium</option>
                        <option value="Low">Low</option>
                        <option value="Not Interested">Not Interested</option>
                      </select>
                    </div>
                    <div className="form-group">
                      <label htmlFor="sv-company-feedback">Company Inspection Notes *</label>
                      <textarea
                        id="sv-company-feedback"
                        rows={4}
                        value={companyFeedbackText}
                        onChange={(e) => setCompanyFeedbackText(e.target.value)}
                        placeholder="Summarize buyer reactions, property walkthrough observations, and next steps..."
                        disabled={partnerBusy}
                      />
                    </div>
                    <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.86rem" }}>
                      <input
                        type="checkbox"
                        checked={companyMarkCompleted}
                        onChange={(e) => setCompanyMarkCompleted(e.target.checked)}
                        disabled={partnerBusy}
                      />
                      Mark site visit as Completed
                    </label>
                  </>
                ) : (
                  <>
                    <div className="form-group">
                      <label htmlFor="sv-partner-decision">Decision</label>
                      <select
                        id="sv-partner-decision"
                        value={partnerDecision}
                        onChange={(e) => setPartnerDecision(e.target.value as any)}
                        disabled={partnerBusy}
                      >
                        <option value="Approve">Approve Requested Slot</option>
                        <option value="Reschedule">Reschedule to Alternate Slot</option>
                        <option value="Reject">Reject Request</option>
                      </select>
                    </div>

                    {partnerDecision !== "Reject" && (
                      <div className="form-group">
                        <label htmlFor="sv-partner-agent">Assign Company Representative</label>
                        <select
                          id="sv-partner-agent"
                          value={partnerAssignedTo}
                          onChange={(e) => setPartnerAssignedTo(e.target.value)}
                          disabled={partnerBusy}
                        >
                          <option value="">Unassigned / Default Host</option>
                          {eligibleAgents.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.full_name || u.email}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}

                    {partnerDecision === "Reschedule" && (
                      <div className="sv-schedule-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
                        <div className="form-group">
                          <label htmlFor="sv-partner-start">New Start Date & Time *</label>
                          <input
                            id="sv-partner-start"
                            type="datetime-local"
                            value={partnerStart}
                            onChange={(e) => setPartnerStart(e.target.value)}
                            disabled={partnerBusy}
                            required
                          />
                        </div>
                        <div className="form-group">
                          <label htmlFor="sv-partner-end">New End Date & Time *</label>
                          <input
                            id="sv-partner-end"
                            type="datetime-local"
                            value={partnerEnd}
                            onChange={(e) => setPartnerEnd(e.target.value)}
                            disabled={partnerBusy}
                            required
                          />
                        </div>
                      </div>
                    )}

                    {partnerDecision === "Reject" ? (
                      <div className="form-group">
                        <label htmlFor="sv-partner-reason">Rejection Reason *</label>
                        <textarea
                          id="sv-partner-reason"
                          rows={3}
                          value={partnerReason}
                          onChange={(e) => setPartnerReason(e.target.value)}
                          placeholder="Explain why this slot cannot be confirmed..."
                          disabled={partnerBusy}
                          required
                        />
                      </div>
                    ) : (
                      <div className="form-group">
                        <label htmlFor="sv-partner-instructions">Visit Instructions (Shared with Agency)</label>
                        <textarea
                          id="sv-partner-instructions"
                          rows={3}
                          value={partnerInstructions}
                          onChange={(e) => setPartnerInstructions(e.target.value)}
                          placeholder="Gate entry code, site contact, keys, or visitor instructions..."
                          disabled={partnerBusy}
                        />
                      </div>
                    )}
                  </>
                )}

                <label
                  style={{
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 8,
                    fontSize: "0.84rem",
                    marginTop: 14,
                    padding: "10px 12px",
                    borderRadius: 8,
                    background: "rgba(15, 23, 42, 0.04)",
                    border: "1px solid rgba(148, 163, 184, 0.25)",
                    cursor: "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={partnerConfirmed}
                    onChange={(e) => setPartnerConfirmed(e.target.checked)}
                    disabled={partnerBusy}
                    style={{ marginTop: 3 }}
                  />
                  <span>
                    {partnerFeedbackMode
                      ? "I confirm this inspection feedback and completion update should be sent to the partner agency."
                      : `I confirm submitting this ${partnerDecision.toLowerCase()} decision.`}
                  </span>
                </label>
              </div>
              <div className="modal-footer">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setPartnerDecisionVisit(null)}
                  disabled={partnerBusy}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={partnerBusy || !partnerConfirmed}
                >
                  {partnerBusy
                    ? "Submitting..."
                    : partnerFeedbackMode
                    ? "Save Company Feedback"
                    : `Confirm ${partnerDecision}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );

  // ── Screen 3: Schedule Site Visit Full View ──────────────────────────
  if (isCreateOpen) {
    return (
      <div className="site-visits-page">
        {renderToast()}
        <SiteVisitScheduleScreen
          form={scheduleForm}
          fieldErrors={fieldErrors}
          formError={formError}
          refsLoading={refsLoading}
          matchesLoadFailed={matchesLoadFailed}
          submitting={submitting}
          schedulableRequirements={schedulableRequirements}
          matchesForSelectedRequirement={matchesForSelectedRequirement}
          selectedMatch={selectedMatch}
          propertyMap={propertyMap}
          eligibleAgents={eligibleAgents}
          defaultAgentName={defaultAgentName}
          requirementLabel={requirementLabel}
          customerInfoForMatch={(id) => customerInfoForMatch(id)}
          todayInputValue={todayInputValue()}
          onUpdateField={updateScheduleField}
          onReset={() => {
            setScheduleForm(EMPTY_SCHEDULE_FORM);
            setFieldErrors({});
            setFormError(null);
          }}
          onCancel={closeScheduleScreen}
          onSubmit={handleCreateVisit}
        />
        {renderSharedModals()}
      </div>
    );
  }

  // ── Screen 2: Site Visit Detail Full View ────────────────────────────
  if (viewingVisit) {
    const viewProp = resolveVisitProperty(viewingVisit);
    const baseCustomer = viewingVisit.property_match_id
      ? customerInfoForMatch(viewingVisit.property_match_id)
      : {
          name: viewingVisit.customer_name || "",
          phone: viewingVisit.customer_phone || "",
          email: viewingVisit.customer_email || null,
          leadStatus: viewingVisit.customer_lead_status || viewingVisit.status,
          sourceLabel: viewingVisit.is_own_listing_visit ? "Agency Portal" : "Partner Agency",
          contactId: null,
          leadId: null,
          accountId: null,
        };
    const viewCustomer = {
      ...baseCustomer,
      name: viewingVisit.customer_name || baseCustomer.name,
      phone: viewingVisit.customer_phone || baseCustomer.phone,
      email: viewingVisit.customer_email || baseCustomer.email,
      leadStatus: viewingVisit.customer_lead_status || baseCustomer.leadStatus,
      sourceLabel: viewingVisit.customer_source_label || baseCustomer.sourceLabel,
    };
    const matchingVisits = viewingVisit.property_match_id
      ? matchVisits && matchVisits.length > 0
        ? matchVisits
        : siteVisits.filter((v) => v.property_match_id === viewingVisit.property_match_id)
      : [viewingVisit];
    const journeyVisits = matchingVisits.some((v) => v.id === viewingVisit.id)
      ? matchingVisits
      : [...matchingVisits, viewingVisit];

    return (
      <div className="site-visits-page">
        {renderToast()}
        <SiteVisitDetailScreen
          visit={viewingVisit}
          property={viewProp}
          customer={viewCustomer}
          assignedAgentName={
            viewingVisit.assigned_to ? userMap.get(viewingVisit.assigned_to) || "Assigned" : "Unassigned"
          }
          journeyVisits={journeyVisits}
          deals={deals}
          canUpdate={userPermissions.canUpdate}
          isPartnerVisit={isPartnerAgencyVisit(viewingVisit)}
          resolveUser={(id) => (id ? userMap.get(id) ?? null : null)}
          onBack={() => setViewingVisit(null)}
          onOpenUpdateModal={(statusOverride) => {
            setEditInitialStatus(statusOverride);
            setEditingVisit(viewingVisit);
          }}
          onOpenPartnerDecision={() => handleOpenPartnerDecision(viewingVisit, false)}
          onVisitUpdated={(updated) => {
            setSiteVisits((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
            setViewingVisit(updated);
          }}
          onToast={showToast}
        />
        {renderSharedModals()}
      </div>
    );
  }

  // ── Screen 1: All Site Visits Dashboard View ─────────────────────────
  return (
    <div className="site-visits-page">
      {renderToast()}

      {/* Hero Banner */}
      <section className="sv-hero-banner" aria-label="Site Visits Overview">
        <div className="sv-hero-left">
          <div className="sv-hero-icon-badge" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="currentColor" width="22" height="22">
              <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z" />
            </svg>
          </div>
          <div>
            <div className="title-row">
              <h1>Site Visits</h1>
              <span className="sv-hero-count">{siteVisits.length} Appointments</span>
            </div>
            <p className="sv-hero-subtitle">
              Manage property site visits, portal visit requests, and buyer feedback cleanly
            </p>
          </div>
        </div>
        {userPermissions.canCreate && (
          <button
            type="button"
            className="btn-schedule-visit"
            onClick={openScheduleScreen}
          >
            + Schedule Site Visit
          </button>
        )}
      </section>

      {stats.requested > 0 && (
        <div className="sv-portal-alert-bar" role="status">
          <span>
            <strong>{stats.requested}</strong> customer portal site visit request
            {stats.requested === 1 ? "" : "s"} waiting for confirmation.
          </span>
          <button
            type="button"
            className="sv-link-btn"
            onClick={() =>
              setQueueFilter((prev) => (prev === "requested" ? "all" : "requested"))
            }
          >
            {queueFilter === "requested" ? "Show all visits" : "Review portal requests →"}
          </button>
        </div>
      )}

      {/* 4 KPI Cards */}
      <div className="site-visits-summary-grid">
        <div className="kpi-card cyan">
          <div className="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </div>
          <div className="kpi-text-box">
            <span className="kpi-label">Total Site Visits</span>
            <span className="kpi-value">{stats.total}</span>
          </div>
        </div>

        <div className="kpi-card green">
          <div className="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
              <polyline points="22 4 12 14.01 9 11.01" />
            </svg>
          </div>
          <div className="kpi-text-box">
            <span className="kpi-label">Completed</span>
            <span className="kpi-value">{stats.completed}</span>
          </div>
        </div>

        <div className="kpi-card amber">
          <div className="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" />
              <polyline points="12 6 12 12 16 14" />
            </svg>
          </div>
          <div className="kpi-text-box">
            <span className="kpi-label">Scheduled</span>
            <span className="kpi-value">{stats.scheduled}</span>
          </div>
        </div>

        <div className="kpi-card purple">
          <div className="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" />
              <line x1="15" y1="9" x2="9" y2="15" />
              <line x1="9" y1="9" x2="15" y2="15" />
            </svg>
          </div>
          <div className="kpi-text-box">
            <span className="kpi-label">Cancelled / No-show</span>
            <span className="kpi-value">{stats.cancelled}</span>
          </div>
        </div>
      </div>

      {/* 3-Column Bento Workspace: Calendar | Upcoming Visits | Insights & Workflow */}
      <div className="sv-bento-grid">
        <SiteVisitCalendarCard
          visits={siteVisits}
          selectedDate={selectedDate}
          onSelectDate={setSelectedDate}
        />

        <section className="sv-center-panel" aria-label="Upcoming Site Visits">
          <div className="sv-center-head">
            <div className="sv-side-card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="17" height="17">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              <h3>
                {selectedDate
                  ? `Site Visits on ${selectedDate}`
                  : queueFilter === "requested"
                  ? "Customer Portal Requests"
                  : "Upcoming & All Site Visits"}
              </h3>
            </div>
            <div className="view-mode-toggle">
              <button
                type="button"
                className={`toggle-btn ${viewMode === "table" ? "active" : ""}`}
                onClick={() => setViewMode("table")}
              >
                Table
              </button>
              <button
                type="button"
                className={`toggle-btn ${viewMode === "grid" ? "active" : ""}`}
                onClick={() => setViewMode("grid")}
              >
                Grid
              </button>
            </div>
          </div>

          {/* Queue Filter Pills + Search/Dropdowns */}
          <div className="sv-center-toolbar">
            <div className="view-mode-toggle" style={{ flexWrap: "wrap" }}>
              <button
                type="button"
                className={`toggle-btn ${queueFilter === "all" ? "active" : ""}`}
                onClick={() => setQueueFilter("all")}
              >
                All ({siteVisits.length})
              </button>
              <button
                type="button"
                className={`toggle-btn ${queueFilter === "requested" ? "active" : ""}`}
                onClick={() => setQueueFilter("requested")}
              >
                Portal Requests ({stats.requested})
              </button>
              <button
                type="button"
                className={`toggle-btn ${queueFilter === "partner" ? "active" : ""}`}
                onClick={() => setQueueFilter("partner")}
              >
                Partner ({siteVisits.filter(isPartnerAgencyVisit).length})
              </button>
              <button
                type="button"
                className={`toggle-btn ${queueFilter === "completed" ? "active" : ""}`}
                onClick={() => setQueueFilter("completed")}
              >
                Completed ({stats.completed})
              </button>
            </div>
          </div>

          <div className="site-visits-filter-container" style={{ marginBottom: 14 }}>
            <div className="filter-search-box">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
              <input
                type="text"
                placeholder="Search property, customer, city, agent..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              {searchQuery && (
                <button className="clear-search-btn" onClick={() => setSearchQuery("")}>
                  &times;
                </button>
              )}
            </div>

            <div className="filter-dropdowns-group">
              <select
                className="filter-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All Statuses</option>
                {SITE_VISIT_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <select
                className="filter-select"
                value={assignedFilter}
                onChange={(e) => setAssignedFilter(e.target.value)}
              >
                <option value="">All Salespersons</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name || u.email}
                  </option>
                ))}
              </select>

              {(searchQuery || statusFilter || assignedFilter || queueFilter !== "all" || selectedDate) && (
                <button
                  className="btn-clear-filters"
                  onClick={() => {
                    setSearchQuery("");
                    setStatusFilter("");
                    setAssignedFilter("");
                    setQueueFilter("all");
                    setSelectedDate(null);
                  }}
                >
                  Clear
                </button>
              )}
            </div>
          </div>

          {loading ? (
            <div className="site-visits-loading-state">
              <div className="spinner"></div>
              <p style={{ margin: 0, color: "#64748b" }}>Loading site visits...</p>
            </div>
          ) : error ? (
            <div className="site-visits-error-state">
              <p style={{ margin: "0 0 12px", color: "#e53e3e", fontWeight: 600 }}>{error}</p>
              <button className="btn-schedule-visit" onClick={fetchVisitsList}>
                Retry
              </button>
            </div>
          ) : filteredVisits.length === 0 ? (
            <div className="site-visits-empty-card">
              <h3>No Site Visits Found</h3>
              <p>
                {searchQuery || statusFilter || assignedFilter || selectedDate
                  ? "No site visits match your active filter."
                  : "No property visits scheduled yet."}
              </p>
              {userPermissions.canCreate && (
                <button type="button" className="btn-schedule-visit" onClick={openScheduleScreen}>
                  + Schedule Site Visit
                </button>
              )}
            </div>
          ) : viewMode === "grid" ? (
            <>
              <div className="site-visits-grid">
                {paginatedVisits.map((visit) => {
                  const prop = resolveVisitProperty(visit);
                  const cust = resolveVisitCustomerName(visit);
                  const dt = formatDateAndTime(visit.scheduled_start, visit.scheduled_end);
                  const badgeClass = getStatusBadgeClass(visit.status);
                  const isPartnerVisit = isPartnerAgencyVisit(visit);
                  return (
                    <div
                      key={visit.id}
                      className="visit-card sv-clickable-card"
                      onClick={() => setViewingVisit(visit)}
                    >
                      <div className="visit-card-header">
                        <div className="visit-datetime-badge">
                          <span>{dt.date} · {dt.time}</span>
                        </div>
                        <span className={`badge ${badgeClass}`}>{visit.status}</span>
                      </div>
                      <h3 className="visit-prop-name">
                        {prop?.name ||
                          (visit.property_match_id
                            ? `Property #${visit.property_match_id.substring(0, 8)}`
                            : isPartnerVisit
                            ? `Partner Visit #${visit.id.substring(0, 8)}`
                            : `Own Listing Visit #${visit.id.substring(0, 8)}`)}
                      </h3>
                      <div className="visit-buyer-line">
                        <span>{cust.name || "Customer"}{cust.phone ? ` · ${cust.phone}` : ""}</span>
                      </div>
                      <div className="visit-details-box">
                        <div className="visit-detail-row">
                          <span>Agent:</span>
                          <span>{visit.assigned_to ? userMap.get(visit.assigned_to) || "Assigned" : "Unassigned"}</span>
                        </div>
                        {visit.follow_up_required && (
                          <div className="visit-detail-row">
                            <span>Follow-up:</span>
                            <FollowUpBadge visit={visit} />
                          </div>
                        )}
                      </div>
                      <div className="visit-card-footer" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          className="sv-view-pill-btn"
                          onClick={() => setViewingVisit(visit)}
                        >
                          View Details
                        </button>
                        {userPermissions.canUpdate && (
                          <button
                            type="button"
                            className="btn-action-icon"
                            title="Quick Update"
                            onClick={() => {
                              setEditInitialStatus(undefined);
                              setEditingVisit(visit);
                            }}
                          >
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                              <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                              <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
                            </svg>
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
              <Pagination
                currentPage={safePage}
                totalItems={filteredVisits.length}
                pageSize={ITEMS_PER_PAGE}
                onPageChange={setCurrentPage}
                entityName="site visits"
                showPageIndicator
                className="site-visits-pagination"
              />
            </>
          ) : (
            <>
              <div className="site-visits-table-scroll">
                <table className="site-visits-table">
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>Customer</th>
                      <th>Date &amp; Time</th>
                      <th>Status</th>
                      <th style={{ textAlign: "right" }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginatedVisits.map((visit) => {
                      const prop = resolveVisitProperty(visit);
                      const cust = resolveVisitCustomerName(visit);
                      const dt = formatDateAndTime(visit.scheduled_start, visit.scheduled_end);
                      const badgeClass = getStatusBadgeClass(visit.status);
                      const isPartnerVisit = isPartnerAgencyVisit(visit);
                      const assessment = conflictAssessmentByVisitId.get(visit.id);
                      const hasConflict =
                        Boolean(assessment?.hasEarlierRequestForSameSlot) ||
                        (assessment?.conflictingVisitIds.length || 0) > 0;

                      return (
                        <tr
                          key={visit.id}
                          className="sv-table-row-clickable"
                          onClick={() => setViewingVisit(visit)}
                        >
                          <td>
                            <div className="sv-table-prop-cell">
                              {prop?.primary_image_url ? (
                                <img
                                  src={prop.primary_image_url}
                                  alt={prop.name}
                                  className="sv-table-thumb"
                                />
                              ) : (
                                <div className="sv-table-thumb sv-thumb-fallback">
                                  {(prop?.name || "P").charAt(0).toUpperCase()}
                                </div>
                              )}
                              <div>
                                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                                  <strong>
                                    {prop?.name ||
                                      (visit.property_match_id
                                        ? `Property #${visit.property_match_id.substring(0, 8)}`
                                        : isPartnerVisit
                                        ? `Partner Visit #${visit.id.substring(0, 8)}`
                                        : `Own Listing Visit #${visit.id.substring(0, 8)}`)}
                                  </strong>
                                  <NewRequestTag
                                    createdAt={visit.created_at}
                                    show={visit.status === "Requested"}
                                  />
                                  {hasConflict && (
                                    <span className="badge badge-requested" style={{ fontSize: "0.68rem" }}>
                                      Conflict
                                    </span>
                                  )}
                                </div>
                                <div className="sv-table-subtext">
                                  {prop
                                    ? [prop.unit_number, prop.address, prop.city].filter(Boolean).join(" · ")
                                    : visit.is_own_listing_visit
                                    ? ownListingVisitLabel(visit)
                                    : isPartnerVisit
                                    ? "Agency Collaboration"
                                    : "Scheduled property visit"}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td>
                            <div className="sv-table-cust-cell">
                              <span className="sv-mini-avatar">
                                {getInitials(cust.name || "Customer")}
                              </span>
                              <div>
                                <strong>{cust.name || "Customer"}</strong>
                                <div className="sv-table-subtext">{cust.phone || "—"}</div>
                              </div>
                            </div>
                          </td>
                          <td>
                            <strong>{dt.date}</strong>
                            <div className="sv-table-subtext">{dt.time}</div>
                          </td>
                          <td>
                            <span className={`badge ${badgeClass}`}>{visit.status}</span>
                          </td>
                          <td onClick={(e) => e.stopPropagation()}>
                            <div className="action-buttons-group" style={{ justifyContent: "flex-end" }}>
                              <button
                                type="button"
                                className="sv-view-pill-btn"
                                onClick={() => setViewingVisit(visit)}
                              >
                                View
                              </button>
                              {userPermissions.canUpdate && isPartnerVisit && (
                                <button
                                  type="button"
                                  className="btn-action-icon"
                                  title="Partner Decision / Feedback"
                                  onClick={() => handleOpenPartnerDecision(visit, false)}
                                >
                                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                    <polyline points="20 6 9 17 4 12" />
                                  </svg>
                                </button>
                              )}
                              {userPermissions.canUpdate && (
                                <button
                                  type="button"
                                  className="btn-action-icon"
                                  title="Update Visit"
                                  onClick={() => {
                                    setEditInitialStatus(undefined);
                                    setEditingVisit(visit);
                                  }}
                                >
                                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                                    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
                                  </svg>
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <Pagination
                currentPage={safePage}
                totalItems={filteredVisits.length}
                pageSize={ITEMS_PER_PAGE}
                onPageChange={setCurrentPage}
                entityName="site visits"
                showPageIndicator
                className="site-visits-pagination"
              />
            </>
          )}
        </section>

        <SiteVisitInsightsStack stats={stats} />
      </div>

      {renderSharedModals()}
    </div>
  );
}
