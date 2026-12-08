/** Figures for the Contacts and Accounts summary cards, counted over the full list (never one page). */
import type { Account } from "../types/account";
import type { Contact, ContactRelationship } from "../types/contact";

export function summarizeContacts(contacts: Contact[], relationships: Record<string, ContactRelationship>) {
  const summary = { total: contacts.length, registered: 0, awaiting: 0, notInvited: 0, problems: 0, withAccount: 0 };
  for (const contact of contacts) {
    if (contact.account_id) summary.withAccount += 1;
    // Same default as the table: no portal record means not invited.
    switch (relationships[contact.id]?.portal_status || "Not Invited") {
      case "Registered":
        summary.registered += 1;
        break;
      case "Invitation Pending":
      case "Invitation Sent":
        summary.awaiting += 1;
        break;
      case "Not Invited":
        summary.notInvited += 1;
        break;
      default:
        // Expired, failed or suspended
        summary.problems += 1;
    }
  }
  return summary;
}

export function summarizeAccounts(accounts: Account[], today: Date = new Date()) {
  const countOf = (status: string) => accounts.filter((a) => a.status === status).length;
  const addedThisMonth = accounts.filter((a) => {
    const created = new Date(a.created_at);
    return created.getFullYear() === today.getFullYear() && created.getMonth() === today.getMonth();
  }).length;
  return {
    total: accounts.length,
    active: countOf("Active"),
    prospect: countOf("Prospect"),
    inactive: countOf("Inactive"),
    churned: countOf("Churned"),
    addedThisMonth,
  };
}
