# Paid Agency Workspace: Field-Level Audit

Date: 2026-12-04. Branch: `frontend-bavya`. Stage 0 and Stage 1 of the Paid Agency dashboard completion task.

This audit was done by reading code. No endpoint was called and no file was changed. Items that depend on database rows or runtime behaviour are listed under "Not verified" at the end.

## 1. How the paid workspace is built

The paid workspace is not a separate application. Free External Collaboration and the Paid Agency workspace run on the same routes, the same layout and the same page components.

| Aspect | Where | What it does |
|---|---|---|
| Routes | `frontend/src/routes/AppRoutes.tsx:554-569` | 12 routes under `/agency/*`, used by both modes |
| Layout and sidebar | `frontend/src/components/agency/AgencyLayout.tsx:407-472` | One navigation list for both modes |
| Paid login | CRM `/login` | A tenant with `business_type = "real_estate_agency"` signs in as normal CRM staff |
| CRM token reuse | `frontend/src/services/agencyAuthService.ts:26-89` | `agencyApiClient` sends the CRM `access_token` when no dedicated agency token is present |
| Paid boundary in pages | `operating_mode === "paid_tenant" && !hasDedicatedAgencyToken()` | Used in `AgencyDashboard.tsx:306`, `AgencySiteVisitsOffers.tsx:208`, `AgencyConnections.tsx:101`, `AgencySharedProperties.tsx:195-204` |
| Landing page | `frontend/src/utils/authRouting.ts:251-276` | Tenant admins and agency owners/admins of an agency tenant go to `/agency/dashboard` |
| CRM pages blocked | `frontend/src/components/layout/ProtectedRoute.tsx:180` | A session whose destination is `/agency/dashboard` is redirected away from every CRM route |
| Backend actor | `backend/app/core/agency_auth.py:115-269` | `require_agency_actor` accepts a free agency token or a paid CRM staff token and resolves the agency from the tenant |

Three consequences follow from this.

1. Any change to an agency page or to the layout changes Free unless it sits behind the paid boundary.
2. A paid agency owner cannot open any CRM module page (leads, deals, tasks, reports, payments, users). The redirect in `ProtectedRoute.tsx:180` sends them back to the agency dashboard.
3. The paid-only code today is small: one extra call on the dashboard, two on site visits and offers, the own-properties tab, and the owner and mandate actions on the connections page.

### Paid-only code that exists today

| Feature | File | Gate |
|---|---|---|
| Own-tenant site visits merged into the dashboard | `AgencyDashboard.tsx:306-319` | paid boundary |
| Own-tenant site visits and offers merged into lists | `AgencySiteVisitsOffers.tsx:208-223` | paid boundary |
| Own Agency Properties tab (`/agency/properties?tab=own`) | `AgencySharedProperties.tsx:193-254`, `AgencyOwnPropertiesTab.tsx` | paid boundary, role `agency_owner`, verified tenant, property permissions |
| Register owner, create mandate | `AgencyConnections.tsx:641-699` | paid boundary and `owner.manage` / `owner_mandate.manage` |
| Properties loaded for the mandate picker | `AgencyConnections.tsx:172` | paid boundary |

## 2. Classification terms

Each field uses one of these: Implemented, Backend exists / frontend field missing, Backend exists / frontend mapping missing, Frontend exists / backend field missing, API does not expose, Not displayed, Displayed not editable, Editable not persisted, Blocked by permissions, Not implemented.

"Mode" says which workspace the code path serves: Paid, or Shared (both Free and Paid).

## 3. Dashboard and sales pipeline

Endpoint: `GET /api/v1/agency-dashboard/summary` (`backend/app/routes/agency_workflow.py:79`, service `backend/app/services/agency_workflow.py:167-202`). Type: `AgencyDashboardSummary` in `frontend/src/types/agencyWorkflow.ts:6-28`. Component: `frontend/src/pages/agency/AgencyDashboard.tsx`.

