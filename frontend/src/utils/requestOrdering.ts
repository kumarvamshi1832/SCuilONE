import { parseBackendDate } from "./bookingJourney";

/**
 * Incoming request lists (agency booking requests, customer booking requests, site visit
 * requests) show the most recently received request first.
 */

/** Window event fired by the dashboard's notification poll when new notifications arrive. */
export const NEW_NOTIFICATIONS_EVENT = "crm:new-notifications";

const timeOf = (value: string | null | undefined): number => parseBackendDate(value)?.getTime() ?? 0;

/**
 * Comparator: newest `created_at` first; equal timestamps fall back to id so the order is
 * stable between refreshes. Rows without a timestamp go last.
 */
export const compareNewestFirst = <T extends { id: string; created_at?: string | null }>(a: T, b: T): number => {
  const diff = timeOf(b.created_at) - timeOf(a.created_at);
  if (diff !== 0) return diff;
  return a.id < b.id ? 1 : a.id > b.id ? -1 : 0;
};

/** Requests received in the last 24 hours. */
export const isRecentlyReceived = (createdAt: string | null | undefined, now: number = Date.now()): boolean => {
  const t = timeOf(createdAt);
  return t > 0 && now - t < 24 * 60 * 60 * 1000;
};
