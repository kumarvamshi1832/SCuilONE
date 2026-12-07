# Paid Agency Workspace: Frontend Gap Report

Date: 2026-12-04. Stage 2 of the Paid Agency dashboard completion task. Field tables are in `PAID_AGENCY_FIELD_AUDIT.md`.

## Summary

The audit found 47 gaps. They fall into four groups, and the group decides what can be done under the current constraints (no backend changes, no changes to Free).

| Group | Count | Can be done now? |
|---|---|---|
| A. Frontend-only, in paid-only code | 13 | Yes |
| B. Frontend-only, in code shared with Free | 14 | Only behind the paid boundary, or with a decision to change Free too |
| C. Needs a backend change | 20 | No, backend is out of scope |
| D. No backend data exists | listed below | No |

"Test evidence" for every gap at this stage is code reading only. Nothing has been run against a live paid tenant yet. Browser verification belongs to Stage 6.

Priority: P1 affects correctness or blocks daily work, P2 is missing information a broker needs, P3 is polish.

## Group A: frontend-only, paid-only code

| ID | Pri | Gap | Backend source | Frontend location | Missing implementation | Recommended correction |
|---|---|---|---|---|---|---|
| A1 | P1 | Paid site-visit merge reads keys that do not exist and drops keys that do | `GET /api/v1/site-visits/`, `SiteVisitResponse` (`backend/app/schemas/site_visit.py:51-69`) | `AgencySiteVisitsOffers.tsx:413-471`, `AgencyDashboard.tsx:380-409` | Reads `property_id`, `property_name`, `buyer_name`, `company_approval_status`, `agency_feedback` (never returned). Drops `outcome`, `follow_up_required`, `follow_up_date`, `assigned_to` | Type the rows. Show outcome and follow-up. Label these rows as own-CRM visits. Hide "Record visit outcome", which posts to an endpoint that only accepts partner visits |
| A2 | P1 | Paid offers merge reads the wrong connection key | `GET /api/v1/property-offers/`, `CompanyPropertyOfferResponse` (`backend/app/schemas/property_offer.py:25-61`) | `AgencySiteVisitsOffers.tsx:616-633` | Reads `connection_id` (real key `agency_connection_id`), `property_name`, `counter_price` (not returned). Drops `expires_at`, `version_number`, `offer_type`, `responded_at` | Type the rows, fix the key, show expiry and version, stop reading keys that are not returned |
| A3 | P1 | Permission errors on the two paid calls look like empty lists | same two endpoints | `AgencySiteVisitsOffers.tsx:219-222`, `AgencyDashboard.tsx:318` | `.catch(() => ({ data: [] }))` | Keep the page working but show a notice when the call is refused |
| A4 | P1 | Owner and mandate error messages are lost | `POST /api/v1/property-owners`, `/owner-mandates` | `ownerPortalService.ts:181-197`, `AgencyConnections.tsx:276, 311` | The service rethrows `Error(detail)`; the page reads `err.response.data.detail`, so the user always sees the generic fallback | Read `err.message` as well |
| A5 | P2 | Own properties: no images | `/api/v1/properties/{id}/images`; service functions exist in `propertyService.ts:227-323` | `AgencyOwnPropertiesTab.tsx` | Nothing is imported or rendered | Add image upload, list and primary selection, reusing the existing service functions |
| A6 | P2 | Own properties: no detail view | `PropertyResponse` | `AgencyOwnPropertiesTab.tsx:607-671` | Description, postal code, deposit, lease terms, minimum price, created and updated dates are visible only in the edit form or nowhere | Add a read-only detail drawer |
| A7 | P2 | Own properties: fields with no input | `PropertyCreate` / `PropertyUpdate` | form at `AgencyOwnPropertiesTab.tsx:811-1260` | No inputs for `country`, `developer_name`, `require_owner_approval`, `hold_on_offer_acceptance`, `offer_hold_hours` | Add the inputs. `assigned_to` and `building_id` are listed separately as A8 |
| A8 | P3 | Own properties: no assigned agent or building picker | `GET /api/v1/users/`, `GET /api/v1/buildings` | same form | No picker | Add only after confirming in the browser that the paid owner passes `user.view` and `building.view` |
| A9 | P2 | Own properties capped at 100 rows | `skip` and `limit` supported (`backend/app/routes/properties.py:278`) | `AgencyOwnPropertiesTab.tsx:157-161` | No paging; summary counts are capped too | Page through results |
| A10 | P2 | Mandate optional fields have no inputs | `starts_at`, `expires_at`, `termination_notice_days`, `agreement_text` (`backend/app/schemas/finance_portals.py:80-83`) | `AgencyConnections.tsx:1115-1179` | Not in the modal | Add the four inputs |
| A11 | P3 | Owner PAN and payout details have no inputs; password has no length check; toast ignores `portal_enabled` | `backend/app/schemas/finance_portals.py:65-71` | `AgencyConnections.tsx:1045-1085, 272` | Not in the modal | Add inputs, a 12-character check, and an accurate toast. PAN and payout details are write-only on the backend, so nothing sensitive is displayed back |
| A12 | P2 | Paid dashboard shows no own-CRM operations data | `GET /api/v1/reports/summary` (service `reportService.getReportsSummary` exists), `GET /api/v1/properties` | `AgencyDashboard.tsx` | Pending and overdue tasks, open / won / lost deals, won revenue, conversion rate, stage distribution, own-property counts are never requested | Add a paid-only "Own CRM" section, clearly separated from the collaboration pipeline. Show it only when the calls succeed |
| A13 | P2 | Paid navigation is the Free navigation | see `PAID_AGENCY_NAVIGATION_AUDIT.md` | `AgencyLayout.tsx:407-472` | Own properties and owners/mandates are hidden inside other pages; "Upgrade Plan" is shown to paid users | Paid-only grouping and labels |

