# Paid Agency Workspace: API Mapping

Date: 2026-12-04. Maps every endpoint the paid workspace uses, or could use without a backend change, to its frontend service and screen.

Authentication terms:

- **Agency actor**: `require_agency_actor` (`backend/app/core/agency_auth.py:115`). Accepts a Free agency token or a paid CRM staff token. On the paid path it requires an MFA-verified staff token, a live session, an Active or Trial tenant with `business_type = "real_estate_agency"`, and an Active linked agency. It applies no role permission.
- **CRM permission**: `require_permission("<key>")` on the staff token, usually with `require_enabled_module("<module>")`, which checks the subscription, the plan's modules and the industry pack.

All paid requests go through `agencyApiClient` (`frontend/src/services/agencyAuthService.ts:286`), which attaches the CRM token and refreshes it through `/api/v1/auth/refresh` on a 401.

## 1. Agency endpoints in use (both modes)

| Endpoint | Auth | Service function | Screen |
|---|---|---|---|
| `GET /api/v1/agency-auth/me` | Agency actor | `getAgencyMe` | Layout |
| `GET /api/v1/agency-dashboard/summary` | Agency actor | `agencyWorkflowService` | Dashboard, Team |
| `GET /api/v1/agency/shared-properties` | Agency actor | `agencyCollaborationService` | Properties, Dashboard |
| `GET /api/v1/agency/connections` | Agency actor | `agencyCollaborationService` | Connections, Dashboard |
| `GET /api/v1/agency/connections/{id}/agreements` | Agency actor | `agencyCollaborationService` | Connections, Commissions |
| `POST /api/v1/agency/connections/request`, `/{id}/counterpropose`, `/{id}/sign`, `/{id}/reject` | Agency actor | `agencyCollaborationService` | Connections |
| `GET /api/v1/agency/companies/search` | Agency actor | `agencyCollaborationService` | Connections |
| `GET /api/v1/agency/notifications`, `POST .../read-all`, `POST .../{id}/read` | Agency actor | `agencyCollaborationService` | Notifications, Layout badge |
| `POST/GET/PATCH/DELETE /api/v1/agency/leads` | Agency actor | `agencyWorkflowService` | Leads & Clients |
| `GET/POST/PATCH/DELETE /api/v1/agency/requirements` | Agency actor | `agencyWorkflowService` | Requirements & Matches |
| `GET /api/v1/agency/requirements/{id}/matches` | Agency actor | `agencyWorkflowService` | Requirements & Matches |
| `POST /api/v1/agency/shortlists` | Agency actor | `agencyWorkflowService` | Requirements & Matches |
| `POST /api/v1/agency/site-visits/request`, `/{id}/feedback` | Agency actor | `agencyWorkflowService` | Site Visits |
| `POST /api/v1/agency/offers` | Agency actor | `agencyWorkflowService` | Property Offers |
| `POST/GET /api/v1/agency/sale-booking-requests` | Agency actor | `agencyWorkflowService` | Bookings, Dashboard |
| `POST .../sale-booking-requests/{id}/sign-agreement`, `/payment-evidence` | Agency actor | `agencyWorkflowService` | Bookings |
| `GET /api/v1/agency/bookings/{id}/payment-summary` | Agency actor | `agencyWorkflowService` | Bookings, Dashboard |
| `POST /api/v1/agency/rental-booking-requests` | Agency actor | `agencyWorkflowService` | Bookings |
| `POST /api/v1/rentals/lease-escalation/preview` | none | `agencyWorkflowService` | Bookings |
| `GET /api/v1/agency/commissions/summary` | Agency actor | `agencyWorkflowService` | Commissions, Dashboard |
| `POST /api/v1/agency/commissions/customer-side`, `/{id}/mark-customer-paid` | Agency actor | `agencyWorkflowService` | Commissions |
| `POST /api/v1/agency/team-members` | Agency actor | `agencyWorkflowService` | Team |
| `POST /api/v1/agency/upgrade-to-paid` | Agency actor | `agencyUpgradeToPaid` | Upgrade |

## 2. CRM endpoints the paid workspace already calls

