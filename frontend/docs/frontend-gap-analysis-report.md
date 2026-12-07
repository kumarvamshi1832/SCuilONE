# SCuilONE frontend gap analysis and implementation report

Date: 2026-12-05. Branch: `frontend-bavya` (nothing committed).

All changes are inside `frontend/`. No backend file was modified.

## 1. Backend functionality inventory

Source: the running backend's OpenAPI document (545 `/api` paths) and the route files.

| Area | Route file | Routes | Mounted in the running app |
|---|---|---|---|
| Sales targets | `sales_targets.py` | 4 | Yes |
| Webhooks (outgoing and GitHub/Jira inbound) | `webhooks.py` | 9 | Yes |
| Software meetings and calls | `software_meetings.py` | 9 | Yes |
| Software India GST | `software_tax.py` | 3 | Yes |
| Owner and finance portals | `finance_portals.py` | 17 | Yes |
| Platform operations | `platform_operations.py` | 66 | **No** |

In `backend/app/main.py` these `include_router` lines are commented out: `platform_admin_router`, `platform_operations_router`, `tasks_router`, `trash_router`, `forecast_router`, `email_logs_router`, `email_webhook_router`, `custom_fields_router`. Screens that depend on them receive 404 from the running backend.

## 2. Existing frontend inventory (before this work)

| Area | State found |
|---|---|
| Sales targets | Missing |
| Webhooks | Missing |
| Software meetings (staff and customer portal) | Missing |
| Software GST and tax | Missing |
| Owner and finance workflows | Mostly implemented (owner portal, owners console, agency commissions and connections, upgrade, lease escalation preview). Two gaps. |
| Platform operations | Every route has a method in `platformService.ts`. One had no screen: pending payments. |
| Other existing modules | Present. API calls that were not found are listed in section 9. |

## 3. Missing frontend files

Every file suggested for sales targets, webhooks, software meetings and GST was missing. All have now been created (section 5). The owner/finance and platform work needed no duplicate pages or services.

## 4. Existing files updated

| File | Change |
|---|---|
| `routes/AppRoutes.tsx` | Routes and short-URL redirects for the new modules |
| `utils/authRouting.ts` | New module roots |
| `config/industryConfig.ts` | New modules enabled for Software Company |
| `utils/modulePermissions.ts` | `sales_target.manage`, `webhook.manage` role defaults |
| `utils/extraModulePermissions.ts` | `activity.create` |
| `components/layout/DashboardLayout.tsx` | Sidebar items and menu groups |
| `components/software-delivery/lifecycleShared.tsx` | Optional `cancelLabel` on `Dialog` (default unchanged) |
| `pages/portal/CustomerPortalBuyerRequirements.tsx`, `.css` | Honors the portal experience profile: no "New Requirement" for post-booking-only customers; shows the agency contact |
| `services/customerPortalBuyerRequirementService.ts`, `types/customerPortalBuyerRequirement.ts` | Experience profile call and type |
| `pages/portal/CustomerPortalProjects.tsx`, `services/customerPortalSoftwareService.ts` | Customer-visible project meetings |
| `pages/owner/CrmOwnersConsole.tsx` | Optional mandate start and expiry dates |
| `pages/platform/PlatformBillingSubsPage.tsx` | "Awaiting Completion" payments view |

## 5. New files created (under `frontend/src/`)