## Group B: frontend-only, in code shared with Free

These fixes are frontend-only, but the code serves both workspaces. Under the rule that Free must not change, each one is either gated to paid or left alone. Items marked "defect" are bugs that also affect Free today.

| ID | Pri | Gap | Frontend location | Recommended correction |
|---|---|---|---|---|
| B1 | P2 | Dashboard discards lead status, so there is no qualified-lead count | `AgencyDashboard.tsx:314, 565` | Count by status from the list already loaded |
| B2 | P3 | Dashboard does not show suspended / terminated connections or active team count | `AgencyDashboard.tsx:116-119` | Add to the connections tile |
| B3 | P3 | Summary type drift: `agency_code` declared but never returned, `can_manage_independent_crm` returned but not declared | `types/agencyWorkflow.ts:6-28` | Correct the type |
| B4 | P2 | Requirement `max_area`, `lease_duration_months`, `lock_in_months` have no form field or display | `AgencyRequirementsMatches.tsx:63-76` | Add fields; matching already uses `max_area` |
| B5 | P2 | Lead detail hides budget, bedrooms, area and status of nested requirements, plus shortlist count and consent time | `AgencyLeads.tsx:783-791` | Show them in the detail view |
| B6 | P3 | Match `security_deposit` is returned but untyped and not shown; `source_type` unused | `types/agencyWorkflow.ts:182-209`, `AgencyRequirementsMatches.tsx:1094-1178` | Add to the type and the match card |
| B7 | P2 | Shared properties table omits address, state, bedrooms, area and deposit | `AgencySharedProperties.tsx:713-755` | Add columns or a detail view |
| B8 | P2 | City filter fires on every keystroke against an exact-match backend filter (defect) | `AgencySharedProperties.tsx:158, 638-642` | Debounce, or build a city dropdown from loaded rows |
| B9 | P2 | Agreement view shows only sale commission; prints `%` for non-percentage structures (defect) | `AgencyConnections.tsx:885, 910-913` | Render sale, rent and lease terms with the correct unit |
| B10 | P1 | Counterproposal sends only sale terms even when rent or lease is permitted (defect) | `AgencyConnections.tsx:380-399, 952-967` | Carry rent and lease terms forward. Backend validation of the counterproposal payload was not read, so this needs a browser check first |
| B11 | P2 | Booking list drops buyer contact, property unit, references, agency name and agency notes | `utils/agencyBookingSync.ts:35-65`, `AgencyBookings.tsx:1704` | Map and show them; use `request_reference` in place of sliced UUIDs |
| B12 | P1 | Server booking status can be overridden by a client derivation; "Completed" is a client invention and cancelled bookings become "Rejected" (defect) | `agencyBookingSync.ts:96-104`, `agencyCollaborationView.ts:940-990, 1138` | Prefer `booking_status` from the list. This touches status derivation next to financial logic, so it needs explicit approval |
| B13 | P2 | `accepted_offer_id` is never sent when booking from an accepted offer | `AgencyBookings.tsx:707-718` | Send it when the prefill carries an offer id. For "Accept & Book" on a counter-offer the tracked id is the original offer, so this needs care |
| B14 | P2 | "Counter Price" label appears on accepted and rejected offers (defect) | `AgencySiteVisitsOffers.tsx:601, 1648` | Show it only for counter-offer events |