| Endpoint | Auth | Called from | Returns |
|---|---|---|---|
| `GET /api/v1/site-visits/` | module `site_visits`, `site_visit.view` | `AgencyDashboard.tsx:318`, `AgencySiteVisitsOffers.tsx:219` (raw client call) | Own-tenant visits only |
| `GET /api/v1/property-offers/` | module `buyer_requirements`, `buyer_requirement.view` | `AgencySiteVisitsOffers.tsx:222` (raw client call) | Own-tenant offers only |
| `GET/POST/PATCH/DELETE /api/v1/properties` | module `properties`, `property.view/create/update/delete` | `AgencyOwnPropertiesTab.tsx`, `AgencyConnections.tsx:172` via `propertyService` | Own-tenant properties |
| `POST /api/v1/property-owners` | real estate tenant, module `properties`, `owner.manage` | `AgencyConnections.tsx` via `ownerPortalService` | `id`, `full_name`, portal flags |
| `POST /api/v1/owner-mandates` | real estate tenant, module `properties`, `owner_mandate.manage` | `AgencyConnections.tsx` via `ownerPortalService` | `id`, `status` |
| `GET /api/v1/real-estate/business-profile` | active user | `authSession.ts` | Business type, agency id and code |
| `POST /api/v1/auth/refresh` | refresh token | `agencyAuthService.ts:396` | New tokens |

Editing a property changes price only for roles named Tenant Owner, Owner, Tenant Admin, Admin, Sales Manager or Property Manager, and changes the minimum price and offer-hold settings only for the first four (`backend/app/routes/properties.py:401-406`). The registering agency owner is given the Tenant Owner role, and the own-properties tab is limited to the agency owner, so these checks pass.

## 3. CRM endpoints available to a paid agency but not used

No CRM route checks `business_type`. These are callable by a paid agency tenant subject to the stated permission and module. They read the agency tenant's own CRM tables, which are separate from the agency pipeline tables.

| Data | Endpoint | Auth | Frontend service | Used by paid workspace |
|---|---|---|---|---|
| Lead and deal totals, won revenue, pending / completed / overdue tasks, lead-status and deal-stage breakdown | `GET /api/v1/dashboard/summary` | active user only | none | No |
| Won / lost / open deals, won revenue, conversion rate, stage distribution, task breakdown, date filter | `GET /api/v1/reports/summary` | active user only | `reportService.getReportsSummary` | No |
| Deals | `GET /api/v1/deals/` | module `deals`, `deal.view` | `dealService.getDeals` | No |
| Pipelines and stages | `GET /api/v1/pipelines/` | `pipeline.view` | `pipelineService` | No |
| Activities and tasks | `GET /api/v1/activities/`, `/my-tasks` | module `activities`, `activity.view` | `activityService` | No |
| Staff users with role and status | `GET /api/v1/users/` | `user.view` | `userService.getUsers` | No |
| Role catalogue | `GET /api/v1/users/roles` | `user.view` | `userService.getRoles` | No |
| Property images | `/api/v1/properties/{id}/images` | module `properties`, `property.view/update/delete` | `propertyService.ts:227-323` | No |
| Buildings, projects | `/api/v1/buildings`, `/api/v1/projects` | modules `buildings`, `real_estate_projects` | existing services | No |

Not available to any tenant: `/api/v1/tasks/*` (Task Center) and `/api/v1/forecast/*`. Their routers are commented out in `backend/app/main.py:227, 229`.

## 4. Data with no read endpoint

The paid workspace cannot read these from the server at all. The frontend substitutes browser storage or in-memory state.

| Data | Write endpoint | Frontend substitute |
|---|---|---|
| Agency site visits | `POST /agency/site-visits/request` | `localStorage` activity store |
| Agency offers | `POST /agency/offers` | `localStorage` activity store and notifications |
| Rent and lease booking requests | `POST /agency/rental-booking-requests` | `localStorage` activity store |
| Shortlists | `POST /agency/shortlists` | React state, lost on reload |
| Agency team members | `POST /agency/team-members` | React state, lost on reload |
| Property owners | `POST /property-owners` | React state, lost on reload |
| Owner mandates | `POST /owner-mandates` | toast only |
| Booking agreement text | written by the company | `localStorage` shared with the company page in the same browser |

The activity store is `scuilone_agency_activity_<agencyId>` (`frontend/src/utils/agencyCollaborationView.ts:643-697`), capped at 100 entries per list.
