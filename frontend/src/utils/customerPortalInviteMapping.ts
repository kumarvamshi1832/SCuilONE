import type { Account } from "../types/account";
import type { Contact, ContactRelationship } from "../types/contact";
import type { CustomerPortalUserRow } from "../types/customerPortal";

export type InviteCandidateStatus =
  | "Active"
  | "Invited"
  | "Invitation Expired"
  | "Invitation Failed"
  | "Suspended"
  | "Missing Email"
  | "Invalid Email"
  | "Duplicate Email"
  | "Ready";

export type InviteCandidateAction = "invite" | "resend" | "none";

export type InviteFilterMode = "all" | "ready" | "invited_or_active" | "unavailable";

export interface PortalInviteCandidate {
  contactId: string;
  contact: Contact;
  fullName: string;
  email: string;
  normalizedEmail: string;
  phone: string | null;
  companyName: string | null;
  accountId: string | null;
  accountName: string | null;
  needsAccountCreation: boolean;
  portalUserId: string | null;
  status: InviteCandidateStatus;
  statusLabel: string;
  actionKind: InviteCandidateAction;
  isSelectable: boolean;
  disabledReason: string | null;
}

export function normalizeContactEmail(email?: string | null): string {
  return (email || "").trim().toLowerCase();
}

export function isValidInviteEmail(email?: string | null): boolean {
  const normalized = normalizeContactEmail(email);
  if (!normalized || normalized.includes(" ")) return false;
  const parts = normalized.split("@");
  if (parts.length !== 2) return false;
  const [local, domain] = parts;
  if (!local || !domain || !domain.includes(".") || domain.startsWith(".") || domain.endsWith(".")) {
    return false;
  }
  return true;
}

export function buildPortalInviteCandidates(params: {
  contacts: Contact[];
  accounts: Account[];
  portalUsers: CustomerPortalUserRow[];
  relationships?: Record<string, ContactRelationship>;
}): PortalInviteCandidate[] {
  const { contacts, accounts, portalUsers, relationships = {} } = params;

  const accountsById = new Map<string, Account>();
  for (const acc of accounts) {
    if (acc?.id) {
      accountsById.set(acc.id, acc);
    }
  }

  const portalUsersByContactId = new Map<string, CustomerPortalUserRow>();
  const portalEmailOwnerByEmail = new Map<string, string>();
  for (const pu of portalUsers) {
    if (!pu?.contact_id) continue;
    portalUsersByContactId.set(pu.contact_id, pu);
    const normEmail = normalizeContactEmail(pu.email);
    if (normEmail && !portalEmailOwnerByEmail.has(normEmail)) {
      portalEmailOwnerByEmail.set(normEmail, pu.contact_id);
    }
  }

  const seenContactIds = new Set<string>();
  const candidates: PortalInviteCandidate[] = [];

  for (const contact of contacts) {
    if (!contact?.id || seenContactIds.has(contact.id)) {
      continue;
    }
    seenContactIds.add(contact.id);

    const portalUser = portalUsersByContactId.get(contact.id) || null;
    const rel = relationships[contact.id];

    const trimmedEmail = (contact.email || "").trim() || (portalUser?.email || "").trim();
    const normalizedEmail = trimmedEmail.toLowerCase();
    const fullName =
      (contact.full_name || "").trim() ||
      trimmedEmail ||
      "Unnamed Contact";
    const phone = (contact.phone || "").trim() || null;
    const companyName = (contact.company || "").trim() || null;

    const effectiveAccountId = contact.account_id || portalUser?.account_id || null;
    const linkedAccount = effectiveAccountId ? accountsById.get(effectiveAccountId) : undefined;
    const accountName =
      linkedAccount?.name ||
      (effectiveAccountId && portalUser?.account_id === effectiveAccountId
        ? portalUser.account_name
        : null) ||
      null;
    const needsAccountCreation = !contact.account_id;

    const rawPortalStatus = (portalUser?.status || "").trim();
    const rawRelStatus = (rel?.portal_status || "").trim();

    let status: InviteCandidateStatus = "Ready";
    let statusLabel = "Ready to Invite";
    let actionKind: InviteCandidateAction = "invite";
    let isSelectable = true;
    let disabledReason: string | null = null;

    if (rawPortalStatus === "Active" || rawRelStatus === "Registered") {
      status = "Active";
      statusLabel = "Active Portal User";
      actionKind = "none";
      isSelectable = false;
      disabledReason = "This contact already has an active Customer Portal account.";
    } else if (rawRelStatus === "Invitation Failed") {
      status = "Invitation Failed";
      statusLabel = "Invitation Failed (Retry)";
      actionKind = portalUser?.portal_user_id ? "resend" : "invite";
      isSelectable = true;
    } else if (rawRelStatus === "Invitation Expired") {
      status = "Invitation Expired";
      statusLabel = "Invitation Expired (Resend)";
      actionKind = portalUser?.portal_user_id ? "resend" : "invite";
      isSelectable = true;
    } else if (
      rawPortalStatus === "Invited" ||
      rawRelStatus === "Invitation Sent" ||
      rawRelStatus === "Invitation Pending"
    ) {
      status = "Invited";
      statusLabel = "Already Invited";
      actionKind = "none";
      isSelectable = false;
      disabledReason = "Already invited. Use Resend Invite or Revoke from the table below.";
    } else if (rawPortalStatus === "Suspended" || rawRelStatus === "Suspended") {
      status = "Suspended";
      statusLabel = "Suspended (Re-invite)";
      actionKind = "invite";
      isSelectable = true;
    }

    if (isSelectable) {
      if (!trimmedEmail) {
        status = "Missing Email";
        statusLabel = "Email Required";
        actionKind = "none";
        isSelectable = false;
        disabledReason = "Add a valid email address to this contact before sending an invitation.";
      } else if (!isValidInviteEmail(trimmedEmail)) {
        status = "Invalid Email";
        statusLabel = "Invalid Email";
        actionKind = "none";
        isSelectable = false;
        disabledReason = "This contact's email format is invalid.";
      } else {
        const ownerContactId = portalEmailOwnerByEmail.get(normalizedEmail);
        if (ownerContactId && ownerContactId !== contact.id) {
          status = "Duplicate Email";
          statusLabel = "Email Linked Elsewhere";
          actionKind = "none";
          isSelectable = false;
          disabledReason = "This email address is already used by another portal contact in this tenant.";
        }
      }
    }

    candidates.push({
      contactId: contact.id,
      contact,
      fullName,
      email: trimmedEmail,
      normalizedEmail,
      phone,
      companyName,
      accountId: effectiveAccountId,
      accountName,
      needsAccountCreation,
      portalUserId: portalUser?.portal_user_id || rel?.portal_user_id || null,
      status,
      statusLabel,
      actionKind,
      isSelectable,
      disabledReason,
    });
  }

  return candidates;
}