Also in shared code, lower priority: offer `terms` stored but not rendered; installment notes not shown; installment link missing from the payment ledger table; customer-brokerage form sends percentage only and cannot succeed for a Free agency because it omits `connection_id`; optional requirement fields cannot be cleared; `AgencyLeadsRequirements.tsx` (1,484 lines) is not routed or imported anywhere.

## Group C: needs a backend change (out of scope, listed for approval later)

| ID | Pri | Gap | What the backend lacks |
|---|---|---|---|
| C1 | P1 | Site visits list is browser-local | No `GET` for visits by `source_agency_id`. Another browser, a cleared cache or a teammate's login shows nothing |
| C2 | P1 | Offers list is browser-local | No `GET` for offers by `source_agency_id` |
| C3 | P1 | Rent and lease booking requests are browser-local; escalation inputs are dropped | No `GET`; service does not store escalation fields |
| C4 | P1 | Agreement text is not served to the agency | Not in the booking request serializer. The buyer signs without seeing the terms unless the company used the same browser |
| C5 | P1 | Paid team members cannot sign in | `add_agency_team_member` creates no CRM user, and agency login rejects paid agencies. CRM-created staff are not counted as agency members |
| C6 | P1 | No team list | No `GET` for agency members; no update or deactivate |
| C7 | P1 | No owner or mandate list | Only create endpoints. The owner table is lost on reload and owner approval of a mandate is invisible |
| C8 | P2 | Commission items lack most columns | Serializer returns 7 keys; booking link, structure, rate, gross, deductions, approved and paid dates are omitted |
| C9 | P2 | Shortlist state is unreadable | No `GET`; no status change; no removal |
| C10 | P2 | Own-agency matches cannot be shortlisted or visited | Connection id is required by both schemas |
| C11 | P2 | Assigned agent is stored but never returned or editable | Lead and booking request serializers omit it |
| C12 | P2 | Signature name and time, booking date, payment date and notes are not returned | Serializers omit them |
| C13 | P2 | Confirmed-bookings count | The summary counts bookings of every status |
| C14 | P2 | Shared properties lack price period, bathrooms, images and created date | Serializer omits them; rent is always labelled `/mo` |
| C15 | P2 | Paid CRM visit and offer rows have no property or client names | CRM response schemas omit them |
| C16 | P2 | Task Center and Forecast are disabled | Routers commented out in `backend/app/main.py:227, 229` |
| C17 | P3 | Suspension and termination reasons | Not serialized |
| C18 | P3 | Lead email, phone and notes cannot be cleared; client type has no column | Service treats null as "not sent" |
| C19 | P3 | Installment frequency | No column; the tile always shows "—" |
| C20 | P3 | Visit approval is keyed by property, not by visit | Notifications carry no visit id |

## Group D: no backend data exists

These items from the checklist have no model, column or endpoint. They are not gaps that can be closed by wiring.

- Leads: follow-up date, related property, activity history, lead-level interest, budget and preferred location (these exist only on requirements).
- Properties: documents, verification status, listing source, draft and inactive states.
- Site visits: agency-side assigned agent, follow-up on partner visits.
- Offers and bookings: seller or owner details, server-side payment status.
- Payments: evidence file upload (only a reference text exists).
- Commissions: history (only notifications exist).

## Security observations

These are reported, not changed.

1. `require_paid_agency` is defined (`backend/app/core/agency_auth.py:272`) but no route uses it. Paid-only data is protected by tenant-scoped CRM endpoints with their own permission checks, so this is not an open hole, but no agency endpoint enforces a paid entitlement.
2. `/api/v1/agency/*` endpoints check only `require_agency_actor`. In paid mode any active staff user of the agency tenant can submit bookings, payment evidence and commissions, whatever their CRM role.
3. `POST /api/v1/rentals/lease-escalation/preview` has no authentication dependency (`backend/app/routes/finance_portals.py:117`). It is a pure calculation and reads no data.
4. The frontend redirect in `ProtectedRoute.tsx:180` is a routing convenience. The backend remains the authority for every CRM endpoint.