| Field | Backend source | Response key | Component | Classification | Mode |
|---|---|---|---|---|---|
| Total leads | count of `AgencyLead` | `pipeline.leads` | `:740` | Implemented | Shared |
| Qualified leads | `AgencyLead.status` | `GET /agency/leads` → `items[].status` | loaded at `:314`, status unused | Not displayed | Shared |
| Active requirements | `AgencyRequirement.status = Active` | `pipeline.active_requirements` | `:750` | Implemented | Shared |
| Shortlisted properties | `AgencyShortlist` | `pipeline.shortlists` | `:772` | Implemented | Shared |
| Site visits | `SiteVisit.source_agency_id` | `pipeline.site_visits` | `:782` | Implemented (total only) | Shared |
| Offers | `PropertyOffer.source_agency_id` | `pipeline.offers` | `:796` | Implemented (total only) | Shared |
| Booking requests | `AgencySaleBookingRequest` | `pipeline.sale_booking_requests` | `:812` | Implemented | Shared |
| Confirmed bookings | `Booking.source_agency_id`, no status filter | `pipeline.confirmed_or_pending_bookings` | `:806`, labelled "Bookings" | API does not expose a confirmed-only count | Shared |
| Shared properties total | authorised inventory | `authorized_inventory_count` | `:764` | Implemented | Shared |
| Active shared listings | shared property `status` | `GET /agency/shared-properties` | `:558-562` | Implemented | Shared |
| Own properties: total, available, reserved, closed | `Property` rows of the agency tenant | `GET /api/v1/properties` | not on the dashboard | Not displayed | Paid |
| Inactive properties | `Property.status = "Inactive"` (allowed values: Available, Reserved, Sold, Rented, Leased, Inactive; `backend/app/schemas/property.py:21`) | `GET /api/v1/properties` | not on the dashboard | Not displayed | Paid |
| Draft properties | no "Draft" status exists | none | none | Not implemented | Paid |
| Connections active / pending | `CompanyAgencyConnection.status` | `connections.active`, `.pending` | `:679-680` | Implemented | Shared |
| Connections total / suspended / terminated | same | `connections.total`, `.suspended`, `.terminated` | used only for change detection (`:116`) | Not displayed | Shared |
| Active team members | `AgencyMember.status = Active` | `team_members_active` | not on the dashboard | Not displayed | Shared |
| `can_manage_independent_crm` | derived | returned by the summary | missing from the TS type | Backend exists / frontend field missing | Shared |
| `agency_code` | not in the summary | absent | declared in the TS type | Frontend exists / backend field missing | Shared |
| Pending and overdue tasks | CRM `Activity` rows | `GET /api/v1/dashboard/summary`, `GET /api/v1/reports/summary` | not used in any agency page | Not displayed | Paid |
| Deal value, won / lost / open deals, won revenue | CRM `Deal` rows | `GET /api/v1/reports/summary` | not used | Not displayed | Paid |
| Stage distribution, lead conversion rate | CRM `Deal`, `Lead` rows | `GET /api/v1/reports/summary` | not used | Not displayed | Paid |
| Commission totals | commission entries | `GET /api/v1/agency/commissions/summary` | `:820-826`, `:1186-1250` | Implemented (`by_payer` not displayed) | Shared |
| Upcoming appointments | no agency list endpoint | none | `:963`, read from browser storage | API does not expose | Shared |
| Token and installment status | `GET /agency/bookings/{id}/payment-summary` | amounts from the API | `:1259-1404`; which bookings appear depends partly on browser storage | Implemented with a browser-storage dependency | Shared |

Important distinction: the CRM `Lead`, `Deal` and `Activity` tables are separate from `AgencyLead`, `AgencyRequirement` and `AgencyShortlist`. The agency leads page does not write to the CRM leads table. CRM figures and agency pipeline figures are different numbers and must not be merged.

## 4. Property management

### 4.1 Shared properties (Shared)

Endpoint: `GET /api/v1/agency/shared-properties` (`backend/app/routes/agency_collaboration.py:776`, serializer `backend/app/services/agency_collaboration.py:1175-1198`). Type: `AgencySharedProperty` in `frontend/src/types/agency.ts:234-260`. Component: `frontend/src/pages/agency/AgencySharedProperties.tsx` (table at `:713-755`).

