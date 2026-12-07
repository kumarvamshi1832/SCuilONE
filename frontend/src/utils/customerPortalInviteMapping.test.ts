import type { Account } from "../types/account";
import type { Contact, ContactRelationship } from "../types/contact";
import type { CustomerPortalUserRow } from "../types/customerPortal";
import {
  buildPortalInviteCandidates,
  filterPortalInviteCandidates,
  pruneSelectedContactIds,
  toggleContactInviteSelection,
} from "./customerPortalInviteMapping";

function assert(cond: unknown, message: string): void {
  if (!cond) {
    throw new Error(`Assertion failed: ${message}`);
  }
}

function assertEqual<T>(actual: T, expected: T, message?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed${message ? ` (${message})` : ""}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`
    );
  }
}

function makeContact(overrides: Partial<Contact> & { id: string; full_name: string }): Contact {
  return {
    tenant_id: "tenant-1",
    account_id: null,
    email: null,
    phone: null,
    company: null,
    job_title: null,
    address: null,
    source: null,
    assigned_to: null,
    notes: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

function makeAccount(id: string, name: string): Account {
  return {
    id,
    tenant_id: "tenant-1",
    name,
    email: null,
    phone: null,
    website: null,
    industry: "Real Estate",
    address: null,
    city: null,
    state: null,
    country: null,
    postal_code: null,
    status: "Active",
    source: null,
    assigned_to: null,
    notes: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  };
}

function runTests(): void {
  const accounts = [makeAccount("acc-1", "Acme Developers"), makeAccount("acc-2", "Horizon Homes")];

  const contacts: Contact[] = [
    makeContact({
      id: "contact-no-acc",
      full_name: "Meera Buyer",
      email: "  Meera@Example.com ",
      phone: null,
      company: "Private Client",
      account_id: null,
      source: "Agency Collaboration",
    }),
    makeContact({
      id: "contact-with-acc",
      full_name: "Arjun Sharma",
      email: "arjun@acme.com",
      account_id: "acc-1",
      company: "Wrong Free Text Co",
    }),
    makeContact({
      id: "contact-invited",
      full_name: "Priya Invited",
      email: "priya@acme.com",
      account_id: "acc-1",
    }),
    makeContact({
      id: "contact-active",
      full_name: "Ravi Active",
      email: "ravi@horizon.com",
      account_id: "acc-2",
    }),
    makeContact({
      id: "contact-no-email",
      full_name: "",
      email: null,
      account_id: "acc-1",
    }),
    makeContact({
      id: "contact-dup-email-of-invited",
      full_name: "Priya Duplicate",
      email: "PRIYA@ACME.COM",
      account_id: "acc-2",
    }),
    makeContact({
      id: "contact-batch-dup-1",
      full_name: "Kiran One",
      email: "shared@example.com",
      account_id: "acc-2",
    }),
    makeContact({
      id: "contact-batch-dup-2",
      full_name: "Kiran Two",
      email: "SHARED@example.com",
      account_id: null,
    }),
  ];

  const portalUsers: CustomerPortalUserRow[] = [
    {
      portal_user_id: "pu-invited",
      contact_id: "contact-invited",
      contact_name: "Priya Invited",
      account_id: "acc-1",
      account_name: "Acme Developers",
      email: "priya@acme.com",
      status: "Invited",
      created_at: "2026-12-01T10:00:00Z",
    },
    {
      portal_user_id: "pu-active",
      contact_id: "contact-active",
      contact_name: "Ravi Active",
      account_id: "acc-2",
      account_name: "Horizon Homes",
      email: "ravi@horizon.com",
      status: "Active",
      created_at: "2026-12-01T10:00:00Z",
    },
  ];

  const relationships: Record<string, ContactRelationship> = {
    "contact-no-acc": {
      contact_id: "contact-no-acc",
      source: "Agency Collaboration",
      agency_name: "EquityEdge",
      alternate_phone: null,
      bookings: [],
      portal_status: "Not Invited",
    },
  };

  const candidates = buildPortalInviteCandidates({
    contacts,
    accounts,
    portalUsers,
    relationships,
  });

  // 1. All contacts remain present (never dropped for missing account_id or email)
  assertEqual(candidates.length, contacts.length, "All tenant contacts included");

  const byId = new Map(candidates.map((c) => [c.contactId, c]));

  // 2. Contact without Account is ready and marked needsAccountCreation without confusing company text for CRM Account
  const noAcc = byId.get("contact-no-acc")!;
  assertEqual(noAcc.isSelectable, true, "Contact without account_id is invitable");
  assertEqual(noAcc.needsAccountCreation, true, "Needs individual account creation");
  assertEqual(noAcc.accountName, null, "Does not fall back to contact.company as CRM account");
  assertEqual(noAcc.normalizedEmail, "meera@example.com", "Normalized email");

  // 3. Contact with Account resolves real Account name, ignoring mismatched free-text company
  const withAcc = byId.get("contact-with-acc")!;
  assertEqual(withAcc.accountId, "acc-1");
  assertEqual(withAcc.accountName, "Acme Developers");
  assertEqual(withAcc.needsAccountCreation, false);

  // 4. Already invited & active contacts prevent duplicate selection
  assertEqual(byId.get("contact-invited")!.isSelectable, false, "Already invited blocked from duplicate invite");
  assertEqual(byId.get("contact-invited")!.status, "Invited");
  assertEqual(byId.get("contact-active")!.isSelectable, false, "Active user blocked");
  assertEqual(byId.get("contact-active")!.status, "Active");

  // 5. Missing optional fields handled safely & missing email blocked
  const noEmail = byId.get("contact-no-email")!;
  assertEqual(noEmail.fullName, "Unnamed Contact");
  assertEqual(noEmail.isSelectable, false);
  assertEqual(noEmail.status, "Missing Email");

  // 6. Duplicate portal email on a different contact in the same tenant blocked
  assertEqual(byId.get("contact-dup-email-of-invited")!.isSelectable, false);
  assertEqual(byId.get("contact-dup-email-of-invited")!.status, "Duplicate Email");

  // 7. Filtering preserves exact contact IDs & never shifts selection identity
  const filteredReady = filterPortalInviteCandidates(candidates, { search: "arjun", mode: "ready" });
  assertEqual(filteredReady.length, 1);
  assertEqual(filteredReady[0]?.contactId, "contact-with-acc");

  // 8. Multi-selection tracks contact.id strictly and blocks duplicate normalized email within same batch
  let sel: string[] = [];
  let res = toggleContactInviteSelection(sel, "contact-no-acc", byId);
  assertEqual(res.error, null);
  sel = res.selectedIds;

  res = toggleContactInviteSelection(sel, "contact-batch-dup-1", byId);
  assertEqual(res.error, null);
  sel = res.selectedIds;

  res = toggleContactInviteSelection(sel, "contact-batch-dup-2", byId);
  assert(Boolean(res.error), "Blocks selecting second contact with same normalized email");
  assertEqual(sel.length, 2);

  // Filtering view does not affect selectedIds, and pruning removes only non-selectable IDs
  assertEqual(pruneSelectedContactIds([...sel, "contact-active", "nonexistent"], byId).length, 2);

  console.log("All customerPortalInviteMapping unit tests passed.");
}

runTests();
