import { useState, useEffect, useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import type { Contact, ContactRelationship } from "../../types/contact";
import { User } from "../../types/user";
import { getContactRelationships, getContacts } from "../../services/contactService";
import {
  inviteCustomerContact,
  resendCustomerPortalInvitation,
} from "../../services/customerPortalAdminService";
import { getCustomerPortalPermissions } from "../../utils/customerPortalPermissions";
import { getUsers } from "../../services/userService";
import { getAccounts } from "../../services/accountService";
import { getContactPermissions } from "../../utils/contactPermissions";
import ContactFormModal from "../../components/contacts/ContactFormModal";
import ContactViewModal from "../../components/contacts/ContactViewModal";
import ContactDeleteConfirm from "../../components/contacts/ContactDeleteConfirm";
import { ImportExportActions } from "../../components/common/import-export/ImportExportActions";
import { Pagination } from "../../components/common/Pagination";
import { formatDateTime } from "../../utils/dateFormatter";
import "../users/Users.css";
import "../leads/Leads.css";
import "../../components/common/CrmActionButtons.css";
import "./ContactsCrm.css";
import { Building2, MailQuestion, TriangleAlert, UserCheck, UserPlus, Users as UsersIcon } from "lucide-react";
import SummaryCards, { type SummaryCard } from "../../components/common/SummaryCards";
import { summarizeContacts } from "../../utils/recordSummary";

const AGENCY_SOURCE = "Agency Collaboration";

/** Statuses from which staff may (re)send a portal invitation. */
const INVITABLE_STATUSES = new Set([
  "Not Invited",
  "Invitation Pending",
  "Invitation Expired",
  "Invitation Failed",
]);

function portalTone(status?: string): string {
  switch (status) {
    case "Registered":
      return "tone-success";
    case "Invitation Sent":
      return "tone-info";
    case "Invitation Pending":
    case "Invitation Expired":
      return "tone-warning";
    case "Invitation Failed":
    case "Suspended":
      return "tone-danger";
    default:
      return "tone-neutral";
  }
}

function apiErrorMessage(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
  return fallback;
}

export default function Contacts() {
  /* ─── Permissions ─── */
  const permissions = useMemo(() => getContactPermissions(), []);
  const portalPermissions = useMemo(() => getCustomerPortalPermissions(), []);

  /* ─── State ─── */
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [accounts, setAccounts] = useState<any[]>([]);
  const [relationships, setRelationships] = useState<Record<string, ContactRelationship>>({});
  const [portalDetailsFailed, setPortalDetailsFailed] = useState(false);
  const [inviteTarget, setInviteTarget] = useState<Contact | null>(null);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchParams] = useSearchParams();

  // Filters
  const [search, setSearch] = useState(() => searchParams.get("search") || "");
  const [sourceFilter, setSourceFilter] = useState("");
  const [assignedFilter, setAssignedFilter] = useState("");
  const [portalFilter, setPortalFilter] = useState("");

  // Pagination
  const ITEMS_PER_PAGE = 10;
  const [currentPage, setCurrentPage] = useState(1);

  useEffect(() => {
    setCurrentPage(1);
  }, [search, sourceFilter, assignedFilter, portalFilter]);

  useEffect(() => {
    const s = searchParams.get("search");
    if (s) setSearch(s);
  }, [searchParams]);

  // Modals
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editContact, setEditContact] = useState<Contact | null>(null);
  const [viewContact, setViewContact] = useState<Contact | null>(null);
  const [deleteContact, setDeleteContact] = useState<Contact | null>(null);


  // Toast
  const [notification, setNotification] = useState<{ message: string; type: "success" | "error" } | null>(null);

  /* ─── Data Fetching ─── */

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [contactsData, usersData, accountsData, relationshipRows] = await Promise.all([
        getContacts(),
        getUsers(),
        getAccounts(),
        // Agency, booking and portal details are extra: the list still loads without them.
        getContactRelationships().catch(() => null),
      ]);
      setContacts(contactsData);
      setUsers(usersData);
      setAccounts(accountsData);
      setPortalDetailsFailed(relationshipRows === null);
      setRelationships(Object.fromEntries((relationshipRows ?? []).map((r) => [r.contact_id, r])));
    } catch (err: any) {
      console.error("Fetch contacts error:", err);
      if (err?.response?.status === 401 || err?.status === 401) {
        setError("Your session has expired. Please log in again.");
      } else if (err?.response?.status >= 500 || err?.status >= 500) {
        setError("Unable to load contacts. Please try again.");
      } else {
        setError(
          err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "Unable to load contacts."
        );
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Recalculate dropdown position from trigger button
  // Toggle actions dropdown for a contact row
  /* ─── Helpers ─── */

  const showToast = (message: string, type: "success" | "error" = "success") => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3500);
  };

  const getUserDisplay = (userId?: string | null): { name: string; role: string } => {
    if (!userId) return { name: "—", role: "" };
    const user = users.find((u) => u.id === userId);
    return user
      ? { name: user.full_name, role: user.role ?? "" }
      : { name: "—", role: "" };
  };

  const getAccountDisplay = (accountId?: string | null): string => {
    if (!accountId) return "—";
    const account = accounts.find((a) => a.id === accountId);
    return account ? account.name : "—";
  };

  const clearFilters = () => {
    setSearch("");
    setSourceFilter("");
    setAssignedFilter("");
    setPortalFilter("");
    setCurrentPage(1);
  };

  const hasActiveFilters = search || sourceFilter || assignedFilter || portalFilter;

  const portalStatusOf = (contactId: string): string =>
    relationships[contactId]?.portal_status || "Not Invited";

  /* ─── Summary cards ─── */
  const summary = summarizeContacts(contacts, relationships);
  // Portal figures are unknown, not zero, when the portal details did not load
  const portalCard = (value: number, note: string) =>
    portalDetailsFailed ? { value: null, note: "Portal details unavailable" } : { value, note };
  const summaryCards: SummaryCard[] = [
    { title: "Total Contacts", value: summary.total, note: "All contact records", icon: UsersIcon, tone: "total" },
    { title: "Portal Registered", ...portalCard(summary.registered, "Using the customer portal"), icon: UserCheck, tone: "converted" },
    { title: "Awaiting Registration", ...portalCard(summary.awaiting, "Invited, not registered yet"), icon: MailQuestion, tone: "contacted" },
    { title: "Not Invited", ...portalCard(summary.notInvited, "No portal invitation sent"), icon: UserPlus, tone: "new" },
    { title: "Invite Problems", ...portalCard(summary.problems, "Expired, failed or suspended"), icon: TriangleAlert, tone: "lost" },
    { title: "Linked to Account", value: summary.withAccount, note: "Belong to an account", icon: Building2, tone: "qualified" },
  ];

  /* ─── Filtering (client-side) ─── */

  const filteredContacts = contacts.filter((contact) => {
    // Text search
    if (search) {
      const q = search.toLowerCase();
      const matchesSearch =
        (contact.full_name || "").toLowerCase().includes(q) ||
        (contact.email || "").toLowerCase().includes(q) ||
        (contact.phone || "").toLowerCase().includes(q) ||
        (contact.company || "").toLowerCase().includes(q) ||
        (relationships[contact.id]?.agency_name || "").toLowerCase().includes(q) ||
        (relationships[contact.id]?.bookings || []).some(
          (b) =>
            (b.property_name || "").toLowerCase().includes(q) ||
            b.booking_reference.toLowerCase().includes(q)
        );
      if (!matchesSearch) return false;
    }
    if (portalFilter && portalStatusOf(contact.id) !== portalFilter) return false;
    // Source filter
    if (sourceFilter && contact.source !== sourceFilter) return false;
    // Assigned filter
    if (assignedFilter && contact.assigned_to !== assignedFilter) return false;

    return true;
  });

  const totalPages = Math.max(1, Math.ceil(filteredContacts.length / ITEMS_PER_PAGE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedContacts = useMemo(() => {
    const start = (safePage - 1) * ITEMS_PER_PAGE;
    return filteredContacts.slice(start, start + ITEMS_PER_PAGE);
  }, [filteredContacts, safePage]);

  // If the current page becomes invalid after filtering/deleting records, automatically move to the last valid page
  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages);
    } else if (currentPage < 1) {
      setCurrentPage(1);
    }
  }, [currentPage, totalPages]);

  // Collect unique sources from data
  const uniqueSources = Array.from(new Set(contacts.map((c) => c.source).filter(Boolean))) as string[];

  /* ─── Action Handlers ─── */

  const handleCreate = () => {
    setEditContact(null);
    setIsFormOpen(true);
  };

  const handleView = (contact: Contact) => {
    setViewContact(contact);
  };

  const handleEdit = (contact: Contact) => {
    setViewContact(null);
    setEditContact(contact);
    setIsFormOpen(true);
  };

  const handleDeleteClick = (contact: Contact) => {
    setDeleteContact(contact);
  };

  const handleFormSuccess = (savedContact: Contact) => {
    setContacts((prev) => {
      const isExisting = prev.some((c) => c.id === savedContact.id);
      if (isExisting) {
        return prev.map((c) => (c.id === savedContact.id ? savedContact : c));
      } else {
        return [savedContact, ...prev];
      }
    });
    fetchData();
    showToast(editContact ? "Contact updated successfully" : "Contact created successfully");
  };

  const handleDeleteSuccess = () => {
    fetchData();
    showToast("Contact deleted successfully");
  };

  const openInvite = (contact: Contact) => {
    setInviteError(null);
    setInviteTarget(contact);
  };

  const handleSendInvite = async () => {
    if (!inviteTarget) return;
    const rel = relationships[inviteTarget.id];
    setInviteBusy(true);
    setInviteError(null);
    try {
      if (rel?.portal_user_id) {
        await resendCustomerPortalInvitation(rel.portal_user_id);
      } else {
        await inviteCustomerContact(inviteTarget.id, {
          // Agency buyers get an individual Account of their own; other contacts keep the
          // existing rule that they must already belong to an Account.
          createAccountIfMissing: inviteTarget.source === AGENCY_SOURCE,
        });
      }
      showToast(`Customer portal invitation sent to ${inviteTarget.email}`);
      setInviteTarget(null);
      fetchData();
    } catch (err: any) {
      setInviteError(apiErrorMessage(err, "The invitation could not be sent. Please try again."));
      // A failed send is recorded on the contact; refresh so the status shows it.
      fetchData();
    } finally {
      setInviteBusy(false);
    }
  };

  /* ─── Render ─── */

  if (!permissions.view) {
    return (
      <div className="leads-page">
        <div className="alert-box error" style={{ margin: "2rem" }}>
          You do not have permission to view contacts.
        </div>
      </div>
    );
  }

  return (
    <div className="leads-page">
      {/* Toast Notification */}
      {notification && (
        <div className={`notification-toast ${notification.type}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            {notification.type === "success" ? (
              <>
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                <polyline points="22 4 12 14.01 9 11.01"></polyline>
              </>
            ) : (
              <>
                <circle cx="12" cy="12" r="10"></circle>
                <line x1="12" y1="8" x2="12" y2="12"></line>
                <line x1="12" y1="16" x2="12.01" y2="16"></line>
              </>
            )}
          </svg>
          {notification.message}
        </div>
      )}

      {/* Header Section */}
      <div className="page-header">
        <div>
          <h1>Contacts</h1>
          <p className="text-muted">Manage your real estate customer/contact records.</p>
        </div>
        <div className="header-actions">
          <ImportExportActions
            moduleId="contacts"
            records={filteredContacts}
            fetchAllRecords={getContacts}
            onImportSuccess={fetchData}
            canImport={permissions.create}
            canExport={permissions.view}
          />
          {permissions.create && (
            <button className="btn-primary" onClick={handleCreate}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="12" y1="5" x2="12" y2="19"></line>
                <line x1="5" y1="12" x2="19" y2="12"></line>
              </svg>
              Add Contact
            </button>
          )}
        </div>
      </div>

      {/* Summary cards: counted from every contact, not the filtered page */}
      {!error && (
        <SummaryCards label="Contact summary" loading={loading && contacts.length === 0} cards={summaryCards} />
      )}

      {/* Filters Section */}
      <div className="leads-filter-bar">
        <div className="leads-search-box">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8"></circle>
            <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
          </svg>
          <input
            type="text"
            placeholder="Search contacts..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        
        <select 
          value={sourceFilter} 
          onChange={(e) => setSourceFilter(e.target.value)}
          className="filter-select"
        >
          <option value="">All Sources</option>
          {uniqueSources.map(s => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        
        <select 
          value={assignedFilter} 
          onChange={(e) => setAssignedFilter(e.target.value)}
          className="filter-select"
        >
          <option value="">All Assignees</option>
          {users.map(u => (
            <option key={u.id} value={u.id}>{u.full_name}</option>
          ))}
        </select>

        <select
          value={portalFilter}
          onChange={(e) => setPortalFilter(e.target.value)}
          className="filter-select"
          aria-label="Filter by customer portal status"
        >
          <option value="">All Portal Statuses</option>
          {["Not Invited", "Invitation Sent", "Invitation Expired", "Invitation Failed", "Registered", "Suspended"].map((st) => (
            <option key={st} value={st}>{st}</option>
          ))}
        </select>
        
        {hasActiveFilters && (
          <button 
            className="btn-clear-filters" 
            onClick={clearFilters} 
            title="Clear all filters"
            style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ width: '16px', height: '16px' }}>
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
            Clear Filters
          </button>
        )}
      </div>

      {/* Main Content Area */}
      <div className="leads-table-container">
        {loading ? (
        <div className="leads-loading">
          <div className="leads-loading-spinner"></div>
          <p>Loading contacts...</p>
        </div>
      ) : error ? (
        <div className="error-state" style={{ padding: "60px 20px", textAlign: "center" }}>
          <div style={{
            width: 48, height: 48, borderRadius: "50%", background: "rgba(231,76,60,0.1)",
            display: "flex", alignItems: "center", justifyContent: "center", margin: "0 auto 16px"
          }}>
            <svg viewBox="0 0 24 24" fill="none" stroke="#e74c3c" strokeWidth="2" width="24" height="24">
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="12" y1="8" x2="12" y2="12"></line>
              <line x1="12" y1="16" x2="12.01" y2="16"></line>
            </svg>
          </div>
          <p style={{ color: "#e74c3c", fontWeight: 500, marginBottom: 8 }}>{error}</p>
          <button className="btn-secondary" onClick={fetchData} style={{ marginTop: 8 }}>
            Retry
          </button>
        </div>
      ) : filteredContacts.length === 0 ? (
        <div className="leads-empty-state">
          <div className="leads-empty-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path>
              <circle cx="9" cy="7" r="4"></circle>
              <path d="M23 21v-2a4 4 0 0 0-3-3.87"></path>
              <path d="M16 3.13a4 4 0 0 1 0 7.75"></path>
            </svg>
          </div>
          <h3>No contacts found</h3>
          <p className="text-muted">
            {hasActiveFilters 
              ? "Try adjusting your filters or search term."
              : "Get started by adding your first contact."}
          </p>
        </div>
      ) : (
        <>
          <div className="leads-table-wrapper">
            <table className="leads-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Contact Info</th>
                <th>Company / Title</th>
                <th>Account</th>
                <th>Source</th>
                <th>Agency &amp; Booking</th>
                <th>Status</th>
                <th>Assigned To</th>
                <th>Updated</th>
                <th style={{ width: '80px', textAlign: 'center' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {paginatedContacts.map((contact) => {
                const assignedUser = getUserDisplay(contact.assigned_to);
                const rel = relationships[contact.id];
                const firstBooking = rel?.bookings?.[0];
                const portalStatus = rel?.portal_status || "Not Invited";
                const contactStatus = rel?.contact_status || (portalStatus === "Registered" ? "Active" : "Pending Invitation");
                const canInviteRow =
                  portalPermissions.canInvite && INVITABLE_STATUSES.has(portalStatus);
                const inviteBlockedReason = !contact.email
                  ? "Add an email address to invite this contact"
                  : null;
                return (
                  <tr key={contact.id}>
                    <td>
                      <div className="lead-name-cell">
                        <div className="lead-avatar">
                          {(contact.full_name || "-").charAt(0).toUpperCase()}
                        </div>
                        <span className="lead-name-text">{contact.full_name || "—"}</span>
                      </div>
                    </td>
                    <td>
                      {contact.email && <div className="text-sm">{contact.email}</div>}
                      {contact.phone && <div className="text-sm text-muted">{contact.phone}</div>}
                      {!contact.email && !contact.phone && <div className="text-muted">—</div>}
                    </td>
                    <td>
                      {contact.company && <div className="text-sm fw-medium">{contact.company}</div>}
                      {contact.job_title && <div className="text-sm text-muted">{contact.job_title}</div>}
                      {!contact.company && !contact.job_title && <div className="text-muted">—</div>}
                    </td>
                    <td>
                      <div className="text-sm">{getAccountDisplay(contact.account_id)}</div>
                    </td>
                    <td>
                      {contact.source === AGENCY_SOURCE ? (
                        <span className="contact-source-agency">{contact.source}</span>
                      ) : contact.source ? (
                        <span className="badge badge-secondary">{contact.source}</span>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td>
                      {rel?.agency_name || firstBooking ? (
                        <div className="contact-rel-cell">
                          {rel?.agency_name && <span className="contact-rel-agency">{rel.agency_name}</span>}
                          {firstBooking && (
                            <>
                              <span className="contact-rel-property">
                                {firstBooking.property_name || "Property"}
                                {firstBooking.property_city ? `, ${firstBooking.property_city}` : ""}
                              </span>
                              <span className="contact-rel-ref" title={`Booking ${firstBooking.booking_status}`}>
                                {firstBooking.booking_reference} · {firstBooking.booking_status}
                              </span>
                            </>
                          )}
                          {rel && rel.bookings.length > 1 && (
                            <span className="contact-rel-more">+{rel.bookings.length - 1} more booking(s)</span>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td>
                      <div className="contact-status-stack">
                        <span className={`contact-pill ${contactStatus === "Active" ? "tone-success" : "tone-neutral"}`}>
                          {contactStatus}
                        </span>
                        <span
                          className={`contact-pill ${portalTone(portalStatus)}`}
                          title={
                            rel?.last_error ||
                            (rel?.invitation_expires_at && portalStatus === "Invitation Sent"
                              ? `Link valid until ${formatDateTime(rel.invitation_expires_at)}`
                              : "Customer portal")
                          }
                        >
                          Portal: {portalStatus}
                        </span>
                      </div>
                    </td>
                    <td>
                      {contact.assigned_to && assignedUser.name !== "—" ? (
                        <div style={{ lineHeight: 1.3 }}>
                          <span style={{ fontWeight: 500 }}>{assignedUser.name}</span>
                          {assignedUser.role && (
                            <>
                              <br />
                              <span className="text-dim" style={{ fontSize: '0.78rem' }}>{assignedUser.role}</span>
                            </>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td>
                      <div className="text-sm text-muted">
                        {formatDateTime(contact.updated_at)}
                      </div>
                    </td>
                    <td className="actions-cell">
                    <div className="crm-inline-actions">
                      {permissions.view && (
                        <button
                          type="button"
                          className="crm-action-btn view-btn"
                          title="View Contact"
                          aria-label="View Contact"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleView(contact);
                          }}
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                            <circle cx="12" cy="12" r="3"></circle>
                          </svg>
                        </button>
                      )}
                      {canInviteRow && (
                        <button
                          type="button"
                          className="crm-action-btn invite-btn"
                          title={inviteBlockedReason || (rel?.portal_user_id ? "Resend Customer Portal Invitation" : "Invite to Customer Portal")}
                          aria-label="Invite to Customer Portal"
                          disabled={Boolean(inviteBlockedReason)}
                          onClick={(e) => {
                            e.stopPropagation();
                            openInvite(contact);
                          }}
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                            <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path>
                            <polyline points="22,6 12,13 2,6"></polyline>
                          </svg>
                        </button>
                      )}
                      {permissions.update && (
                        <button
                          type="button"
                          className="crm-action-btn edit-btn"
                          title="Edit Contact"
                          aria-label="Edit Contact"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleEdit(contact);
                          }}
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                            <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
                          </svg>
                        </button>
                      )}
                      {permissions.delete && (
                        <button
                          type="button"
                          className="crm-action-btn delete-btn"
                          title="Delete Contact"
                          aria-label="Delete Contact"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteClick(contact);
                          }}
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                            <polyline points="3 6 5 6 21 6"></polyline>
                            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                            <line x1="10" y1="11" x2="10" y2="17"></line>
                            <line x1="14" y1="11" x2="14" y2="17"></line>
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
            totalItems={filteredContacts.length}
            pageSize={ITEMS_PER_PAGE}
            onPageChange={setCurrentPage}
            entityName="contacts"
          />
        </>
      )}
      </div>

      

      {/* Modals */}
      {isFormOpen && (
        <ContactFormModal
          contact={editContact}
          onClose={() => setIsFormOpen(false)}
          onSuccess={handleFormSuccess}
        />
      )}

      {viewContact && (
        <ContactViewModal
          contact={viewContact}
          users={users}
          accounts={accounts}
          onClose={() => setViewContact(null)}
        />
      )}

      {inviteTarget && (() => {
        const rel = relationships[inviteTarget.id];
        const isResend = Boolean(rel?.portal_user_id);
        const willCreateAccount = !isResend && !inviteTarget.account_id && inviteTarget.source === AGENCY_SOURCE;
        return (
          <div
            className="contact-invite-overlay"
            role="dialog"
            aria-modal="true"
            aria-labelledby="contact-invite-title"
            onClick={() => !inviteBusy && setInviteTarget(null)}
          >
            <div className="contact-invite-dialog" onClick={(e) => e.stopPropagation()}>
              <h3 id="contact-invite-title">
                {isResend ? "Resend customer portal invitation" : "Invite to Customer Portal"}
              </h3>
              <p>
                {inviteTarget.full_name} will get a one-time activation link by email, valid for 48 hours.
                They choose their own password; no password is created for them.
              </p>
              <dl className="contact-invite-facts">
                <dt>Email</dt>
                <dd>{inviteTarget.email}</dd>
                <dt>Mobile</dt>
                <dd>{inviteTarget.phone || "—"}</dd>
                {rel?.agency_name && (
                  <>
                    <dt>Agency</dt>
                    <dd>{rel.agency_name}</dd>
                  </>
                )}
                {rel?.bookings?.[0] && (
                  <>
                    <dt>Booking</dt>
                    <dd>
                      {rel.bookings[0].booking_reference} · {rel.bookings[0].property_name || "Property"}
                    </dd>
                  </>
                )}
                <dt>Portal status</dt>
                <dd>{rel?.portal_status || "Not Invited"}</dd>
              </dl>
              {willCreateAccount && (
                <div className="contact-invite-note">
                  This buyer has no Account yet. An individual Account will be created for them so their
                  bookings and payments stay separate from other customers.
                </div>
              )}
              {inviteError && <div className="contact-invite-error" role="alert">{inviteError}</div>}
              <div className="contact-invite-actions">
                <button type="button" className="btn-secondary" disabled={inviteBusy} onClick={() => setInviteTarget(null)}>
                  Cancel
                </button>
                <button type="button" className="btn-primary" disabled={inviteBusy} onClick={handleSendInvite}>
                  {inviteBusy ? "Sending…" : isResend ? "Resend Invitation" : "Send Invitation"}
                </button>
              </div>
            </div>
          </div>
        );
      })()}

      {deleteContact && (
        <ContactDeleteConfirm
          contact={deleteContact}
          onClose={() => setDeleteContact(null)}
          onSuccess={handleDeleteSuccess}
        />
      )}
    </div>
  );
}
