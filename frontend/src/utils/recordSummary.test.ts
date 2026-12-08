/* Standalone assertion script (no test runner in this project). */
import { summarizeAccounts, summarizeContacts } from "./recordSummary";
import type { Account } from "../types/account";
import type { Contact, ContactRelationship } from "../types/contact";

function check(condition: boolean, message: string): void {
  if (!condition) throw new Error(`FAILED: ${message}`);
}

const contacts = ["a", "b", "c", "d", "e"].map((id) => ({ id, account_id: id < "c" ? "x" : null }) as Contact);
const relationships = {
  a: { portal_status: "Registered" },
  b: { portal_status: "Invitation Sent" },
  c: { portal_status: "Invitation Pending" },
  d: { portal_status: "Invitation Expired" },
} as unknown as Record<string, ContactRelationship>;

const c = summarizeContacts(contacts, relationships);
check(c.total === 5 && c.withAccount === 2, "totals");
check(c.registered === 1 && c.awaiting === 2 && c.problems === 1 && c.notInvited === 1, "portal groups");
check(c.registered + c.awaiting + c.problems + c.notInvited === c.total, "portal groups add up to the total");

const accounts = [
  { status: "Active", created_at: "2026-12-02T10:00:00" },
  { status: "Active", created_at: "2026-11-30T10:00:00" },
  { status: "Prospect", created_at: "2025-12-02T10:00:00" },
  { status: "Churned", created_at: "2026-12-08T10:00:00" },
] as Account[];
const a = summarizeAccounts(accounts, new Date("2026-12-08T12:00:00"));
check(a.total === 4 && a.active === 2 && a.prospect === 1 && a.inactive === 0 && a.churned === 1, "status counts");
check(a.addedThisMonth === 2, "this month only, same year");

console.log("recordSummary tests passed");
