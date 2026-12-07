# Dashboard loading, caching and polling

Frontend-only optimisation. No backend file, route, model or schema was changed.

## How it works

| Piece | File |
| --- | --- |
| Shared store: sessionStorage cache, single-flight requests, **one** polling timer, invalidation, logout clearing | `src/services/dashboardStore.ts` |
| React binding (`useSyncExternalStore`) | `src/hooks/useDashboardResource.ts` |
| CRM overview hook (KPI summary + recent activities) | `src/hooks/useCrmDashboard.ts` |
| One overview fetch (activities requested once, accounts shared with the chart) | `src/services/dashboardService.ts` (`getDashboardOverview`) |

* **Cache key**: `scuilone:dashcache:v1:<crm|platform>:<tenant>~<user>~<role>:<resource>`
  (platform: `<user>~<role>`). Different user, tenant or role never reads the same entry; entries of
  any other identity are deleted the first time the store is used after an identity change.
  If no identity can be read, nothing is written to sessionStorage.
* **TTL / polling**: 5 minutes (300 000 ms). Valid cache → shown immediately, no request (also after a
  browser refresh). Expired → shown immediately and refreshed in the background. A single
  `setTimeout` is armed for the earliest due resource (never per card), is cleared when the
  last dashboard unmounts, and is not armed while `document.hidden`; on return to the tab, anything
  that expired is refreshed.
* **Failures**: a failed refresh keeps the last successful data (and the sessionStorage copy) and
  retries after 60 s. Cached data older than 30 min is never shown. If *every* request of the CRM
  overview fails, the load is treated as failed (nothing cached) instead of caching an all-empty
  dashboard.
* **Invalidation**: every successful create/update/delete in the lead, contact, account, deal,
  activity, property, booking, site-visit and user services (and `linkLeadToAccount`,
  `cancelBooking`, `completeBooking`) and the `crm:activity-updated` event mark CRM dashboard data
  stale (still shown) and refresh it ~250 ms later if a dashboard is open. Any successful
  non-GET call under `/api/v1/platform/` (except auth/profile) does the same for platform dashboards.
* **Logout / session end**: `clearCrmAuthStorage()` and `clearPlatformSession()` clear the cache of
  their kind, as do the forced-logout paths in `authService.ts`; responses that arrive after a
  clear are discarded.

## Dashboards migrated

CRM: `IndustryDashboard`, `RealEstateDashboard`, `ManagerDashboard`, `AuditorDashboard`,
`SupportDashboard` (shared overview), `SalesDashboard` (leads, my tasks, users), `DashboardCharts`
(accounts). Platform: `PlatformDashboardPage`, `PlatformManagerDashboardPage`.

Not migrated: `SoftwareCompanyDashboard` (own loader with per-section retry / forbidden-module
handling that reloads on every navigation and window focus — 9 requests each time) and the
mock-data dashboards (`OperationsDashboard`, `EducationConsultingDashboard`, ...). See
"Follow-ups".

## Is there a combined dashboard endpoint?

**CRM tenants — partly, and it was deliberately not adopted.**
`GET /api/v1/dashboard/summary` (`backend/app/routes/dashboard.py`, registered in `main.py`) returns
leads / qualified leads / contacts / accounts / deals / open deals / won revenue / pending,
completed, overdue tasks plus lead-status and deal-stage breakdowns in one request, but the
frontend never called it. It is not a drop-in replacement because:

1. It has no properties, active listings, bookings, site visits or recent activities — the
   dashboards still need those lists.
2. It only requires an active user. The per-module list endpoints enforce `lead.view`,
   `activity.view`, … Switching would show module counts to roles that are currently denied
   (they see "—" today), i.e. change permission behaviour.
3. Its definitions differ from the frontend's: task statuses (`finished`/`closed`, in-progress),
   `pending` includes overdue on the backend but not on the frontend, lead statuses are not
   normalised, `closed_won` variants differ.

So the CRM dashboards still issue 8 list requests (down from 9–11), now cached and shared.

**Platform** already uses a combined endpoint: `GET /api/v1/platform/dashboards/me` (KPIs). The
tenant list (growth chart), invoices, analytics overview and, for the manager dashboard, tickets /
employees / teams / KB lists are separate requests that feed charts.

## Backend dependency (separate, not implemented)

To reduce the CRM dashboard to **one** request without changing visible numbers or permissions, the
backend would need a permission-aware endpoint, for example `GET /api/v1/dashboard/overview`
(tenant taken from the token, as `/summary` does):

```jsonc
{
  "generated_at": "2026-11-17T10:00:00Z",
  "summary": {
    "total_leads": 0, "qualified_leads": 0,        // null when caller lacks lead.view
    "total_contacts": 0, "total_accounts": 0,      // null when lacking contact.view / account.view
    "total_deals": 0, "open_deals": 0, "won_revenue": 0.0,      // deal.view
    "pending_tasks": 0, "completed_tasks": 0, "overdue_tasks": 0, // activity.view; same bucket rules as
                                                                  // frontend utils/taskStatus.ts
    "total_properties": 0, "active_listings": 0,   // property.view
    "bookings": 0,                                  // booking.view
    "site_visits": 0                                // visit.view
  },
  "lead_status_breakdown": [{ "status": "New", "count": 0 }],   // normalised (case-folded) status
  "deal_stage_breakdown":  [{ "stage": "Won", "count": 0 }],
  "recent_activities": [{ "id": "…", "title": "…", "description": "…", "created_at": "…" }]  // top 5
}
```

Requirements: `null` (not `0`) for any module the caller may not view; the frontend already renders
`null` as "—". Once it exists, only `getDashboardOverview()` in `dashboardService.ts` has to change;
cache, polling and invalidation stay as they are. Accounts for the "Account Status" chart need
either a status breakdown in this payload or keep using the accounts list.

## Follow-ups (frontend)

* Migrate `SoftwareCompanyDashboard` to the store (keep its forbidden/error handling per section).
* `getMyProfile()` is requested by both `DashboardLayout` and `RealEstateDashboard`.
* `DashboardLayout` polls notifications every 30 s (not part of the dashboard data).