| Field | Response key | Component | Classification |
|---|---|---|---|
| Identification | `property_id` | row key only | Not displayed |
| Title, unit, type, listing type | `name`, `unit_number`, `property_type`, `listing_type` | `:730-743` | Implemented |
| Price, currency | `price`, `currency` | `:748` | Implemented |
| Price period | not returned (`Property.price_frequency` exists) | `:749` always prints `/mo` | API does not expose |
| Security deposit | `security_deposit` | none | Not displayed |
| City | `city` | `:752` | Implemented |
| Address, state | `address`, `state` | none | Not displayed |
| Bedrooms | `bedrooms` | none | Not displayed |
| Bathrooms | not returned | typed only | API does not expose |
| Area, unit | `area`, `area_unit` | none | Not displayed |
| Status | `status` | `:754` | Implemented |
| Listing source | `company_name`, `connection_id` | `:737` | Implemented |
| Images, description, created date | not returned | none | API does not expose |
| Owner details, assigned agent | not returned (company data) | none | API does not expose |
| Documents, verification status | no model support | none | Not implemented |

### 4.2 Own properties (Paid)

Endpoints: `GET/POST/PATCH/DELETE /api/v1/properties` (`backend/app/routes/properties.py`, schema `backend/app/schemas/property.py:146-184`). Type: `frontend/src/types/property.ts:50-94`. Component: `frontend/src/components/agency/AgencyOwnPropertiesTab.tsx`. Reference for fields the app already renders: `frontend/src/pages/properties/Properties.tsx`.

| Field | Schema key | Agency tab | CRM page | Classification |
|---|---|---|---|---|
| Title, unit, type, listing type | same | table and form | yes | Implemented |
| Price, frequency, currency | same | table and form | yes | Implemented |
| Area, unit, bedrooms, bathrooms | same | table and form | yes | Implemented |
| Status | `status` | table and form | yes | Implemented |
| City, state, address | same | table and form | yes | Implemented |
| Postal code | `postal_code` | form only | shown | Not displayed |
| Description | `description` | form only | shown | Not displayed |
| Security deposit, min and max term | same | form only | — | Not displayed |
| Minimum acceptable price | same | form only | form | Not displayed |
| Owner name | `owner_name` (free text) | table and form | yes | Implemented |
| Country | `country` | no input, defaults to India | input | Backend exists / frontend field missing |
| Developer | `developer_name` | no input | input | Backend exists / frontend field missing |
| Owner approval, offer hold, hold hours | `require_owner_approval`, `hold_on_offer_acceptance`, `offer_hold_hours` | no inputs; new rows always false / false / 48 | inputs | Backend exists / frontend field missing |
| Assigned agent | `assigned_to` | none | input and display | Backend exists / frontend field missing |
| Building / project | `building_id` | preserved on edit only | picker | Backend exists / frontend field missing |
| Images | `/api/v1/properties/{id}/images` | none | upload, list, reorder | Backend exists / frontend field missing |
| Created by, created, updated | same | none | — | Not displayed |
| Listing source, verification status, documents | no model support | none | none | Not implemented |

The tab has no detail view, and it requests `limit: 100` with no paging (`AgencyOwnPropertiesTab.tsx:157`), which also caps its summary counts.

### 4.3 Owners and mandates (Paid)

Endpoints: `POST /api/v1/property-owners`, `POST /api/v1/owner-mandates` (`backend/app/routes/finance_portals.py:302-372`). There is no endpoint that lists or returns owners or mandates to staff. Component: `frontend/src/pages/agency/AgencyConnections.tsx`.