export function filterPortalInviteCandidates(
  candidates: PortalInviteCandidate[],
  options: { search?: string; mode?: InviteFilterMode }
): PortalInviteCandidate[] {
  const query = (options.search || "").trim().toLowerCase();
  const mode = options.mode || "all";

  return candidates.filter((item) => {
    if (mode === "ready" && !item.isSelectable) {
      return false;
    }
    if (
      mode === "invited_or_active" &&
      !["Active", "Invited", "Invitation Expired", "Invitation Failed", "Suspended"].includes(item.status)
    ) {
      return false;
    }
    if (
      mode === "unavailable" &&
      !["Missing Email", "Invalid Email", "Duplicate Email"].includes(item.status)
    ) {
      return false;
    }

    if (!query) return true;
    return (
      item.fullName.toLowerCase().includes(query) ||
      item.email.toLowerCase().includes(query) ||
      (item.phone || "").toLowerCase().includes(query) ||
      (item.companyName || "").toLowerCase().includes(query) ||
      (item.accountName || "").toLowerCase().includes(query) ||
      item.contactId.toLowerCase().includes(query)
    );
  });
}

export function toggleContactInviteSelection(
  currentSelectedIds: string[],
  contactId: string,
  candidatesById: Map<string, PortalInviteCandidate>
): { selectedIds: string[]; error: string | null } {
  const candidate = candidatesById.get(contactId);
  if (!candidate || !candidate.isSelectable) {
    return {
      selectedIds: currentSelectedIds,
      error: candidate?.disabledReason || "Selected contact is not eligible for invitation.",
    };
  }

  const nextSet = new Set(currentSelectedIds);
  if (nextSet.has(contactId)) {
    nextSet.delete(contactId);
    return { selectedIds: Array.from(nextSet), error: null };
  }

  // Prevent selecting two contacts sharing the exact same email in the same tenant batch.
  if (candidate.normalizedEmail) {
    for (const existingId of nextSet) {
      const existing = candidatesById.get(existingId);
      if (existing && existing.normalizedEmail === candidate.normalizedEmail) {
        return {
          selectedIds: currentSelectedIds,
          error: `${candidate.fullName} shares the same email (${candidate.email}) as already-selected contact ${existing.fullName}.`,
        };
      }
    }
  }

  nextSet.add(contactId);
  return { selectedIds: Array.from(nextSet), error: null };
}

export function pruneSelectedContactIds(
  selectedIds: string[],
  candidatesById: Map<string, PortalInviteCandidate>
): string[] {
  const seenEmails = new Set<string>();
  const kept: string[] = [];
  for (const id of selectedIds) {
    const candidate = candidatesById.get(id);
    if (!candidate || !candidate.isSelectable) continue;
    if (candidate.normalizedEmail) {
      if (seenEmails.has(candidate.normalizedEmail)) continue;
      seenEmails.add(candidate.normalizedEmail);
    }
    kept.push(id);
  }
  return kept;
}
