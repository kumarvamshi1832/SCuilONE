# Paid Agency Dashboard: Implementation and Regression Report

Date: 2026-12-04. Branch: `frontend-bavya`. Scope approved for this phase: the Paid Agency Dashboard only.

## Status

| Check | Result |
|---|---|
| TypeScript (`tsc -b`) | Pass, 0 errors |
| Production build (`vite build`) | Pass |
| New unit tests (`paidAgencyDashboard.test.ts`) | Pass |
| Existing dashboard unit tests (`agencyDashboardInsights.test.ts`) | Pass |
| Backend files changed | None |
| Browser verification (paid) | **Not performed** |
| Browser verification (Free) | **Not performed** |

No browser test was run. The in-app browser was not available to this session, so nothing below has been seen on screen. Every statement about behaviour comes from the code, the type-check, the build and the unit tests. The paid dashboard has not been loaded against a live paid agency tenant, and the Free dashboard has not been re-checked visually.

## Files changed

One existing file was edited. Seven files are new.

| File | Status | Why |
|---|---|---|
| `frontend/src/pages/agency/AgencyDashboard.tsx` | edited | Paid gate, paid-only labels and notes, renders the two paid-only components, removes the mis-mapped own-CRM visit merge |
| `frontend/src/components/agency/PaidCollaborationInsights.tsx` | new | Paid-only breakdowns of collaboration data already loaded by the dashboard |
| `frontend/src/components/agency/PaidAgencyCrmOverview.tsx` | new | Paid-only Own CRM section |
| `frontend/src/components/agency/PaidAgencyDashboard.css` | new | Styles for the two components; every selector is prefixed `pad-` |
| `frontend/src/services/paidAgencyDashboardService.ts` | new | Read-only calls to four CRM endpoints |
| `frontend/src/types/paidAgencyDashboard.ts` | new | Response types matching the backend schemas |
| `frontend/src/utils/paidAgencyDashboard.ts` | new | Paid boundary helper and pure derivations |
| `frontend/src/utils/paidAgencyDashboard.test.ts` | new | Unit tests for the helper and derivations |

Not touched: the layout, navigation, routes, authentication, every other agency page, `AgencyPremium.css`, and all utilities that hold financial calculations.

Other files in the working tree changed during the same period (`components/layout/DashboardLayout.tsx`, `styles/tokens.css` and others). Those edits were not made by this work.

## The paid gate

```
isPaidAgencyWorkspaceMode(operating_mode, hasDedicatedAgencyToken())
  = operating_mode === "paid_tenant" && !hasDedicatedAgencyToken()
```

Defined in `frontend/src/utils/paidAgencyDashboard.ts` and evaluated once in the dashboard as `isPaidWorkspace`. Unit tests cover all four combinations plus undefined and null modes.

Every paid-only render in `AgencyDashboard.tsx`:

| Line | Gated element |
|---|---|
| 728 | "Partner collaboration" section heading |
| 750 | Qualified-lead count on the Leads tile |
| 595, 812, 817 | Bookings label and sub-label |
| 841 | `PaidCollaborationInsights` |
| 1009 | Browser-storage note under Upcoming appointments |
| 1296 | Browser-storage note under Token & installment status |
| 1438 | `PaidAgencyCrmOverview` |
| 524 | Own CRM reload on manual refresh |

## A. Agency collaboration overview: fields added or corrected

| Field | Before | Now (paid only) | Source |
|---|---|---|---|
| Qualified leads | Not shown | Count on the Leads tile and in "Client leads by status" | `GET /api/v1/agency/leads` → `items[].status` |
| Lead status breakdown | Not shown | Bar list of every status | same |
| Booking request status breakdown | Not shown | Bar list of every status | `GET /api/v1/agency/sale-booking-requests` → `[].status` |
| Bookings label | "Bookings" | "Bookings (all statuses)", with the count of sale booking requests sent beneath, and a note that it is not a confirmed-only count | `pipeline.confirmed_or_pending_bookings`, `pipeline.sale_booking_requests` |
| Connections | Active and pending only | Active, pending, suspended, terminated, total | `GET /api/v1/agency-dashboard/summary` → `connections.*` |
| Active team members | Not shown | Shown | same → `team_members_active` |
| Own-CRM site visits | Merged into "Upcoming appointments" using keys the API never returns; every such row showed "Property" and approval "Pending" | Removed from that list and shown in the Own CRM section with their real fields | `GET /api/v1/site-visits/` |
| Browser-storage figures | Not identified | Notes under Upcoming appointments and Token & installment status | — |
| Failed data sources | Silent | A notice names each collaboration source that failed to load | — |

No confirmed-bookings count was added, because the backend does not return one.

## B. Own CRM overview: endpoints and response keys

All four calls go through `agencyApiClient` with the CRM token. Each source loads independently and has its own loading, empty, permission-denied (HTTP 403) and error state, so one refused call does not blank the others.

| Endpoint | Response keys used | Shown as |
|---|---|---|
| `GET /api/v1/reports/summary` | `leads.total_leads`, `leads.qualified_leads`, `leads.conversion_rate` | CRM leads tile |
| | `sales.open_deals`, `sales.total_deals` | Open deals tile |
| | `sales.won_deals`, `sales.lost_deals` | Won deals tile |
| | `sales.won_revenue` | Won deal value tile |
| | `tasks.pending_tasks`, `tasks.overdue_tasks` | Pending tasks tile |
| | `pipeline[].pipeline_name`, `.stage_name`, `.count` | Deals by stage |
| `GET /api/v1/properties/` (paged, `skip`, `limit=100`) | `id`, `status`, `listing_type` | Own properties tile, Own inventory by status and listing type |
| `GET /api/v1/site-visits/` (two reads: `scheduled_from` now, and `sort=newest`) | `id`, `scheduled_start`, `scheduled_end`, `status` | Own CRM site visits |
| | `follow_up_required`, `follow_up_date`, `outcome` | Visit follow-ups |
| `GET /api/v1/activities/my-tasks` | `id`, `title`, `activity_type`, `status`, `priority`, `due_date` | My open tasks |