| Field | Backend | Component | Classification |
|---|---|---|---|
| Owner name, email, phone | accepted on create; response returns `id`, `full_name` | modal `:1045-1073` | Implemented (create only) |
| Owner list | no list endpoint | table holds only owners created in this page session | API does not expose |
| Owner PAN, payout details | accepted on create, never returned | no input | Backend exists / frontend field missing |
| Owner portal password | accepted, minimum 12 characters | input with no length check | Implemented (validation missing) |
| `portal_enabled`, `email_error` | returned on create | toast uses `email_sent` only | Backend exists / frontend mapping missing |
| Mandate fee type and value, collection authority | accepted on create | `:1145-1179` | Implemented |
| Mandate start, expiry, notice days, agreement text | accepted on create | no inputs | Backend exists / frontend field missing |
| Mandate status, owner approved at | status returned on create only | toast only | API does not expose |
| Existing owner picker | no list endpoint | owner id must be pasted | API does not expose |

### 4.4 Connections and agreements (Shared)

Every serialized key is present in the TS types. The gaps are display gaps.

| Field | Component | Classification |
|---|---|---|
| Company, status, permissions, sharing scope, activation, expiry, notice days | `AgencyConnections.tsx:500-542` | Implemented |
| Start date, post-termination policy, suspended at, terminated at | none | Not displayed |
| Suspension and termination reasons | not serialized | API does not expose |
| Agreement version, signatures, text, change summary, effective dates | `:889-941` | Implemented |
| Rent and lease commission terms | only `.sale` is read (`:885`, `:910-913`) | Not displayed |
| Responsibilities, acceptance timestamps | none | Not displayed |
| Counterproposal terms | only sale percentage and summary editable (`:952-967`) | Displayed not editable |

## 5. Leads and clients (Shared)

Endpoints: `POST/GET/PATCH/DELETE /api/v1/agency/leads`. Model `AgencyLead` (`backend/app/models/agency_workflow.py:31-57`), serializer `backend/app/services/agency_workflow.py:345-370`. Component: `frontend/src/pages/agency/AgencyLeads.tsx`.

| Field | Response key | Component | Classification |
|---|---|---|---|
| Name | `full_name` | form, table, detail | Implemented |
| Email, phone | `email`, `phone` | form, table, detail | Editable not persisted when cleared |
| Lead source | `source` | form, table, detail | Implemented; client type is encoded inside it |
| Client type (buyer / tenant) | no column | form, table | Frontend exists / backend field missing |
| Lead status | `status` | form, table, detail | Implemented |
| Assigned agent | `assigned_actor_id` stored, not serialized | none | API does not expose |
| Notes | `notes` | form, detail | Editable not persisted when cleared |
| Consent | `customer_consent_given` | form, table, detail | Implemented |
| Consent timestamp | `customer_consent_given_at` | none | Not displayed |
| Requirement details | `requirements[]` | chips show type, property type, locality only (`:783-791`) | Partly not displayed |
| Interest, budget, preferred location | on requirements only, in `requirements[]` | not shown on the lead | Not displayed |
| Shortlist count | `shortlists_count` | none | Not displayed |
| Updated at | `updated_at` | none | Not displayed |
| Follow-up date | no column | none | Not implemented |
| Related property | no column | none | Not implemented |
| Activity history | no table or endpoint | none | Not implemented |

## 6. Requirements and matching (Shared)

Endpoints: `GET/POST/PATCH/DELETE /api/v1/agency/requirements`, `GET /api/v1/agency/requirements/{id}/matches`, `POST /api/v1/agency/shortlists`. Component: `frontend/src/pages/agency/AgencyRequirementsMatches.tsx`.