- Types: `types/salesTarget.ts`, `types/webhook.ts`, `types/softwareMeeting.ts`, `types/softwareTax.ts`
- Services: `services/salesTargetService.ts`, `services/webhookService.ts`, `services/softwareMeetingService.ts`, `services/softwareTaxService.ts`
- Shared: `components/software-growth/growthShared.tsx`, `components/software-growth/SoftwareGrowth.css`
- Sales targets: `pages/sales-targets/SalesTargetsPage.tsx`, `TeamSalesTargetsPage.tsx`; `components/sales-targets/SalesTargetForm.tsx`, `SalesTargetTable.tsx`, `SalesTargetProgress.tsx`
- Webhooks: `pages/webhooks/WebhooksPage.tsx`; `components/webhooks/WebhookEndpointTable.tsx`, `WebhookForm.tsx`, `WebhookDeliveryHistory.tsx`, `WebhookTestDialog.tsx`, `WebhookSecretDialog.tsx`, `InboundWebhookPanel.tsx`
- Meetings: `pages/software/SoftwareMeetings.tsx`; `components/software-meetings/MeetingForm.tsx`, `CallOutcomeForms.tsx`, `MeetingTable.tsx`, `MeetingDetails.tsx`, `MeetingCalendar.tsx`, `MeetingReports.tsx`, `meetingData.ts`
- GST: `pages/software/SoftwareTaxSettings.tsx`; `components/software-tax/TaxProfileForm.tsx`, `GstStateSelector.tsx`
- Customer portal: `components/portal/PortalProjectMeetings.tsx`

## 6. API endpoint mappings

| Screen | Method and path |
|---|---|
| My targets | `GET /api/v1/sales-targets/my` |
| Team dashboard | `GET /api/v1/sales-targets/team-dashboard` |
| New target | `POST /api/v1/sales-targets/` |
| Bulk set and edit | `POST /api/v1/sales-targets/bulk` |
| Webhook list and create | `GET`, `POST /api/v1/webhooks/` |
| Test, rotate secret, disable | `POST /api/v1/webhooks/{id}/test`, `/rotate-secret`, `/disable` |
| Delivery history | `GET /api/v1/webhooks/{id}/deliveries` |
| GitHub and Jira setup | `POST /api/v1/webhooks/projects/{project_id}/inbound` |
| Meetings list and calendar | `GET /api/v1/software-meetings/` |
| Schedule, quick call, edit | `POST /api/v1/software-meetings/`, `POST /quick-call`, `PATCH /{id}` |
| Complete, cancel | `POST /api/v1/software-meetings/{id}/complete`, `/cancel` |
| Reports | `GET /api/v1/software-meetings/reports/weekly-by-user`, `/outcomes`, `/inactive-leads` |
| Customer project meetings | `GET /api/v1/customer-portal/software/projects/{project_id}/meetings` |
| GST settings | `GET /api/v1/software-tax/state-codes`, `GET`, `PUT /api/v1/software-tax/profile` |
| Portal buyer requirements | `GET /api/v1/customer-portal/experience-profile` |
| Owner mandate dates | `POST /api/v1/owner-mandates` (`starts_at`, `expires_at`) |
| Platform payments | `GET /api/v1/platform/subscriptions/pending-payments` (not mounted) |

New routes: `/:industry/sales-targets`, `/:industry/sales-targets/team`, `/:industry/webhooks`, `/:industry/software-meetings`, `/:industry/software-tax`.

## 7. Role and permission mappings

UI gating only; the backend stays authoritative and a 403 is shown on screen.

| Capability | Permission | Roles shown the UI |
|---|---|---|
| Own sales targets | signed in | All CRM roles |
| Create, bulk set, team dashboard | `sales_target.manage` | Tenant Owner/Admin, Manager |
| Webhooks and integrations | `webhook.manage` | Tenant Owner/Admin |
| View meetings and reports | `activity.view` | All CRM roles |
| Schedule and log calls | `activity.create` | All except Auditor |
| Edit, complete, cancel | `activity.update` | All except Auditor |
| Inactive-lead report | `lead.view` | All CRM roles |
| View GST profile | `software_invoice.view` | Existing frontend mapping: all except Operations |
| Edit GST profile | `industry_config.update` | Tenant Owner/Admin, or an explicit grant |
| Customer portal screens | portal token | The signed-in customer |
| Owner mandates | `owner_mandate.manage` | Unchanged |

Note: the database also grants `software_invoice.view` to Operations. The existing frontend mapping (and its test) excludes that role; it was left unchanged.

## 8. Completed modules

