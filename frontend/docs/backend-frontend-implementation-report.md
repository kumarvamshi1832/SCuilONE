# Backend-to-frontend implementation report

Scope: frontend only. No file under `backend/` was changed by this work. The full endpoint-by-endpoint mapping, permissions and file lists are in `backend-frontend-gap-analysis.md`; this report summarises what changed and what was verified.

## 1. Before and after

| Area | Before | After |
|---|---|---|
| Backend operations (OpenAPI) | 662 | 662 (unchanged) |
| Operations with no frontend reference | 110 | 74 |
| Operations newly connected | - | 36 |
| Public lead capture | No page; `POST /public/leads/{tenant_slug}` unused | Public page at `/public/leads/:tenantSlug`, no login, no token, no secret |
| Invitation link | Called two endpoints the backend lacks (`invitation-details`, `set-password`), so every link failed | Uses `POST /auth/accept-invitation`; MFA onboarding token carried through to Complete Profile |
| Temporary password | Flagged user reached the dashboard and got 403 on every call | `/change-password` screen using `POST /auth/change-temporary-password` |
| Software estimates | No discount approval workflow | Pending queue, request, approve, reject |
| Software invoices | Customer-submitted payments could not be verified by staff | Pending-verification queue and approve/reject dialog; refund and reverse offered only where the backend allows them (`Received`) |
| Software reports | 5 business reports and 5 role dashboards unused | Added as tabs in the existing delivery reports view |
| Time tracking | No edit or delete of an entry | Edit and delete dialogs (duration, date, notes, billable) |
| Buildings | No unit generation, release for sale or summary | Inventory panel with all three |
| Projects | No summary | Project summary section |
| Buyer requirements | No nearby-budget matches | Near-budget section |
| Negotiation | No offer thread reload, no walk-in response | Both added to the negotiation panel |
| Rentals | No settlement preview or settlement details | Preview and details dialogs |
| Customer portal | No booking confirmation, no invoice payment submission, no AMC list | All three added |
| Chat | No attachments | Attachments in staff chat and portal chat |

Routes the frontend calls but the backend does not serve, and routers that exist but are not mounted, are listed in section 7 of the gap analysis. They are a backend matter and were not worked around.

## 2. What was built

New files (23) and modified files (51) are listed in sections 11 and 12 of the gap analysis. Highlights:

- `pages/public/PublicLeadCapture.tsx` and `.css`, `services/publicLeadCaptureService.ts`, `types/publicLeadCapture.ts`
- `components/software-delivery/`: `PaymentVerificationPanel`, `PaymentVerifyDialog`, `EstimateDiscountApprovals`, `SoftwareBusinessReports`, `TimeEntryManageDialogs`
- `components/buildings/BuildingInventoryPanel.tsx`, `components/realEstate/*`, `components/rentals/RentalSettlementDialogs.tsx`
- `components/portal/PortalBookingConfirmation.tsx`, `PortalInvoicePaymentForm.tsx`
- `pages/auth/ChangeTemporaryPassword.tsx`, `utils/chatAttachment.ts`, `utils/realEstateErrors.ts`

Rules followed throughout: existing `apiClient` and role/permission gates reused, no mock data, no invented statuses or permissions, each screen has loading, empty, error and success states, and the separate CRM, portal, agency, owner and platform sessions are untouched. The public page uses its own bare axios instance because the shared client attaches the staff token and its 401 handler could sign a staff member out.

## 3. Verification actually performed

| Check | Result |
|---|---|
| `tsc --noEmit -p tsconfig.json` | Clean, exit 0 |
| Test scripts (`*.test.ts(x)`, bundled with the repo's esbuild and run with Node; the project has no test runner) | 32 of 32 pass |
| `vite build` (output outside the repo) | Succeeded |
| Public lead page, headless Chrome against the built app plus a scripted stand-in endpoint | 35 of 35 checks pass |
| Endpoint inventory (`app.openapi()`) against frontend calls | Recomputed after the work: 110 to 74 unreferenced |

Public page scenarios covered: renders with no login and no CRM chrome; missing name and invalid email blocked with nothing sent and focus moved to the first error; success screen; duplicate message; honeypot value passed through, field off-screen and out of tab order; invalid tenant (404); invalid capture key (401); rate limit (429) with countdown and button re-enabled afterwards; server error and network failure each with retry and typed details kept; backend 422 shown on the email field; loading state and exactly one request for a triple click; no `Authorization` header even with a staff token in storage; staff session left intact; page stays light under the app's dark class and a dark OS preference; at 390px no horizontal overflow, stacked fields and a full-width button. Screenshots were reviewed for the empty, success and mobile states.

## 4. What was not verified

- Nothing was exercised against a live backend. The public-page check used a stand-in endpoint written for the test, so real tenant resolution, real lead creation and the real rate limiter were not exercised.
- None of the other new screens was opened in a signed-in browser session; per-role permissions and the dark theme of the staff screens still need a person to check them.
- Queues that depend on customer activity (payment verification, discount approvals) could not be populated without creating records, which the task forbade.
- `vite build` was not re-run after the last test-only edit. That edit changed only `renderSmoke.test.tsx`, which is not part of the bundle.

## 5. Known limitations

- A tenant that configures a lead-capture key cannot use the public page: a key cannot be shipped in browser code and `X-Lead-Capture-Key` is not in the backend CORS `allow_headers`. The page shows "This form is unavailable". Needs a backend decision.
- The "Copy public form link" button uses the tenant UUID because a configured capture slug cannot be read from the frontend.
- The backend has no discount approval history, no rejection reason on time entries, and `nearby-budget` returns properties only; the UI shows only what exists.
- Portal payment proof is a URL field only, as the backend accepts no upload there.
- Further items are in section 14 of the gap analysis.

## 6. Git state

- Nothing was staged, committed or pushed by this work.
- Six files already modified before this work started were not touched: `components/layout/DashboardLayout.tsx`, `components/webhooks/InboundWebhookPanel.tsx`, `pages/support/SupportTickets.tsx`, `pages/support/SupportTickets.css`, `services/webhookService.ts`, `types/webhook.ts`.
- `backend/app/routes/webhooks.py` and `backend/tests/test_phase7_webhooks.py` were already modified at the start and are not part of this work.
- The disk holding the default temp and Vite cache (`C:`) is nearly full, so build output and caches were kept outside the repo, in `E:\scuilone-verify-tmp`. That folder is throwaway and can be deleted.
