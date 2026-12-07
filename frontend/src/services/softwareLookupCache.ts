/**
 * Short-lived cache for the shared lookup lists (users, leads, accounts, contacts, deals) that
 * the Software pages only use for dropdowns and name lookups.
 *
 * Without it every Software page downloads the same full lists again on each visit. Rules:
 *  - An entry lives for 30 seconds and belongs to the signed-in session (access token), so data
 *    is never shared between users, tenants or logins.
 *  - Any write made through the API client (create, update, delete) clears the cache, so a record
 *    created in this tab shows up in the next lookup.
 *  - Failed requests are never cached. Callers get their own copy of the array.
 */
import { apiClient } from "./authService";
import { getUsers } from "./userService";
import { getLeads } from "./leadService";
import { getAccounts } from "./accountService";
import { getContacts } from "./contactService";
import { getDeals } from "./dealService";

const LOOKUP_TTL_MS = 30_000;

interface LookupEntry {
  loadedAt: number;
  scope: string;
  promise: Promise<unknown[]>;
}

const lookupCache = new Map<string, LookupEntry>();

function currentSessionScope(): string {
  try {
    return sessionStorage.getItem("access_token") || localStorage.getItem("access_token") || "";
  } catch {
    return "";
  }
}

export function clearSoftwareLookupCache(): void {
  lookupCache.clear();
}

function cachedLookup<T>(name: string, fetcher: () => Promise<T[]>): Promise<T[]> {
  const scope = currentSessionScope();
  if (!scope) {
    return fetcher();
  }

  const hit = lookupCache.get(name);
  const fresh = hit && hit.scope === scope && Date.now() - hit.loadedAt < LOOKUP_TTL_MS;
  let entry = fresh ? hit : undefined;

  if (!entry) {
    const created: LookupEntry = { loadedAt: Date.now(), scope, promise: fetcher() as Promise<unknown[]> };
    lookupCache.set(name, created);
    created.promise.catch(() => {
      if (lookupCache.get(name) === created) {
        lookupCache.delete(name);
      }
    });
    entry = created;
  }

  return (entry.promise as Promise<T[]>).then((list) => (Array.isArray(list) ? [...list] : list));
}

// Any successful write may change one of these lists, so drop them all.
apiClient.interceptors.response.use((response) => {
  const method = (response.config?.method || "get").toLowerCase();
  if (method !== "get" && method !== "head" && method !== "options") {
    clearSoftwareLookupCache();
  }
  return response;
});

if (typeof window !== "undefined") {
  window.addEventListener("storage", clearSoftwareLookupCache);
  window.addEventListener("crm:tenant-updated", clearSoftwareLookupCache);
  window.addEventListener("crm:account-switched", clearSoftwareLookupCache);
}

export const getLookupUsers = () => cachedLookup("users", getUsers);
export const getLookupLeads = () => cachedLookup("leads", getLeads);
export const getLookupAccounts = () => cachedLookup("accounts", getAccounts);
export const getLookupContacts = () => cachedLookup("contacts", getContacts);
export const getLookupDeals = () => cachedLookup("deals", getDeals);