- Sales targets: create, bulk set, edit (through bulk upsert), own view, team dashboard, progress.
- Webhooks: create, list, test, rotate secret, disable, delivery history, GitHub/Jira setup.
- Software meetings: schedule, quick call, edit, complete with outcome and follow-up task, cancel, calendar, three reports, customer portal list.
- GST: state lookup, tax profile create and update, read-only view.
- Owner/finance: portal requirement scoping, mandate dates.
- Platform: pending-payments view (cannot work until the platform routers are mounted).

The four new staff modules are enabled for the Software Company industry only. Enabling another industry is a change in `industryConfig.ts`.

## 9. Incomplete items and reasons

### Limits of the backend APIs (not worked around)

- Sales targets: no update-by-id or delete.
- Webhooks: no edit, delete or re-enable; no read of inbound GitHub/Jira settings; no event list (the UI mirrors the backend constant). A test is queued for every active endpoint subscribed to the test event. Delivery needs the background worker.
- Meetings: no delete, single-record or "No Show" route; linked records and attendees are set only at creation.
- GST: no delete.
- Owners: no list routes for owners, mandates or payouts (the console keeps its existing browser cache); the owner portal has no mandate list.
- Platform: platform routers are not mounted.

### Existing modules: API calls with no frontend use found (not built)

Found by scanning URL literals in `frontend/src` against OpenAPI and spot-checked by search. This is not a behavioral audit of those screens.

| Area | Unused API |
|---|---|
| Software estimates | Discount approvals: pending list, request, approve, reject |
| Reports | `/reports/software/` pipeline, estimates-conversion, contract-value, project-profitability, invoice-ageing |
| Buildings and projects | `generate-units`, `release-for-sale`, building summary, project summary |
| Property offers | Offer thread, walk-in response |
| Rentals | Settlement preview, settlement by id |
| Matching | `property-matches/nearby-budget/{requirement_id}` |
| Time tracking | `reject-billing` |
| Customer portal | Booking request `confirm` and `confirmation-status` |
| Chat | Attachment upload (staff and portal) |
| Auth | `change-temporary-password`, `accept-invitation` |
| Subscription | `current`, `activate`, payment `approve`; `/billing/profile` alias |
| Dashboard | `GET /dashboard/summary` |
| Platform | `tenants/{id}/convert-business-type` (this one is mounted) |
| Import and export | `/import-export/*` is unused; the frontend imports and exports in the browser through record APIs |

Not meant to be called by this UI: the GitHub/Jira inbound receivers and `/public/leads/{tenant_slug}`. `POST /tenants/` and `/auth/industries`, `/auth/unified-login` were also not found in use.

## 10. TypeScript, build and test results

| Check | Result |
|---|---|
| TypeScript | 0 errors after the build fix below. The module work added none to the 77 that existed. |
| `npm run build` | Passes after the build fix below (run with the output folder redirected outside the project) |
| Frontend test files | 22 of 22 pass |
| Request contract check | 25 new service calls match method, path, query and body fields in OpenAPI |
| Browser check | New staff screens and the portal requirements notice rendered in a temporary harness with sample responses (since removed); create/complete/save payloads and 403/role states checked |

Not verified: a signed-in session against the live backend (the browser pane was signed out, and no live data was created or changed); the owner mandate date fields, platform payments view, portal project meetings list, bulk target form, quick call, meeting edit, and the webhook rotate and disable dialogs were type-checked and built but not clicked through.

### Build fix (done after the module work)

The 77 errors came from older files restored from the 17 November stash, which import service functions the current code does not have. 28 of those files were not loaded by the app. With approval, they were moved (not deleted) to `E:\SCuilONE-recovery-2026-12-04\moved_nov17`, which holds the list in `moved_files.txt`. Identical copies are also on branch `recovery/nov17-original-work`. `utils/serverDate.ts` and `utils/extraModulePermissions.ts` came from the same restore but are in use, so they stayed.

## 11. Backend unchanged

SHA-256 of 456 backend files (excluding `venv`, caches and logs) taken before the first change matches the final state. `git status` still lists backend changes that were already uncommitted when this work started.