Points to know when reading the figures:

- `leads.conversion_rate` is qualified leads as a percentage of all CRM leads. It is labelled "% of leads", not a lead-to-deal conversion.
- The property list has no total. Pages are read until a short page arrives, up to 2,000 rows; beyond that the count is shown with a "+" and a note.
- Own-CRM site visits are returned without a property or client name, so they are identified by visit number.
- Deal stages appear in the order the API returns them, which is alphabetical, not pipeline order.
- The Own CRM section loads when the dashboard opens and when Refresh is pressed. It is not part of the 60-second background check.
- CRM figures are never added to collaboration figures. The two sections have separate headings and scope tags.

Not used: `/api/v1/dashboard/summary` (its data is a subset of the reports summary), `/api/v1/deals/` and `/api/v1/pipelines/` (the reports summary already supplies the stage distribution), `/api/v1/activities/` (only the caller's own tasks are listed).

## Tenant scoping and permission evidence

| Endpoint | Tenant scoping | Permission and module |
|---|---|---|
| `/api/v1/reports/summary` | `Lead.tenant_id`, `Deal.tenant_id`, `Activity.tenant_id == tenant_id` from the token (`backend/app/routes/reports.py:54-91`) | `require_active_user` only (`:46`), which includes the subscription check (`backend/app/core/dependencies.py:156-200`) |
| `/api/v1/properties/` | `Property.tenant_id == tenant_id` (`backend/app/routes/properties.py:284-286`) | module `properties`, `property.view` (`:260-263`) |
| `/api/v1/site-visits/` | `SiteVisit.tenant_id == tenant_id` (`backend/app/routes/site_visits.py:285-287`) | module `site_visits`, `site_visit.view` (`:281`) |
| `/api/v1/activities/my-tasks` | `Activity.tenant_id == tenant_id` and `assigned_to == user_id` (`backend/app/routes/activities.py:357-368`) | module `activities`, `activity.view` |

The frontend adds no entitlement of its own. If the backend refuses a call, the panel says "No access" with the backend's message.

## Free workspace: what the diff shows

In Free External Collaboration `isPaidWorkspace` is false, so none of the gated elements render and the Own CRM requests are never made.

Three edits sit outside a gate. Each leaves Free output unchanged:

1. **Site-visit request removed from the page load.** The eighth request was `isPaidCrmWorkspace ? GET /api/v1/site-visits/ : resolve([])`. In Free it resolved to an empty list and the merge loop ran zero times. Removing it leaves the Free visit list built exactly as before, from the browser activity store.
2. **`failedSources` state.** It is recorded in both modes but rendered only in paid. It keeps the same array when nothing changed, so a clean load causes no extra render.
3. **Stylesheet.** `PaidAgencyDashboard.css` is bundled with the dashboard chunk, so Free downloads it. Every selector is prefixed `pad-` and no Free markup uses that prefix.

Free keeps its API calls, labels, metrics, calculations, navigation, authentication and browser-storage behaviour.

One paid behaviour changed on purpose: own-CRM visits no longer count towards "N upcoming" on the Site visits tile or appear under Upcoming appointments. They are listed in the Own CRM section.

## Tests executed

| Test | Command | Result |
|---|---|---|
| Type-check | `npx tsc -b` | exit 0 |
| Production build | `npx vite build` (to a scratch folder) | built, `AgencyDashboard` chunk 55.12 kB |
| `paidAgencyDashboard.test.ts` | bundled with esbuild, run with node | "All paidAgencyDashboard unit tests passed." |
| `agencyDashboardInsights.test.ts` | same | "All agencyDashboardInsights unit tests passed." |

The new tests cover the paid boundary, status counting, pipeline grouping, own-property summary, open-task selection and ordering, upcoming-visit selection, follow-up selection, error classification (403 against other failures) and percentage maths.

Not tested: component rendering, live API responses, responsive layout, dark and light themes, and the Free dashboard on screen.

## Known gaps that need backend work

| Gap | What is missing |
|---|---|
| Partner site visits | No list endpoint; Upcoming appointments stays browser-local |
| Confirmed bookings | The summary counts bookings of every status |
| Own-CRM visit names | `SiteVisitResponse` has no property or client name |
| Deal stage order | The reports summary returns stages alphabetically with no position |
| Open deal value | Only won revenue is returned |
| Tasks across the team, overdue by assignee | Task Center router is disabled |
| Assigned agent on leads and bookings | Stored but not returned |
| Team roster | No list endpoint |
| Own-property total | The list returns no total, so the dashboard pages through rows |

## Browser checks still to do

Signed in as a paid agency owner:

1. Dashboard loads; "Partner collaboration" and "Own CRM overview" are both present and visually separate.
2. Each Own CRM panel shows data, an empty state, or "No access"; none is stuck loading.
3. Qualified count matches the Leads page; connection and team counts match their pages.
4. Refresh reloads the Own CRM section.
5. Layout at desktop, tablet and phone widths, in light and dark themes.

Signed in as a Free agency:

1. Dashboard looks and behaves as before, with no new headings, notes or panels.
2. No request to `/api/v1/reports/summary`, `/api/v1/properties/`, `/api/v1/site-visits/` or `/api/v1/activities/my-tasks` appears in the network log.