| Field | Response key | Component | Classification |
|---|---|---|---|
| Transaction type, property type, city, locality, bedrooms | same | form, list, detail | Implemented |
| Budget range | `min_budget`, `max_budget` | form, list, detail | Implemented |
| Minimum area | `min_area` | form, list, detail | Implemented |
| Maximum area | `max_area` | none | Backend exists / frontend field missing |
| Lease duration, lock-in | `lease_duration_months`, `lock_in_months` | none | Backend exists / frontend field missing |
| Amenities | `preferred_amenities` | form, detail | Implemented (not used by matching) |
| Status, notes | same | form, detail | Implemented |
| Revision number | `revision_number` | detail header | Displayed not editable (by design) |
| Revision history | not serialized | none | API does not expose |
| Updated at | `updated_at` | none | Not displayed |
| Match score, status, reasons | `match_score`, `match_status`, `match_reasons` | `:1100-1205` | Implemented |
| Match property fields | name, unit, type, price, city, bedrooms, area | `:1095-1178` | Implemented |
| Match security deposit | `security_deposit` | missing from the TS type | Backend exists / frontend mapping missing |
| Match source type | `source_type` | not read | Not displayed |
| Match image | not returned | placeholder always | Frontend exists / backend field missing |
| Shortlist status | no list endpoint | React state, lost on reload | API does not expose |
| Shortlist notes | accepted on create | never sent | Backend exists / frontend field missing |
| Remove from shortlist | no endpoint | none | Not implemented |
| Shortlist or visit own-agency matches | backend requires a connection id | buttons disabled | Not implemented (Paid) |

## 7. Site visits

Agency endpoints: `POST /api/v1/agency/site-visits/request`, `POST /api/v1/agency/site-visits/{id}/feedback`. There is no endpoint that lists an agency's site visits. Component: `frontend/src/pages/agency/AgencySiteVisitsOffers.tsx`.

The visits tab is built from the browser-local activity store (`frontend/src/utils/agencyCollaborationView.ts:643-697`, key `scuilone_agency_activity_<agencyId>`, capped at 100 entries).

| Field | Backend column | Where the UI gets it | Classification | Mode |
|---|---|---|---|---|
| Client | `agency_lead_id`, `customer_name` | browser storage | API does not expose | Shared |
| Property | `property_id` | browser storage, enriched from shared properties | API does not expose | Shared |
| Scheduled date and time | `scheduled_start`, `scheduled_end` | browser storage; a company reschedule is never seen | API does not expose | Shared |
| Visit status | `status` | browser storage and notifications | API does not expose | Shared |
| Approval status | `company_approval_status` | browser storage and notifications, keyed by property | API does not expose | Shared |
| Agency feedback, interest level | `agency_feedback`, `interest_level` | browser storage after submit | API does not expose | Shared |
| Visit instructions, company feedback | columns exist | notification text only | API does not expose | Shared |
| Assigned agent | no agency-side column | none | Not implemented | Shared |
| Follow-up | not accepted by the agency feedback schema | none | Not implemented | Shared |

Paid mode adds `GET /api/v1/site-visits/` (`backend/app/routes/site_visits.py:267`, schema `backend/app/schemas/site_visit.py:51-69`). It returns only the agency tenant's own CRM visits, because agency-requested visits are stored under the partner company's tenant.

| Field | In the CRM response | Paid merge (`AgencySiteVisitsOffers.tsx:413-471`) | Classification |
|---|---|---|---|
| Status, scheduled start and end, buyer feedback, interest level, cancellation reason | yes | used | Implemented |
| Outcome | `outcome` | dropped | Not displayed |
| Follow-up required, follow-up date | yes | dropped | Not displayed |
| Assigned to | `assigned_to` | dropped | Not displayed |
| Property id and name | no | read, always undefined | API does not expose |
| Client name | no | read, always undefined | API does not expose |
| Approval status, agency feedback | no | read, always undefined | API does not expose |

## 8. Offers and bookings

### 8.1 Offers

Agency endpoint: `POST /api/v1/agency/offers`. There is no endpoint that lists an agency's offers. The offers tab is built from browser storage and notifications.

| Field | Backend column | Where the UI gets it | Classification | Mode |
|---|---|---|---|---|
| Offer amount, property, buyer | `offered_price`, `property_id`, `customer_name` | browser storage | API does not expose | Shared |
| Negotiated / counter amount | child offer row | notification payload; mislabelled on accepted and rejected offers | API does not expose | Shared |
| Status | `status` | derived from notification type | API does not expose | Shared |
| Validity | `expires_at`; `expires_in_hours` accepted on create | no input, always 72 hours | Backend exists / frontend field missing | Shared |
| Terms | `terms` | stored locally, not rendered | Not displayed | Shared |
| Version | `version_number` returned on create | none | Not displayed | Shared |
| Seller / owner | none | company name only | Not implemented | Shared |

