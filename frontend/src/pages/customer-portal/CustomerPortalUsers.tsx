import React, { useState, useEffect, useCallback, useMemo } from "react";
import {
  UsersIcon,
  UserPlusIcon,
  SearchIcon,
  RefreshIcon,
  CheckCircleIcon,
  AlertCircleIcon,
  ClockIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  XIcon,
  MailIcon,
  BuildingIcon,
  UserCheckIcon,
} from "../../components/common/SupportPortalIcons";
import {
  getCustomerPortalUsers,
  inviteCustomerContact,
  updateCustomerPortalUserStatus,
  resendCustomerPortalInvitation,
  revokeCustomerPortalInvitation,
} from "../../services/customerPortalAdminService";
import { getContactRelationships, getContacts } from "../../services/contactService";
import { getAccounts } from "../../services/accountService";
import { getCustomerPortalPermissions } from "../../utils/customerPortalPermissions";
import {
  buildPortalInviteCandidates,
  filterPortalInviteCandidates,
  pruneSelectedContactIds,
  toggleContactInviteSelection,
  type InviteFilterMode,
  type PortalInviteCandidate,
} from "../../utils/customerPortalInviteMapping";
import type { CustomerPortalUserRow, PortalInviteResponse } from "../../types/customerPortal";
import type { Contact, ContactRelationship } from "../../types/contact";
import type { Account } from "../../types/account";
import "./CustomerPortalUsers.css";

