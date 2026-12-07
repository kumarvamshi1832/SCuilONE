# Paid Agency Workspace: Implementation Plan

Date: 2026-12-04. Stage 3 (proposed changes). Nothing in this plan has been implemented. Gap IDs refer to `PAID_AGENCY_FRONTEND_GAP_REPORT.md`.

## Constraints

1. No backend file is modified.
2. Free External Collaboration must look and behave exactly as it does now.
3. No financial calculation is altered.
4. No field is invented. A value is shown only when a real API response supplies it.

Because Free and Paid share the same pages, every change below is made in one of two ways:

- in a file that only paid mode renders (`AgencyOwnPropertiesTab.tsx`, new paid-only components), or
- in a shared file, inside a branch gated by one helper that returns true only when `operating_mode === "paid_tenant"` and there is no dedicated agency token. With the helper false, the rendered output is unchanged.

Baseline: `tsc -b` and `vite build` both pass on the current working tree.

## Step 1: paid boundary helper

| File | Change |
|---|---|
| `frontend/src/utils/paidAgencyWorkspace.ts` (new) | One function, `isPaidAgencyWorkspace(agencyMe)`, with the expression that is currently repeated inline in four pages. Unit test alongside it |

Existing inline checks are left as they are. New code uses the helper.

## Step 2: paid data correctness (A1, A2, A3, A4)

| File | Change |
|---|---|
| `frontend/src/types/agencyWorkflow.ts` | Add types for the CRM site-visit and CRM offer rows, matching the backend response schemas |
| `frontend/src/pages/agency/AgencySiteVisitsOffers.tsx` | Inside the existing paid branch: stop reading keys the API does not return, use `agency_connection_id`, show outcome, follow-up date, expiry and version, label rows as own-CRM, hide "Record visit outcome" on own-CRM rows, show a notice when the call is refused |
| `frontend/src/pages/agency/AgencyDashboard.tsx` | Same key correction in the paid merge at `:380-409` |
| `frontend/src/pages/agency/AgencyConnections.tsx` | Owner and mandate error handlers read the message the service actually throws |

## Step 3: own properties (A5, A6, A7, A9)

All in `frontend/src/components/agency/AgencyOwnPropertiesTab.tsx` and `frontend/src/utils/agencyOwnPropertiesAccess.ts`, which only paid mode uses.

- Read-only detail drawer with every field the API returns.
- Images: upload, list, set primary, delete, through the existing `propertyService` functions.
- Form inputs for country, developer, owner approval, offer hold and hold hours.
- Paging beyond 100 rows.

A8 (assigned agent and building pickers) is added only if the browser check shows the paid owner can call the users and buildings endpoints.

## Step 4: owners and mandates (A10, A11)

In the paid-only modals of `frontend/src/pages/agency/AgencyConnections.tsx`:

- Mandate start date, expiry date, notice days and agreement text.
- Owner PAN and payout details, a 12-character password check, and a toast that reflects `portal_enabled`.

## Step 5: paid dashboard (A12)

| File | Change |
|---|---|
| `frontend/src/components/agency/PaidAgencyCrmOverview.tsx` (new) | A section titled "Own CRM" fed by `reportService.getReportsSummary` and `getProperties`: open, won and lost deals, won revenue, conversion rate, stage distribution, pending and overdue tasks, own-property counts by status. Loading, empty and error states. Hidden entirely when the calls are refused |
| `frontend/src/pages/agency/AgencyDashboard.tsx` | Render the new section inside the paid gate, below the collaboration pipeline |

The section is visually and textually separate from the collaboration pipeline, because the CRM tables and the agency pipeline tables are different data. No existing figure or calculation is touched.

## Step 6: paid navigation (A13)

In `frontend/src/components/agency/AgencyLayout.tsx`: a second navigation list used only inside the paid gate, as set out in `PAID_AGENCY_NAVIGATION_AUDIT.md`, with a query-aware active check. The Free list is not edited.

## Step 7: shared-page display gaps, gated to paid (B1, B2, B4, B5, B6, B7, B11)

Display-only additions inside the paid gate on the dashboard, requirements, leads, shared properties and bookings pages. Each shows data the API already returns. B3 is a type-only correction with no runtime effect.

## Decisions needed before implementation

1. **Shared-page defects (B8, B9, B10, B12, B13, B14).** These are bugs in code that Free also runs: the city filter, the commission display, the counterproposal payload, the booking status override, the unlinked offer and the counter-price label. Fixing them only for paid leaves Free with known bugs; fixing them for both changes Free. Recommendation: fix B8, B9 and B14 for both, since they correct what is displayed, and hold B10, B12 and B13, which change what is sent or how status is derived, until they have been reproduced in the browser.
2. **Team list stopgap.** The paid Team page could list CRM users from `GET /api/v1/users/`. That shows CRM roles, not agency roles, and does not fix the fact that members added on this page cannot sign in (C5). Recommendation: do not build the stopgap; show a clear notice on the paid Team page until the backend is fixed.
3. **Backend work (Group C).** Twenty gaps need backend changes, seven of them P1. They are out of scope under the current instruction and are listed in the gap report for a later decision.

## Verification

- `tsc -b` and `vite build` after each step.
- Existing unit tests for agency utilities.
- Stage 6: browser check of every paid screen, signed in as a paid agency owner.
- Stage 7: browser check of every Free screen, signed in as a Free agency, compared against the pre-change state; `git diff` review confirming no edit outside the paid gate. Results go in `PAID_AGENCY_REGRESSION_REPORT.md`, which is written at that stage.

Paid and Free cannot be signed in at the same time in one browser session, so the two browser passes are done one after the other.
