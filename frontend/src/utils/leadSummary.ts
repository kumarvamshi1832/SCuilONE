/**
 * Figures for the Leads dashboard. Pure counting over the full lead list (never one page of it).
 *
 * No qualification rule is defined here:
 * - "Qualified" is the lead status of that name (what the dashboard and reports APIs count);
 * - closed statuses (lost, disqualified, converted, won, ...) come from the lead-scoring rules,
 *   via `labelForScore`;
 * - every other lead is still pending qualification.
 */
import type { Lead } from "../types/lead";
import { LEAD_STATUSES, canonicalLeadStatus } from "./leadStatus";
import { labelForScore } from "./leadScoringRules";

export type QualificationKey = "qualified" | "pending" | "unqualified" | "converted";

export interface LeadStatusCount {
  status: string;
  count: number;
}

export interface QualificationCount {
  key: QualificationKey;
  count: number;
  /** Status values that fall in this group. */
  statuses: string[];
}

export interface LeadSummary {
  total: number;
  /** Supported statuses first (even at zero), then any other value found in the data. */
  statuses: LeadStatusCount[];
  qualification: Record<QualificationKey, QualificationCount>;
  /** Leads whose status is empty. */
  withoutStatus: number;
}

export function qualificationOf(status?: string | null): QualificationKey {
  const value = canonicalLeadStatus(status);
  const closed = labelForScore(0, value);
  if (closed === "Dead") return "unqualified";
  if (closed === "Converted") return "converted";
  return value === "Qualified" ? "qualified" : "pending";
}

export function summarizeLeads(leads: Lead[]): LeadSummary {
  const counts = new Map<string, number>(LEAD_STATUSES.map((s) => [s, 0]));
  let withoutStatus = 0;
  const qualification: Record<QualificationKey, QualificationCount> = {
    qualified: { key: "qualified", count: 0, statuses: [] },
    pending: { key: "pending", count: 0, statuses: [] },
    unqualified: { key: "unqualified", count: 0, statuses: [] },
    converted: { key: "converted", count: 0, statuses: [] },
  };

  for (const lead of leads) {
    const status = canonicalLeadStatus(lead.status);
    if (status) counts.set(status, (counts.get(status) ?? 0) + 1);
    else withoutStatus += 1;
    qualification[qualificationOf(status)].count += 1;
  }

  for (const status of counts.keys()) {
    qualification[qualificationOf(status)].statuses.push(status);
  }

  return {
    total: leads.length,
    statuses: Array.from(counts, ([status, count]) => ({ status, count })),
    qualification,
    withoutStatus,
  };
}

/** "—" with nothing to compare against, "<1%" rather than a misleading "0%". */
export function formatShare(count: number, total: number): string {
  if (total <= 0) return "—";
  const share = (count / total) * 100;
  if (share > 0 && share < 1) return "<1%";
  return `${Math.round(share)}%`;
}