export default function CustomerPortalUsers() {
  const [users, setUsers] = useState<CustomerPortalUserRow[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [relationships, setRelationships] = useState<Record<string, ContactRelationship>>({});
  const [loading, setLoading] = useState(true);
  const [contactsLoading, setContactsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contactsError, setContactsError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  const isFetchingContactsRef = React.useRef(false);

  // Permissions
  const permissions = useMemo(() => getCustomerPortalPermissions(), []);

  // Filters
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Modals
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [selectedContactIds, setSelectedContactIds] = useState<string[]>([]);
  const [inviteSearch, setInviteSearch] = useState("");
  const [inviteFilterMode, setInviteFilterMode] = useState<InviteFilterMode>("all");
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const [inviting, setInviting] = useState(false);
  const [inviteSummary, setInviteSummary] = useState<{
    succeeded: Array<{ candidate: PortalInviteCandidate; response: PortalInviteResponse }>;
    failed: Array<{ candidate: PortalInviteCandidate; error: string }>;
  } | null>(null);

  // Action & Confirmation Dialog State
  const [confirmAction, setConfirmAction] = useState<{
    type: "suspend" | "reactivate" | "resend" | "revoke";
    user: CustomerPortalUserRow;
  } | null>(null);
  const [statusUpdatingId, setStatusUpdatingId] = useState<string | null>(null);

  const showToast = (message: string, type: "success" | "error" = "success") => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 4000);
  };

  // Fetch Users
  const fetchPortalUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getCustomerPortalUsers();
      setUsers(data || []);
    } catch (err: any) {
      console.error("Failed to fetch customer portal users:", err);
      setError(err?.response?.data?.detail || err?.message || "Failed to load portal users.");
    } finally {
      setLoading(false);
    }
  }, []);

  // Reusable Contact, Account and Relationship Loader for Customer Portal Invites
  const loadContacts = useCallback(async () => {
    if (isFetchingContactsRef.current) return;
    isFetchingContactsRef.current = true;
    setContactsLoading(true);
    setContactsError(null);
    try {
      const [contactList, accountList, relationshipList] = await Promise.all([
        getContacts(),
        getAccounts().catch(() => [] as Account[]),
        getContactRelationships().catch(() => [] as ContactRelationship[]),
      ]);
      const fetchedContacts = contactList || [];
      const fetchedAccounts = accountList || [];
      const fetchedRelationships = Object.fromEntries(
        (relationshipList || []).map((rel) => [rel.contact_id, rel])
      );
      setContacts(fetchedContacts);
      setAccounts(fetchedAccounts);
      setRelationships(fetchedRelationships);
    } catch (err: any) {
      console.error("Failed to load contacts for portal invites:", err);
      setContactsError(
        err?.response?.data?.detail ||
        err?.message ||
        "Failed to load CRM contacts. Please check connection and try again."
      );
    } finally {
      setContactsLoading(false);
      isFetchingContactsRef.current = false;
    }
  }, []);

  // Fetch both Portal Users and Contacts on initial mount
  useEffect(() => {
    fetchPortalUsers();
    loadContacts();
  }, [fetchPortalUsers, loadContacts]);

  // Combined Refresh for both Customer Portal Users and CRM Contacts
  const handleRefreshAll = useCallback(async () => {
    await Promise.all([fetchPortalUsers(), loadContacts()]);
  }, [fetchPortalUsers, loadContacts]);

  // Handle opening the Invite Customer Contact modal
  const handleOpenInviteModal = useCallback(() => {
    setSelectedContactIds([]);
    setInviteSearch("");
    setInviteFilterMode("all");
    setSelectionError(null);
    setInviteSummary(null);
    setIsInviteOpen(true);
    handleRefreshAll();
  }, [handleRefreshAll]);

  // Dynamic KPI Calculations strictly from actual Customer Portal Users API response
  const kpis = useMemo(() => {
    const total = users.length;
    const active = users.filter((u) => u.status?.trim() === "Active").length;
    const invited = users.filter((u) => u.status?.trim() === "Invited").length;
    const suspended = users.filter((u) => u.status?.trim() === "Suspended").length;
    return { total, active, invited, suspended };
  }, [users]);

  // Filtered Users
  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      if (statusFilter && u.status !== statusFilter) return false;
      if (searchTerm) {
        const q = searchTerm.toLowerCase();
        const matchName = u.contact_name?.toLowerCase().includes(q);
        const matchAccount = u.account_name?.toLowerCase().includes(q);
        const matchEmail = u.email?.toLowerCase().includes(q);
        if (!matchName && !matchAccount && !matchEmail) return false;
      }
      return true;
    });
  }, [users, statusFilter, searchTerm]);

  // Build strict contact-id-indexed invite candidates from all tenant contacts
  const inviteCandidates = useMemo(
    () =>
      buildPortalInviteCandidates({
        contacts,
        accounts,
        portalUsers: users,
        relationships,
      }),
    [contacts, accounts, users, relationships]
  );

  const inviteCandidatesById = useMemo(() => {
    const map = new Map<string, PortalInviteCandidate>();
    for (const c of inviteCandidates) {
      map.set(c.contactId, c);
    }
    return map;
  }, [inviteCandidates]);

  useEffect(() => {
    setSelectedContactIds((prev) => pruneSelectedContactIds(prev, inviteCandidatesById));
  }, [inviteCandidatesById]);

  const filteredInviteCandidates = useMemo(
    () =>
      filterPortalInviteCandidates(inviteCandidates, {
        search: inviteSearch,
        mode: inviteFilterMode,
      }),
    [inviteCandidates, inviteSearch, inviteFilterMode]
  );

  const selectedContactSet = useMemo(
    () => new Set(selectedContactIds),
    [selectedContactIds]
  );

  const handleToggleCandidate = useCallback(
    (contactId: string) => {
      setSelectedContactIds((prev) => {
        const { selectedIds, error: toggleErr } = toggleContactInviteSelection(
          prev,
          contactId,
          inviteCandidatesById
        );
        setSelectionError(toggleErr);
        return selectedIds;
      });
    },
    [inviteCandidatesById]
  );

  const handleSelectAllFilteredReady = useCallback(() => {
    setSelectedContactIds((prev) => {
      let current = [...prev];
      let firstWarn: string | null = null;
      for (const candidate of filteredInviteCandidates) {
        if (!candidate.isSelectable || current.includes(candidate.contactId)) {
          continue;
        }
        const res = toggleContactInviteSelection(current, candidate.contactId, inviteCandidatesById);
        if (res.error) {
          if (!firstWarn) firstWarn = res.error;
        } else {
          current = res.selectedIds;
        }
      }
      setSelectionError(firstWarn);
      return current;
    });
  }, [filteredInviteCandidates, inviteCandidatesById]);

  // Handle Invite Submit (supports single and multiple selected contacts cleanly)
  const handleInviteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!permissions.canInvite) {
      showToast("You do not have permission to invite customer portal users.", "error");
      return;
    }

    if (selectedContactIds.length === 0) {
      setSelectionError("Please select at least one eligible contact to invite.");
      showToast("Please select at least one customer contact to invite.", "error");
      return;
    }

    setInviting(true);
    setSelectionError(null);
    const succeeded: Array<{ candidate: PortalInviteCandidate; response: PortalInviteResponse }> = [];
    const failed: Array<{ candidate: PortalInviteCandidate; error: string }> = [];

    try {
      for (const contactId of selectedContactIds) {
        const candidate = inviteCandidatesById.get(contactId);
        if (!candidate || !candidate.isSelectable) continue;
        try {
          const result =
            candidate.actionKind === "resend" && candidate.portalUserId
              ? await resendCustomerPortalInvitation(candidate.portalUserId)
              : await inviteCustomerContact(candidate.contactId, {
                  createAccountIfMissing: !candidate.contact.account_id,
                });
          succeeded.push({ candidate, response: result });
        } catch (err: any) {
          const msg =
            err?.response?.data?.detail ||
            err?.message ||
            "Failed to send portal invitation.";
          failed.push({ candidate, error: msg });
        }
      }

      if (succeeded.length > 0 && failed.length === 0) {
        setInviteSummary({ succeeded, failed: [] });
        setSelectedContactIds([]);
        const firstSuccess = succeeded[0];
        showToast(
          succeeded.length === 1 && firstSuccess
            ? `Invitation successfully sent to ${firstSuccess.response.email}!`
            : `Successfully sent ${succeeded.length} portal invitations!`,
          "success"
        );
      } else if (succeeded.length > 0 && failed.length > 0) {
        setInviteSummary({ succeeded, failed });
        setSelectedContactIds(failed.map((f) => f.candidate.contactId));
        showToast(
          `Sent ${succeeded.length} invitation(s); ${failed.length} failed.`,
          "error"
        );
      } else if (failed.length > 0) {
        setSelectionError(
          failed.map((f) => `${f.candidate.fullName}: ${f.error}`).join(" | ")
        );
        showToast(failed[0]?.error || "Failed to send portal invitation.", "error");
      }

      await handleRefreshAll();
    } finally {
      setInviting(false);
    }
  };

  // Execute Action (Resend, Revoke, Suspend or Reactivate) with backend confirmation
  const handleConfirmAction = async () => {
    if (!confirmAction) return;
    const { type, user } = confirmAction;

    if (type === "resend") {
      if (!permissions.canInvite) {
        showToast("You do not have permission to resend invitations.", "error");
        setConfirmAction(null);
        return;
      }
      setStatusUpdatingId(user.portal_user_id);
      try {
        const result = await resendCustomerPortalInvitation(user.portal_user_id);
        const expiryStr = result.invitation_expires_at
          ? new Date(result.invitation_expires_at).toLocaleString()
          : "7 days";
        showToast(
          `Invitation successfully resent to ${result.email}! Valid until ${expiryStr}.`,
          "success"
        );
        setConfirmAction(null);
        await fetchPortalUsers();
      } catch (err: any) {
        const status = err?.response?.status;
        let msg = err?.response?.data?.detail;
        if (status === 403) {
          msg = msg || "Permission denied. You require customer_portal.invite permission.";
        } else if (status === 404) {
          msg = msg || "Portal user or linked contact not found.";
        } else if (status === 409) {
          msg = msg || "This portal account is already active.";
        } else if (status === 502) {
          msg = msg || "Invitation could not be resent. Check the email service and try again.";
        } else {
          msg = msg || "Failed to resend portal invitation.";
        }
        showToast(msg, "error");
      } finally {
        setStatusUpdatingId(null);
      }
      return;
    }

    if (type === "revoke") {
      if (!permissions.canManage) {
        showToast("You do not have permission to revoke portal invitations.", "error");
        setConfirmAction(null);
        return;
      }
      setStatusUpdatingId(user.portal_user_id);
      try {
        const result = await revokeCustomerPortalInvitation(user.portal_user_id);
        showToast(
          result.message || `Pending invitation revoked for ${user.contact_name}. Status is now ${result.status}.`,
          "success"
        );
        setConfirmAction(null);
        await fetchPortalUsers();
      } catch (err: any) {
        showToast(err?.response?.data?.detail || "Failed to revoke invitation.", "error");
      } finally {
        setStatusUpdatingId(null);
      }
      return;
    }

    // Suspend or Reactivate (Active or Suspended users only)
    if (!permissions.canManage) {
      showToast("You do not have permission to change portal user status.", "error");
      setConfirmAction(null);
      return;
    }

    if (user.status === "Invited") {
      showToast(
        "This user is still in 'Invited' status. Please use Resend Invitation or Revoke Invitation.",
        "error"
      );
      setConfirmAction(null);
      return;
    }

    const targetStatus = type === "suspend" ? "Suspended" : "Active";
    setStatusUpdatingId(user.portal_user_id);

    try {
      await updateCustomerPortalUserStatus(user.portal_user_id, targetStatus);
      showToast(
        targetStatus === "Suspended"
          ? `Portal access suspended for ${user.contact_name}. Active sessions have been revoked.`
          : `Portal access reactivated successfully for ${user.contact_name}.`,
        "success"
      );
      setConfirmAction(null);
      await fetchPortalUsers();
    } catch (err: any) {
      showToast(err?.response?.data?.detail || `Failed to ${type} user access.`, "error");
    } finally {
      setStatusUpdatingId(null);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "Active":
        return <span className="portal-status-badge portal-status-active">Active</span>;
      case "Invited":
        return <span className="portal-status-badge portal-status-invited">Invited</span>;
      case "Suspended":
        return <span className="portal-status-badge portal-status-suspended">Suspended</span>;
      default:
        return <span className="portal-status-badge">{status}</span>;
    }
  };

  return (
    <div className="portal-admin-container">
      {/* Toast Notification */}
      {toast && (
        <div className={`support-alert ${toast.type}`} role="alert">
          {toast.type === "success" ? <CheckCircleIcon size={18} /> : <AlertCircleIcon size={18} />}
          <span>{toast.message}</span>
        </div>
      )}

      {/* Header */}
      <div className="portal-admin-header">
        <div className="portal-admin-title">
          <UsersIcon size={28} color="#2563eb" />
          <div>
            <h1>Customer Portal Users</h1>
            <div className="portal-admin-subtitle">
              Manage client portal accounts, track invitations, and configure access permissions
            </div>
          </div>
        </div>
        <div className="support-header-actions">
          <button
            className="btn-secondary"
            onClick={handleRefreshAll}
            disabled={loading || contactsLoading}
            title="Refresh portal users and CRM contacts"
          >
            <RefreshIcon size={16} className={loading || contactsLoading ? "animate-spin" : ""} />
            <span>Refresh</span>
          </button>
          <button
            className="btn-primary"
            disabled={!permissions.canInvite}
            title={!permissions.canInvite ? "Requires customer_portal.invite permission" : undefined}
            onClick={handleOpenInviteModal}
          >
            <UserPlusIcon size={16} />
            <span>Invite Customer Contact</span>
          </button>
        </div>
      </div>

      {/* KPI Stats (Dynamically derived from actual API responses) */}
      <div className="portal-kpis">
        <div className="portal-kpi-card">
          <div className="portal-kpi-icon blue">
            <UsersIcon size={24} />
          </div>
          <div className="portal-kpi-content">
            <span className="portal-kpi-label">Total Portal Accounts</span>
            <span className="portal-kpi-value">{kpis.total}</span>
          </div>
        </div>
        <div className="portal-kpi-card">
          <div className="portal-kpi-icon emerald">
            <UserCheckIcon size={24} />
          </div>
          <div className="portal-kpi-content">
            <span className="portal-kpi-label">Active Users</span>
            <span className="portal-kpi-value">{kpis.active}</span>
          </div>
        </div>
        <div className="portal-kpi-card">
          <div className="portal-kpi-icon amber">
            <ClockIcon size={24} />
          </div>
          <div className="portal-kpi-content">
            <span className="portal-kpi-label">Pending Activation</span>
            <span className="portal-kpi-value">{kpis.invited}</span>
          </div>
        </div>
        <div className="portal-kpi-card">
          <div className="portal-kpi-icon rose">
            <ShieldAlertIcon size={24} />
          </div>
          <div className="portal-kpi-content">
            <span className="portal-kpi-label">Suspended</span>
            <span className="portal-kpi-value">{kpis.suspended}</span>
          </div>
        </div>
      </div>

      {/* Search and Filters Toolbar (Clean Flexbox Layout, No Overlap) */}
      <div className="portal-users-toolbar">
        <div className="portal-search-wrapper">
          <SearchIcon size={16} className="portal-search-icon" />
          <input
            type="text"
            placeholder="Search by contact, account, or email..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        <select
          className="portal-status-select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by portal status"
        >
          <option value="">All Statuses</option>
          <option value="Active">Active</option>
          <option value="Invited">Invited</option>
          <option value="Suspended">Suspended</option>
        </select>
        {(searchTerm || statusFilter) && (
          <button
            type="button"
            className="btn-secondary portal-clear-btn"
            onClick={() => {
              setSearchTerm("");
              setStatusFilter("");
            }}
          >
            Clear Filters
          </button>
        )}
      </div>

      {/* Portal Users Table */}
      <div className="portal-table-container">
        {loading ? (
          <div style={{ padding: "40px", textAlign: "center", color: "#64748b" }}>
            <RefreshIcon size={24} className="animate-spin" style={{ margin: "0 auto 12px" }} />
            <div>Loading customer portal accounts...</div>
          </div>
        ) : error ? (
          <div style={{ padding: "32px", textAlign: "center" }}>
            <div className="support-alert error" style={{ maxWidth: 500, margin: "0 auto 16px" }}>
              <AlertCircleIcon size={18} />
              <span>{error}</span>
            </div>
            <button className="btn-secondary" onClick={fetchPortalUsers}>
              Retry Loading
            </button>
          </div>
        ) : filteredUsers.length === 0 ? (
          <div className="empty-state">
            <UsersIcon size={48} style={{ opacity: 0.3, margin: "0 auto 12px" }} />
            <h3>No Customer Portal Users Found</h3>
            <p>
              {searchTerm || statusFilter
                ? "No portal accounts match your search filter."
                : "No customer portal users have been invited yet. Click 'Invite Customer Contact' above to send the first invitation."}
            </p>
          </div>
        ) : (
          <table className="portal-table">
            <thead>
              <tr>
                <th>Customer Contact</th>
                <th>Company / Account</th>
                <th>Portal Email</th>
                <th>Status</th>
                <th>Created</th>
                <th>Activated</th>
                <th>Last Login</th>
                <th style={{ textAlign: "right" }}>Access Control</th>
              </tr>
            </thead>
            <tbody>
              {filteredUsers.map((user) => {
                const isUpdating = statusUpdatingId === user.portal_user_id;

                return (
                  <tr key={user.portal_user_id}>
                    <td>
                      <div className="portal-contact-name">
                        {user.contact_name}
                      </div>
                    </td>
                    <td>
                      <div className="portal-account-name" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <BuildingIcon size={14} color="#64748b" />
                        <span>{user.account_name}</span>
                      </div>
                    </td>
                    <td>
                      <div className="portal-user-email" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <MailIcon size={14} color="#64748b" />
                        <span>{user.email}</span>
                      </div>
                    </td>
                    <td>{getStatusBadge(user.status)}</td>
                    <td className="portal-date-cell">
                      {user.created_at ? new Date(user.created_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="portal-date-cell">
                      {user.activated_at ? new Date(user.activated_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="portal-date-cell">
                      {user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "Never"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <div style={{ display: "inline-flex", gap: "8px", justifyContent: "flex-end", alignItems: "center" }}>
                        {user.status === "Invited" ? (
                          <>
                            {permissions.canInvite && (
                              <button
                                type="button"
                                className="btn-action-resend"
                                disabled={isUpdating}
                                title="Resend invitation email with refreshed expiration"
                                onClick={() => setConfirmAction({ type: "resend", user })}
                              >
                                <MailIcon size={14} />
                                <span>{isUpdating ? "Resending..." : "Resend Invite"}</span>
                              </button>
                            )}
                            {permissions.canManage && (
                              <button
                                type="button"
                                className="btn-action-revoke"
                                disabled={isUpdating}
                                title="Revoke pending invitation and suspend access"
                                onClick={() => setConfirmAction({ type: "revoke", user })}
                              >
                                <ShieldAlertIcon size={14} />
                                <span>{isUpdating ? "Revoking..." : "Revoke"}</span>
                              </button>
                            )}
                            {!permissions.canInvite && !permissions.canManage && (
                              <span
                                className="portal-pending-label"
                                title="Contact has not activated account yet. Must activate via invitation email."
                              >
                                Pending Activation
                              </span>
                            )}
                          </>
                        ) : user.status === "Suspended" ? (
                          <button
                            type="button"
                            className="btn-action-reactivate"
                            disabled={isUpdating || !permissions.canManage}
                            title={
                              !permissions.canManage
                                ? "Requires customer_portal.manage permission"
                                : "Reactivate user account"
                            }
                            onClick={() => setConfirmAction({ type: "reactivate", user })}
                          >
                            <ShieldCheckIcon size={14} />
                            <span>{isUpdating ? "Updating..." : "Reactivate Access"}</span>
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn-action-suspend"
                            disabled={isUpdating || !permissions.canManage}
                            title={
                              !permissions.canManage
                                ? "Requires customer_portal.manage permission"
                                : "Suspend user and revoke active sessions"
                            }
                            onClick={() => setConfirmAction({ type: "suspend", user })}
                          >
                            <ShieldAlertIcon size={14} />
                            <span>{isUpdating ? "Updating..." : "Suspend Access"}</span>
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* CONFIRM ACTION MODAL */}
      {confirmAction && (
        <div className="modal-overlay" onClick={() => !statusUpdatingId && setConfirmAction(null)}>
          <div className="modal-content" style={{ maxWidth: 500 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>
                {confirmAction.type === "resend"
                  ? "Resend Portal Invitation"
                  : confirmAction.type === "revoke"
                  ? "Revoke Pending Invitation"
                  : confirmAction.type === "suspend"
                  ? "Suspend Customer Portal Access"
                  : "Reactivate Customer Portal Access"}
              </h2>
              <button
                type="button"
                className="modal-close-btn"
                disabled={Boolean(statusUpdatingId)}
                onClick={() => setConfirmAction(null)}
              >
                <XIcon size={20} />
              </button>
            </div>

            <div className="modal-body">
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 14,
                  padding: "16px",
                  borderRadius: "8px",
                  background:
                    confirmAction.type === "resend"
                      ? "rgba(37, 99, 235, 0.1)"
                      : confirmAction.type === "revoke"
                      ? "rgba(217, 119, 6, 0.1)"
                      : confirmAction.type === "suspend"
                      ? "rgba(239, 68, 68, 0.1)"
                      : "rgba(16, 185, 129, 0.1)",
                  border:
                    confirmAction.type === "resend"
                      ? "1px solid rgba(37, 99, 235, 0.25)"
                      : confirmAction.type === "revoke"
                      ? "1px solid rgba(217, 119, 6, 0.25)"
                      : confirmAction.type === "suspend"
                      ? "1px solid rgba(239, 68, 68, 0.25)"
                      : "1px solid rgba(16, 185, 129, 0.25)",
                  marginBottom: 16,
                }}
              >
                {confirmAction.type === "resend" ? (
                  <MailIcon size={24} color="#2563eb" style={{ flexShrink: 0, marginTop: 2 }} />
                ) : confirmAction.type === "revoke" ? (
                  <ShieldAlertIcon size={24} color="#d97706" style={{ flexShrink: 0, marginTop: 2 }} />
                ) : confirmAction.type === "suspend" ? (
                  <ShieldAlertIcon size={24} color="#ef4444" style={{ flexShrink: 0, marginTop: 2 }} />
                ) : (
                  <ShieldCheckIcon size={24} color="#10b981" style={{ flexShrink: 0, marginTop: 2 }} />
                )}
                <div style={{ fontSize: "0.875rem", lineHeight: 1.5 }}>
                  <p style={{ margin: "0 0 6px 0", fontWeight: 600 }}>
                    {confirmAction.type === "resend"
                      ? `Resend invitation email to ${confirmAction.user.contact_name}?`
                      : confirmAction.type === "revoke"
                      ? `Revoke pending invitation for ${confirmAction.user.contact_name}?`
                      : confirmAction.type === "suspend"
                      ? `Are you sure you want to suspend portal access for ${confirmAction.user.contact_name}?`
                      : `Are you sure you want to reactivate portal access for ${confirmAction.user.contact_name}?`}
                  </p>
                  <p style={{ margin: 0, color: "#64748b" }}>
                    {confirmAction.type === "resend"
                      ? `A new activation email with a refreshed expiration window will be delivered to ${confirmAction.user.email}. Previous links will be superseded.`
                      : confirmAction.type === "revoke"
                      ? "Revoking this invitation immediately invalidates any pending activation links and sets the portal account status to Suspended. The user will not be able to activate until re-invited. (This does not delete the user record)."
                      : confirmAction.type === "suspend"
                      ? "Suspending access will immediately revoke all active portal sessions and prevent this contact from logging in until reactivated."
                      : "Reactivating access will restore this contact's ability to log in with their existing credentials."}
                  </p>
                </div>
              </div>

              <div
                style={{
                  background: "var(--bg-secondary, rgba(0,0,0,0.03))",
                  padding: "12px 14px",
                  borderRadius: "8px",
                  fontSize: "0.8125rem",
                  display: "flex",
                  flexDirection: "column",
                  gap: "6px",
                }}
              >
                <div>
                  <strong>Customer Contact:</strong> {confirmAction.user.contact_name}
                </div>
                <div>
                  <strong>Portal Email:</strong> {confirmAction.user.email}
                </div>
                <div>
                  <strong>Company:</strong> {confirmAction.user.account_name}
                </div>
                <div>
                  <strong>Current Status:</strong>{" "}
                  <span style={{ fontWeight: 600 }}>{confirmAction.user.status}</span>
                </div>
              </div>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                disabled={Boolean(statusUpdatingId)}
                onClick={() => setConfirmAction(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                style={{
                  padding: "8px 16px",
                  borderRadius: "8px",
                  fontWeight: 600,
                  fontSize: "0.875rem",
                  cursor: statusUpdatingId ? "not-allowed" : "pointer",
                  border: "none",
                  color: "#ffffff",
                  background:
                    confirmAction.type === "resend"
                      ? "#2563eb"
                      : confirmAction.type === "revoke"
                      ? "#d97706"
                      : confirmAction.type === "suspend"
                      ? "#dc2626"
                      : "#16a34a",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 8,
                }}
                disabled={Boolean(statusUpdatingId)}
                onClick={handleConfirmAction}
              >
                {statusUpdatingId ? (
                  <>
                    <RefreshIcon size={16} className="animate-spin" />
                    <span>
                      {confirmAction.type === "resend"
                        ? "Resending..."
                        : confirmAction.type === "revoke"
                        ? "Revoking..."
                        : confirmAction.type === "suspend"
                        ? "Suspending..."
                        : "Reactivating..."}
                    </span>
                  </>
                ) : confirmAction.type === "resend" ? (
                  <>
                    <MailIcon size={16} />
                    <span>Resend Invitation</span>
                  </>
                ) : confirmAction.type === "revoke" ? (
                  <>
                    <ShieldAlertIcon size={16} />
                    <span>Revoke Invitation</span>
                  </>
                ) : confirmAction.type === "suspend" ? (
                  <>
                    <ShieldAlertIcon size={16} />
                    <span>Suspend Access</span>
                  </>
                ) : (
                  <>
                    <ShieldCheckIcon size={16} />
                    <span>Reactivate Access</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* INVITE CUSTOMER CONTACT MODAL */}
      {isInviteOpen && (
        <div className="modal-overlay" onClick={() => !inviting && setIsInviteOpen(false)}>
          <div className="modal-content" style={{ maxWidth: 640 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Invite Customer to Client Portal</h2>
              <button
                type="button"
                className="modal-close-btn"
                disabled={inviting}
                onClick={() => setIsInviteOpen(false)}
              >
                <XIcon size={20} />
              </button>
            </div>

            {inviteSummary ? (
              <div className="modal-body">
                <div className="support-alert success">
                  <CheckCircleIcon size={20} />
                  <div>
                    <strong>
                      {inviteSummary.succeeded.length === 1
                        ? "Invitation Successfully Created!"
                        : `${inviteSummary.succeeded.length} Invitations Successfully Created!`}
                    </strong>
                    <div style={{ marginTop: 4 }}>
                      {inviteSummary.succeeded.length === 1 && inviteSummary.succeeded[0]
                        ? `An activation email has been sent to ${inviteSummary.succeeded[0].response.email}.`
                        : "Activation links have been sent to each selected contact's email address."}
                    </div>
                  </div>
                </div>

                {inviteSummary.failed.length > 0 && (
                  <div className="support-alert error">
                    <AlertCircleIcon size={18} />
                    <div>
                      <strong>{inviteSummary.failed.length} contact(s) could not be invited:</strong>
                      <div style={{ marginTop: 4, fontSize: "0.8125rem" }}>
                        {inviteSummary.failed.map((item) => (
                          <div key={item.candidate.contactId}>
                            {item.candidate.fullName} ({item.candidate.email}): {item.error}
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                <div style={{ display: "flex", flexDirection: "column", gap: 10, maxHeight: 280, overflowY: "auto", marginBottom: 16 }}>
                  {inviteSummary.succeeded.map(({ candidate, response }) => (
                    <div key={response.contact_id} className="portal-confirmation-box">
                      <div>
                        <strong>Contact:</strong> {candidate.fullName} ({response.email})
                      </div>
                      <div>
                        <strong>Contact ID:</strong>{" "}
                        <span style={{ fontFamily: "monospace" }}>{response.contact_id}</span>
                      </div>
                      <div>
                        <strong>Account ID:</strong>{" "}
                        <span style={{ fontFamily: "monospace" }}>{response.account_id}</span>
                      </div>
                      <div>
                        <strong>Portal User ID:</strong>{" "}
                        <span style={{ fontFamily: "monospace" }}>{response.portal_user_id}</span>
                      </div>
                      <div>
                        <strong>Status:</strong> {response.status} ·{" "}
                        <strong>Expires:</strong>{" "}
                        {new Date(response.invitation_expires_at).toLocaleString()}
                      </div>
                    </div>
                  ))}
                </div>

                <p style={{ fontSize: "0.875rem", color: "#64748b", margin: 0 }}>
                  Each client can activate their portal account by clicking the secure link in their
                  invitation email and setting their own password.
                </p>

                <div className="modal-footer" style={{ padding: "16px 0 0 0" }}>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => {
                      setIsInviteOpen(false);
                      setInviteSummary(null);
                    }}
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleInviteSubmit}>
                <div className="modal-body">
                  <p style={{ fontSize: "0.875rem", color: "#64748b", marginTop: 0, marginBottom: 14 }}>
                    Select one or more CRM contacts to invite to the Customer Portal. Contacts without a linked CRM Account automatically receive an isolated individual Account.
                  </p>

                  <div className="portal-invite-controls">
                    <div className="portal-search-wrapper">
                      <SearchIcon size={15} className="portal-search-icon" />
                      <input
                        type="text"
                        placeholder="Search by contact name, email, phone, or account..."
                        value={inviteSearch}
                        onChange={(e) => setInviteSearch(e.target.value)}
                        aria-label="Search contacts to invite"
                      />
                    </div>
                    <select
                      className="portal-invite-filter-select"
                      value={inviteFilterMode}
                      onChange={(e) => setInviteFilterMode(e.target.value as InviteFilterMode)}
                      aria-label="Filter invite contacts"
                    >
                      <option value="all">All Contacts ({inviteCandidates.length})</option>
                      <option value="ready">
                        Eligible ({inviteCandidates.filter((c) => c.isSelectable).length})
                      </option>
                      <option value="invited_or_active">Already Invited / Active</option>
                      <option value="unavailable">Missing / Invalid Email</option>
                    </select>
                  </div>

                  <div className="portal-invite-selection-bar">
                    <span>
                      <strong>{selectedContactIds.length}</strong> contact(s) selected
                      {inviteSearch || inviteFilterMode !== "all"
                        ? ` · Showing ${filteredInviteCandidates.length} of ${inviteCandidates.length}`
                        : ""}
                    </span>
                    <div style={{ display: "inline-flex", gap: 12, alignItems: "center" }}>
                      <button
                        type="button"
                        onClick={handleSelectAllFilteredReady}
                        disabled={contactsLoading || inviting}
                        style={{
                          background: "none",
                          border: "none",
                          color: "#3b82f6",
                          cursor: contactsLoading || inviting ? "not-allowed" : "pointer",
                          fontSize: "0.78rem",
                          padding: 0,
                          fontWeight: 600,
                        }}
                      >
                        Select Eligible
                      </button>
                      {selectedContactIds.length > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedContactIds([]);
                            setSelectionError(null);
                          }}
                          disabled={inviting}
                          style={{
                            background: "none",
                            border: "none",
                            color: "#64748b",
                            cursor: inviting ? "not-allowed" : "pointer",
                            fontSize: "0.78rem",
                            padding: 0,
                          }}
                        >
                          Clear
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={loadContacts}
                        disabled={contactsLoading || inviting}
                        style={{
                          background: "none",
                          border: "none",
                          color: "#3b82f6",
                          cursor: contactsLoading || inviting ? "not-allowed" : "pointer",
                          fontSize: "0.78rem",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 4,
                          padding: 0,
                        }}
                        title="Reload CRM contacts"
                      >
                        <RefreshIcon size={12} className={contactsLoading ? "animate-spin" : ""} />
                        <span>{contactsLoading ? "Refreshing..." : "Reload Contacts"}</span>
                      </button>
                    </div>
                  </div>

                  {contactsLoading && inviteCandidates.length === 0 ? (
                    <div style={{ padding: "28px 16px", textAlign: "center", color: "#64748b" }}>
                      <RefreshIcon size={20} className="animate-spin" style={{ margin: "0 auto 8px" }} />
                      <div style={{ fontSize: "0.875rem" }}>Loading CRM contacts...</div>
                    </div>
                  ) : filteredInviteCandidates.length === 0 ? (
                    <div className="support-alert info" style={{ marginTop: 8 }}>
                      <span>
                        {contacts.length === 0
                          ? "No CRM contacts found in this workspace yet."
                          : "No contacts match your current search or filter."}
                      </span>
                    </div>
                  ) : (
                    <div className="portal-invite-list" role="group" aria-label="Customer contacts">
                      {filteredInviteCandidates.map((candidate) => {
                        const isSelected = selectedContactSet.has(candidate.contactId);
                        const pillTone =
                          candidate.status === "Active"
                            ? "active"
                            : candidate.status === "Invited"
                            ? "invited"
                            : candidate.isSelectable
                            ? "ready"
                            : "warn";

                        return (
                          <label
                            key={candidate.contactId}
                            className={`portal-invite-option ${isSelected ? "selected" : ""} ${
                              !candidate.isSelectable ? "disabled" : ""
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={isSelected}
                              disabled={!candidate.isSelectable || inviting}
                              onChange={() => handleToggleCandidate(candidate.contactId)}
                            />
                            <div className="portal-invite-option-body">
                              <div className="portal-invite-option-top">
                                <span className="portal-invite-option-name">{candidate.fullName}</span>
                                <span className={`portal-invite-status-pill ${pillTone}`}>
                                  {candidate.statusLabel}
                                </span>
                              </div>
                              <div className="portal-invite-option-meta">
                                <span>{candidate.email || "No email address"}</span>
                                {candidate.phone && <span>{candidate.phone}</span>}
                                <span>
                                  {candidate.accountName
                                    ? `Account: ${candidate.accountName}`
                                    : candidate.needsAccountCreation
                                    ? "Account: Individual Account (created on invite)"
                                    : `Account ID: ${candidate.accountId}`}
                                </span>
                                {candidate.companyName && candidate.companyName !== candidate.accountName && (
                                  <span>Company: {candidate.companyName}</span>
                                )}
                              </div>
                              {!candidate.isSelectable && candidate.disabledReason && (
                                <div className="portal-invite-option-note">
                                  {candidate.disabledReason}
                                </div>
                              )}
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  )}

                  {selectionError && (
                    <div className="support-alert error" role="alert" style={{ marginTop: 12, marginBottom: 0 }}>
                      <AlertCircleIcon size={16} />
                      <span>{selectionError}</span>
                    </div>
                  )}

                  {contactsError && (
                    <div className="support-alert error" style={{ marginTop: 12, marginBottom: 0 }}>
                      <span>{contactsError}</span>
                      <button
                        type="button"
                        onClick={loadContacts}
                        style={{
                          marginLeft: 8,
                          background: "none",
                          border: "none",
                          color: "inherit",
                          textDecoration: "underline",
                          cursor: "pointer",
                          fontWeight: 600,
                        }}
                      >
                        Retry
                      </button>
                    </div>
                  )}
                </div>

                <div className="modal-footer">
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setIsInviteOpen(false)}
                    disabled={inviting}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="btn-primary"
                    disabled={inviting || selectedContactIds.length === 0 || !permissions.canInvite}
                    title={!permissions.canInvite ? "Requires customer_portal.invite permission" : undefined}
                  >
                    {inviting
                      ? "Sending Invitation(s)..."
                      : selectedContactIds.length > 1
                      ? `Send Invitations (${selectedContactIds.length})`
                      : "Send Invitation"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