Paid mode adds `GET /api/v1/property-offers/` (own-tenant offers only). The merge at `AgencySiteVisitsOffers.tsx:616-633` reads `connection_id`, `property_name` and `counter_price`, none of which exist in the response; the real connection key is `agency_connection_id`. It drops `expires_at`, `hold_expires_at`, `version_number`, `offer_type`, `submitted_by_side` and `responded_at`. A permission error is swallowed and shown as an empty list.

### 8.2 Sale booking requests (Shared)

Endpoint: `GET /api/v1/agency/sale-booking-requests` (serializer `backend/app/services/agency_buyer_contacts.py:442-528`). Type: `AgencySaleBookingRequestRecord` (`frontend/src/types/agencyWorkflow.ts:297`). Component: `frontend/src/pages/agency/AgencyBookings.tsx`, mapping in `frontend/src/utils/agencyBookingSync.ts`.

| Field | Response key | Component | Classification |
|---|---|---|---|
| Property name, city | `property.name`, `property.city` | shown | Implemented |
| Property unit, status | `property.unit_number`, `property.status` | dropped in the mapping | Backend exists / frontend mapping missing |
| Buyer name | `buyer.name` | shown | Implemented |
| Buyer email, phone, alternate phone, address | `buyer.*` | entered in the form, never shown again | Not displayed |
| Assigned agency | `agency.{id,name,contact_name}` | none | Not displayed |
| Assigned agent | stored, not serialized | none | API does not expose |
| Linked offer | `accepted_offer_id` accepted on create | never sent | Backend exists / frontend mapping missing |
| Proposed price, agreed price | same | shown | Implemented |
| Booking amount (provisional, confirmed) | `booking_amount`, `confirmed_booking_amount` | shown | Implemented |
| Request status | `status` | shown, then overridden by a client derivation | Implemented with an override risk |
| Booking status | `booking_status` | ignored | Backend exists / frontend mapping missing |
| References | `request_reference`, `booking_reference` | UI shows sliced UUIDs | Not displayed |
| Agreement status | `agreement_status` | shown | Implemented |
| Agreement text, version | not serialized | read from browser storage | API does not expose |
| Signed name, signed at | name returned by the sign call only | browser clock | API does not expose |
| Booking date | not serialized | UI shows submit time | API does not expose |
| Hold expiry, payment preference, payment instructions, rejection reason | same | shown | Implemented |
| Agency notes | `agency_notes` | none | Not displayed |
| Payment status | none; derived in the client | `:1695-1699` | Not implemented server-side |
| Seller / owner | none | company name | Not implemented |

Rent and lease booking requests have a create endpoint only (`POST /api/v1/agency/rental-booking-requests`). The ledger is browser-local. The escalation inputs are sent but the service does not store them.

## 9. Payments and installments (Shared)

Endpoint: `GET /api/v1/agency/bookings/{id}/payment-summary` (`backend/app/services/agency_workflow.py:1486-1577`).

| Field | Response key | Component | Classification |
|---|---|---|---|
| Payment amount, method, reference | `payments[].amount`, `.payment_method`, `.transaction_reference` | `AgencyBookings.tsx:2227-2229` | Implemented |
| Payment date | not returned | none | API does not expose |
| Evidence file | no column | reference text only | Not implemented |
| Verification status, verified at | `status`, `verified_at` | `:2231-2236` | Implemented |
| Verified by, note | not returned | none | API does not expose |
| Related booking | `booking_id` | `:2192` | Implemented |
| Related installment | `installment_id` | detail modal only | Not displayed in the ledger table |
| Installment name, amount, due date | `installments[]` | `AgencyInstallmentScheduleSection.tsx:285-296` | Implemented |
| Installment paid, pending, outstanding, payable | same | `:297-311` | Implemented |
| Installment notes | `installments[].notes` | none | Not displayed |
| Installment frequency | no column | tile always shows "—" | Frontend exists / backend field missing |
| Outstanding balance, net verified, under verification | same | shown | Implemented |
| Payment history | `payments[]` | `AgencyBookings.tsx:2834` | Implemented |

