# Paid Agency Workspace: Navigation Audit

Date: 2026-12-04.

## Current state

The sidebar is defined once in `frontend/src/components/agency/AgencyLayout.tsx:407-472` and is identical for Free and Paid. The only mode-specific text is the label under the agency name ("Free Collaboration" or "Paid Workspace", `:514`).

| Section | Item | Route | Component |
|---|---|---|---|
| Overview | Dashboard | `/agency/dashboard` | `AgencyDashboard` |
| Sales pipeline | Shared Properties | `/agency/properties` | `AgencySharedProperties` |
| | Leads & Clients | `/agency/leads` | `AgencyLeads` |
| | Requirements & Matches | `/agency/requirements` | `AgencyRequirementsMatches` |
| | Site Visits | `/agency/site-visits` | `AgencySiteVisitsOffers` (visits tab) |
| | Property Offers | `/agency/offers` | `AgencySiteVisitsOffers` (offers tab) |
| | Bookings | `/agency/bookings` | `AgencyBookings` |
| Partners & finance | Company Connections | `/agency/connections` | `AgencyConnections` |
| | Commissions | `/agency/commissions` | `AgencyCommissions` |
| | Team Members | `/agency/team` | `AgencyTeam` |
| Account | Notifications | `/agency/notifications` | `AgencyNotifications` |
| | Upgrade Plan | `/agency/upgrade` | `AgencyUpgrade` |

All 12 routes exist in `frontend/src/routes/AppRoutes.tsx:556-569`. There are no dead links today.

## Findings for the paid workspace

1. **Own properties have no navigation entry.** The paid-only tab is reachable only by opening "Shared Properties" and switching tabs. The deep link `/agency/properties?tab=own` already works (`AgencySharedProperties.tsx:233`).
2. **"Shared Properties" is a misleading label for paid.** In paid mode the page holds both partner inventory and the agency's own inventory.
3. **Owners and mandates have no navigation entry.** They are two buttons on the Company Connections page (`AgencyConnections.tsx:641-699`).
4. **"Upgrade Plan" is shown to paid agencies.** The account settings dialog already hides it for paid (`AgencyLayout.tsx:851`); the sidebar does not. For a paid agency the page shows the current plan as included.
5. **Fallback header text says "Agency Collaboration Portal"** (`:608`) in paid mode.
6. **Team sits under "Partners & finance".**
7. **No Reports or Settings entry.** There is no paid reports page under `/agency/*`. Settings is a dialog opened from the profile menu, not a route.
8. **CRM module pages are unreachable for paid owners.** `ProtectedRoute.tsx:180` redirects them to `/agency/dashboard`, and `ModuleRedirect` (`AppRoutes.tsx:223`) does the same for the short module URLs. Adding links to `/real-estate/leads`, `/real-estate/reports` and similar pages would create dead links.

## Requested groups against what exists

| Requested group | Verified routes available | Notes |
|---|---|---|
| Overview | Dashboard | |
| Sales & CRM | Leads & Clients, Requirements & Matches, Site Visits, Property Offers | |
| Property Management | Properties (partner inventory), Own Properties (`?tab=own`) | Own Properties only for an agency owner who passes the existing access check |
| Operations | Notifications | Tasks and activities have no agency route. CRM endpoints exist but no paid page shows them |
| Transactions & Finance | Bookings, Commissions | |
| Team Management | Team Members, Company Connections | Owners and mandates live on the Connections page |
| Reports | none | No route. A paid reports page would be new work using `GET /api/v1/reports/summary` |
| Settings | Plan (the existing `/agency/upgrade` page) | Account settings is a dialog |

## Proposed paid-only navigation

Applied only when `operating_mode === "paid_tenant"` and no dedicated agency token is present. The Free list stays exactly as it is, in the same order with the same labels.

| Section | Item | Route | Change from today |
|---|---|---|---|
| Overview | Dashboard | `/agency/dashboard` | none |
| Sales & CRM | Leads & Clients | `/agency/leads` | regrouped |
| | Requirements & Matches | `/agency/requirements` | regrouped |
| | Site Visits | `/agency/site-visits` | regrouped |
| | Property Offers | `/agency/offers` | regrouped |
| Property Management | Partner Properties | `/agency/properties` | relabelled |
| | Own Properties | `/agency/properties?tab=own` | new entry to an existing tab; shown only when the own-properties access check passes |
| Transactions & Finance | Bookings | `/agency/bookings` | regrouped |
| | Commissions | `/agency/commissions` | regrouped |
| Partners & Team | Company Connections | `/agency/connections` | regrouped |
| | Team Members | `/agency/team` | regrouped |
| Account | Notifications | `/agency/notifications` | none |
| | Plan | `/agency/upgrade` | relabelled from "Upgrade Plan" |

Two things need care in the implementation.

- The active-item logic compares the pathname only (`AgencyLayout.tsx:481`, and `NavLink` at `:541`). Two entries pointing at `/agency/properties` with and without `?tab=own` would both highlight. The paid list needs a query-aware active check.
- The Own Properties entry must follow the same access decision as the tab itself, or it becomes a link that silently lands on the partner tab.

Not proposed: Reports, Tasks, Owners & Mandates as separate entries. Each would need a new page, and for owners and mandates the backend has no list endpoint to fill one.
