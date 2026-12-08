/**
 * Keeps the Software dashboard's last successful lists in memory, so returning to the dashboard
 * shows figures at once while fresh ones load in the background. Rules:
 *  - A list belongs to the signed-in session (access token), so it is never shown to another
 *    user, tenant or login, and it is gone after a page reload.
 *  - It expires after 5 minutes.
 *  - Any write made through the API client clears everything, including the results of
 *    requests that were already running when the write happened.
 */
import { apiClient } from "./authService";
import type { SoftwareProject } from "../types/softwareProject";
import type { SoftwareRequirement } from "../types/softwareRequirement";
import type { SoftwareEstimate } from "../types/softwareEstimate";
import type { SoftwareContract } from "../types/softwareContract";
import type { SoftwareSprint } from "../types/softwareSprint";
import type { Account } from "../types/account";
import type { Deal } from "../types/deal";
import type { Activity } from "../types/activity";

export interface SoftwareDashboardLists {
  projects: SoftwareProject[];
  requirements: SoftwareRequirement[];
  estimates: SoftwareEstimate[];
  contracts: SoftwareContract[];
  sprints: SoftwareSprint[];
  accounts: Account[];
  deals: Deal[];
  activities: Activity[];
}

export type DashboardListName = keyof SoftwareDashboardLists;

const MAX_AGE_MS = 5 * 60_000;

const entries = new Map<DashboardListName, { savedAt: number; scope: string; list: unknown }>();
let generation = 0;

function currentSessionScope(): string {
  try {
    return sessionStorage.getItem("access_token") || localStorage.getItem("access_token") || "";
  } catch {
    return "";
  }
}

export function clearSoftwareDashboardCache(): void {
  generation += 1;
  entries.clear();
}

export function readDashboardList<K extends DashboardListName>(
  name: K
): SoftwareDashboardLists[K] | undefined {
  const entry = entries.get(name);
  if (!entry) return undefined;
  if (entry.scope !== currentSessionScope() || Date.now() - entry.savedAt > MAX_AGE_MS) {
    entries.delete(name);
    return undefined;
  }
  return entry.list as SoftwareDashboardLists[K];
}

/** Call when a request starts; save its result, or forget the list if access was refused. */
export function startDashboardList<K extends DashboardListName>(name: K) {
  const startedGeneration = generation;
  const scope = currentSessionScope();
  return {
    save(list: SoftwareDashboardLists[K]): void {
      if (!scope || scope !== currentSessionScope() || startedGeneration !== generation) return;
      entries.set(name, { savedAt: Date.now(), scope, list });
    },
    forget(): void {
      entries.delete(name);
    },
  };
}

apiClient.interceptors.response.use((response) => {
  const method = (response.config?.method || "get").toLowerCase();
  if (method !== "get" && method !== "head" && method !== "options") {
    clearSoftwareDashboardCache();
  }
  return response;
});

if (typeof window !== "undefined") {
  window.addEventListener("storage", clearSoftwareDashboardCache);
  window.addEventListener("scuilone:software_data_changed", clearSoftwareDashboardCache);
  window.addEventListener("crm:tenant-updated", clearSoftwareDashboardCache);
  window.addEventListener("crm:account-switched", clearSoftwareDashboardCache);
}