Financial figures computed in the frontend, recorded so they are not altered: `agencyCollaborationView.ts:241-448` (remaining balance, progress, payment labels), `:940-990` (status derived from amounts), `:1806-1813` and `:1895-1907` (installment fallbacks), `AgencyBookings.tsx:1046-1167` (balance cap and inline derivation), `AgencyCommissions.tsx:266-269` and `AgencyDashboard.tsx:662-674` (commission total).

## 10. Commissions (Shared)

Endpoint: `GET /api/v1/agency/commissions/summary` (`backend/app/routes/finance_portals.py:265-296`). Each item returns seven keys: `id`, `company_tenant_id`, `payer`, `transaction_type`, `net_payable`, `status`, `payout_reference`. Component: `frontend/src/pages/agency/AgencyCommissions.tsx`.

| Field | Backend column | Response | Component | Classification |
|---|---|---|---|---|
| Net entitlement | `net_payable` | yes | `:508` | Implemented |
| Status (approval and paid) | `status` | yes | `:517-538` | Implemented |
| Payment reference | `payout_reference` | yes | `:529` | Implemented |
| Totals | computed | `eligible_total`, `approved_total`, `paid_total`, `by_payer` | `:325-354` | Implemented |
| Commission type | `commission_structure` | no | shows the connection's current rule | API does not expose |
| Percentage or value | `commission_rate_or_value` | no | same | API does not expose |
| Related booking or rental | `booking_id`, `rental_agreement_id` | no | always "Linked on Company Ledger" | API does not expose |
| Gross, tax, deductions | columns exist | no | never rendered | API does not expose |
| Approved at, paid at | columns exist | no | date parsed from notes or notifications | API does not expose |
| Notes, connection, created at | columns exist | no | fallbacks | API does not expose |
| History | no table | notifications only | `:594-661` | Not implemented |
| Create: connection, booking, deductions, notes, structure | accepted by the schema | form sends percentage only | `:186-194` | Backend exists / frontend field missing |

## 11. Team and operations

Endpoint: `POST /api/v1/agency/team-members` only. There is no endpoint that lists, updates or deactivates agency members. Component: `frontend/src/pages/agency/AgencyTeam.tsx`.

| Field | Backend | Component | Classification | Mode |
|---|---|---|---|---|
| Member list | `AgencyMember` rows, no list endpoint | shows only members created in this page session | API does not expose | Shared |
| Name, email, role, status | returned on create | `:185-188` | Displayed not editable | Shared |
| Phone | stored, not returned | form only | API does not expose | Shared |
| Last login, created at | columns exist | none | API does not expose | Shared |
| Status `Invited` | allowed by the model | missing from the TS union | Backend exists / frontend mapping missing | Shared |
| Active count | `team_members_active` | `:130`; shows "1" if the call fails | Implemented | Shared |
| CRM users with role and status | `GET /api/v1/users/` | not used | Not displayed | Paid |
| Assigned leads per member | not serialized | none | API does not expose | Shared |
| Activities, tasks | CRM `GET /api/v1/activities/`, `/my-tasks` | not used | Not displayed | Paid |
| Overdue follow-ups by assignee | Task Center router disabled in `backend/app/main.py:227` | none | Not implemented | Paid |

## 12. Not verified

- Whether a given paid agency tenant has the real estate industry pack and plan modules (`deals`, `activities`, `site_visits`, `buyer_requirements`, `properties`) enabled. This depends on database rows.
- Which roles non-owner agency staff hold, and therefore which CRM permissions they pass.
- Response field names of `GET /api/v1/deals/` and `GET /api/v1/activities/` were taken from frontend usage, not from the schemas.
- No endpoint was called. Every runtime statement here is inferred from code.
