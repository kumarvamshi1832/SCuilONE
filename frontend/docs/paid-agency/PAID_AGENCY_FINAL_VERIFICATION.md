# Paid Agency Dashboard: Final Verification

Date: 2026-12-04. Branch: `frontend-bavya`. Scope: the Paid Agency Dashboard only.

**Release recommendation: NOT READY.** The code checks pass and 14 defects found in this pass are fixed, but the dashboard has not been verified with a real paid agency account or a real Free account. See section 9.

This report replaces `PAID_AGENCY_REGRESSION_REPORT.md` where the two differ (refresh behaviour, follow-up rules, browser checks).

## Evidence levels used here

| Level | Meaning |
|---|---|
| Real account | Signed in against the live backend. **None was performed.** |
| Mocked browser | The production build in a local headless Playwright browser, with every API response invented by the test script |
| Live backend, no credentials | Read-only requests to the running local backend without a token |
| Code | Reading the source, type-check, build, unit tests |

## 1. Files changed

One existing file was edited by this work. Seven files are new.

| File | State | This pass (+ / −) |
|---|---|---|
| `frontend/src/pages/agency/AgencyDashboard.tsx` | edited | 140 / 33 |
| `frontend/src/components/agency/PaidAgencyCrmOverview.tsx` | new | 94 / 41 |
| `frontend/src/components/agency/PaidCollaborationInsights.tsx` | new | 47 / 28 |
| `frontend/src/components/agency/PaidAgencyDashboard.css` | new | 16 / 0 |
| `frontend/src/services/paidAgencyDashboardService.ts` | new | 9 / 3 |
| `frontend/src/types/paidAgencyDashboard.ts` | new | 11 / 1 |
| `frontend/src/utils/paidAgencyDashboard.ts` | new | 87 / 8 |
| `frontend/src/utils/paidAgencyDashboard.test.ts` | new | 38 / 5 |
| `frontend/docs/paid-agency/PAID_AGENCY_FINAL_VERIFICATION.md` | new | this report |

Confirmed by comparing SHA-1 hashes of 1,112 files under `frontend/src`, `backend/app`, `backend/tests` and `backend/alembic`, taken before this pass and after it:

- No backend file changed.
- No file was added or removed in those folders.
- 13 files changed. Eight are the source files above. The other five were edited by someone else while this pass was running (12:12 to 12:51) and were left as found: `components/dashboard/BarListCard.tsx`, `components/dashboard/RealEstateSummary.tsx`, `pages/dashboard/RealEstateDashboard.tsx`, `styles/crm-dialogs.css`, `styles/crm-screens.css`.

No `git reset`, `checkout` or `clean` was run, and nothing was staged or committed.

## 2. Git diff and line-ending findings

The large diff on `AgencyDashboard.tsx` (reported earlier as 1,311 insertions and 503 deletions) is **not** caused by line endings.

| Comparison | Insertions / deletions |
|---|---|
| Staged copy → file as it was before the paid work (uncommitted work that already existed) | +1,308 / −503 |
| Before the paid work → after the first implementation | +81 / −47 |
| Before the paid work → now (implementation plus this pass) | +201 / −60 |
| Staged copy → now (what `git diff` shows) | +1,447 / −501 |

- The staged copy is an old 656-line version of the file, added to the index and never updated. Most of the diff is redesign work done on top of it.
- `git ls-files --eol` reports LF in both the index and the working tree. `core.autocrlf` is `true`, and there is no `.gitattributes`. `git diff --ignore-cr-at-eol` gives the same counts as a plain diff.
- A local editing-history backup from 2026-12-03 already holds the 1,441-line redesign with no CR characters, so the file was LF before the paid work began.
- The "before the paid work" file was reconstructed by reversing the implementation edits. A build using it produced an `AgencyDashboard` chunk identical to the build made before the implementation (32,613 characters after normalising file hashes). This proves the compiled code matches; it does not cover comments or type annotations.
- Git warns that LF will become CRLF the next time it writes the file. That is the `autocrlf` setting; committed content stays LF.

**No line-ending conversion was made, because none is needed.**

**Before committing:** the staged `AgencyDashboard.tsx` is stale and the seven new files are untracked. Committing the index as it stands would record the old dashboard. Stage the current file together with all seven new files.

## 3. Defects found and corrections made

All corrections are gated on the paid workspace or live in paid-only files.

| # | Defect | Correction |
|---|---|---|
| 1 | A failed or refused collaboration request showed as zero or "none yet": KPI tiles, pipeline, activity chart, recent bookings and activity, property performance, commissions, token status | A source that never loaded now shows "—" with "No access" (403) or "Could not load" |
| 2 | A failed background refresh replaced the lead and booking breakdowns with an error although earlier data existed | Earlier data stays; a notice names what was not refreshed |
| 3 | The booking note printed a count of 0 when the agency summary was missing | The note is omitted without a summary |
| 4 | Booking payment-summary failures were silently ignored, so bookings could drop out of the token list | The number of failed reads is shown; an empty list caused by failures is shown as "Could not load" |
| 5 | The token note said all amounts come from the server; entries without a server payment record use browser-saved data | Note corrected |
| 6 | Follow-ups were marked overdue after noon on the due day, unlike the CRM; flagged visits without a date were left out | Uses the CRM's own `followUpState` rule, lists undated ones last, shows the date without the stored noon time |
| 7 | The 500-row site-visit reads were presented as complete ("5 of 500", "No follow-ups") | Truncation is returned by the service and stated on screen |
| 8 | With the property page cap reached, "available" looked exact and the note claimed there were more properties | Shows "2000+ available" and a neutral note |
| 9 | The "Own properties" link was shown to staff, whom the target tab sends to shared properties | Shown to agency owners only; the target page keeps its full access check |
| 10 | "Pending tasks" (whole workspace) sat above "My open tasks" without saying so | Tile says "whole workspace" |
| 11 | The Own CRM section never reloaded in the background under a "Live" label | See below |
| 12 | A reload could start a second request for a source still loading, and a failed reload would have wiped good data | One request per source at a time; errors keep earlier data marked as not refreshed; a 403 removes it |
| 13 | The browser-storage note under "Upcoming appointments" spilled out of its card at every screen width | Card layout fixed |
| 14 | On phones the "(all statuses)" qualifier was cut off in the pipeline | Labels wrap |

Checked and found correct: the paid boundary (`operating_mode === "paid_tenant"` and no dedicated agency token); collaboration and Own CRM figures are never added together; the qualified count uses the `Qualified` status the backend defines; the bookings figure is labelled as all statuses; the booking-request list is not capped; site-visit field names match the API; the task overdue rule matches the reports endpoint.

### Refresh decision

The Own CRM section now reloads in the background. It uses the existing 60-second tick and reloads only when its last load is at least 5 minutes old, the same maximum age the dashboard already uses. No timer was added and `useLiveRefresh` and its controller are unchanged. A reload is at least five requests (reports 1, properties 1 per 100 records up to 20, site visits 2, tasks 1), which is why it does not run every minute. Manual Refresh reloads it at once.

## 4. Paid account verification results

**Real paid account: PENDING. Nothing in this table has been verified with one.** No test account was provided. The project's preferred in-app browser pane is not available in this VS Code session (checked by tool search). The earlier report said the same without having checked.

The mocked run used a separate headless Playwright browser, which departs from that preference. It served the build from a static server with no API proxy, so no mocked scenario reached the backend or database. External font requests were stubbed, so screenshots use fallback fonts.

| Check | Real account | Mocked browser |
|---|---|---|
| Dashboard loads | Pending | Pass, no page errors, no unanswered API calls |
| Collaboration overview | Pending | Pass: tiles, lead and booking breakdowns, connections and team |
| Own CRM overview | Pending | Pass: six tiles, five panels, nothing left loading |
| Four CRM endpoints return expected data | Pending | Not testable with mocks; see section 6 |
| Permission-denied and server-error states | Pending | Pass: 403 shows "No access", 500 shows "Could not load" |
| Payment-detail failure | Pending | Pass |
| Capped lists (500 visits, 2,000 properties) | Pending | Pass |
| Staff member has no own-properties link | Pending | Pass |
| Manual refresh | Pending | Pass: each CRM source read once more |
| Background refresh | Pending | Pass with a simulated clock: no CRM requests on ticks 1–4, five on tick 5, none on tick 6 |
| Failed background reload | Pending | The keep-or-remove rule passed when triggered by Refresh |
| No duplicate request while one is pending | Pending | Pass |
| Desktop 1440, tablet 820, phone 390 | Pending | Pass: no horizontal overflow, no text spilling out of cards, no truncated funnel labels |
| Light and dark themes | Pending | Pass at all three widths (selected screenshots inspected by eye) |

## 5. Free account regression results

**Real Free account: NOT VERIFIED.** Free regression cannot be declared passed.

Mocked comparison: the current build against the same source tree with the pre-paid-work dashboard swapped in, both in Free External Collaboration mode with identical invented data.

| Compared | All requests succeed | Several sources fail | Agency summary fails |
|---|---|---|---|
| Visible dashboard text | identical | identical | identical |
| Dashboard markup (chart internals excluded) | identical | identical | identical |
| API requests on load (before / after) | 9 / 9, identical | identical | identical |
| API requests on manual refresh | 7 / 7, identical | identical | identical |
| API requests over six simulated 61-second ticks | 24 / 24, identical | 12 / 12, identical | 12 / 12, identical |
| Requests to the four Own CRM endpoints | 0 | 0 | 0 |
| Paid-only elements on the page | 0 | 0 | 0 |
| Page errors | 0 | 0 | 0 |

The full-page screenshots in the all-succeed case were byte-identical. The comparison covers the dashboard only; no other Free page was edited by this work. It cannot show behaviour that depends on real backend data or real sign-in.

In Free mode the dashboard also downloads the paid stylesheet with its chunk (all selectors are prefixed `pad-`) and records failed sources in state without displaying them.

## 6. API verification evidence

**Live backend, no credentials** (local server on port 8000):

| Request | Result |
|---|---|
| `GET /api/v1/reports/summary` | 401 |
| `GET /api/v1/properties/?skip=0&limit=100` | 401 |
| `GET /api/v1/site-visits/?sort=newest&limit=500` | 401 |
| `GET /api/v1/activities/my-tasks` | 401 |
| `GET /api/v1/agency-dashboard/summary` | 401 |

**Live API schema** (`/openapi.json`): all four CRM endpoints exist and require authentication. Every site-visit, activity and property field the dashboard reads is in the response schema. The `skip`, `limit`, `scheduled_from` and `sort` parameters it sends are declared. The reports summary has no typed response in the schema, so its keys are verified from code only (`backend/app/routes/reports.py`).

**Not verified:** authenticated responses, real values, and 403 behaviour for a real restricted role.

**Mocked request log** (paid, first load): `reports/summary` 1, `properties/` 1, `site-visits/` 2 (`?scheduled_from=…&sort=scheduled&limit=500` and `?sort=newest&limit=500`), `activities/my-tasks` 1.

## 7. Build and test results

| Check | Result |
|---|---|
| `npx tsc -b` | exit 0 |
| `npx vite build` (to a scratch folder) | exit 0; `AgencyDashboard` 58.97 kB, CSS 3.82 kB |
| `paidAgencyDashboard.test.ts` | pass (extended for follow-ups, reload merging and failure tracking) |
| `agencyDashboardInsights.test.ts` | pass |
| `dashboardSecurity.test.ts` | pass |
| `dashboardChartNavigation.test.ts` | pass |
| `liveRefreshController.test.ts` | pass |
| `agencyOwnPropertiesAccess.test.ts` | pass |

Tests are run by bundling with esbuild and running with node. Backend tests were not run; no backend file changed.

The mocked-browser script and screenshots are temporary files outside the repository and may be removed by system cleanup.

## 8. Remaining limitations

- Nothing has been verified with a real account (sections 4 and 5).
- Upcoming appointments and part of the token list still depend on this browser's storage; there is no server list of partner site visits.
- The bookings figure counts bookings of every status; the backend returns no confirmed-only count.
- Own-CRM visits carry no property or client name.
- The backend does not record whether a follow-up was completed, so a done follow-up still appears.
- Own-CRM site visits are checked within two 500-row reads, and properties up to 2,000 rows. The property list has no total, and records added while pages are being read can shift the count.
- Deal stages appear in the API's order, not pipeline order.
- "All connections" includes statuses other than the four listed, so it can exceed their sum.
- Dates assume the backend's zone-less timestamps are UTC. The database session time zone was not checked.
- Backend observations, outside this scope and unchanged: `/api/v1/reports/summary` requires only an active user, so any user of the tenant can read workspace-wide lead, deal and won-value totals; confirm this is intended. Also, the site-visit create and update routes compare submitted times with a zone-less "now" while the CRM sends zoned times; this was seen in code and not reproduced.

## 9. Release recommendation

**NOT READY.**

The reason is missing verification, not a known open defect in the dashboard. To reach READY:

1. **Paid agency owner, real sign-in:** dashboard loads; qualified, connection and team counts match their pages; each Own CRM panel shows data, an empty state or "No access"; Refresh works; a CRM change appears within about 5 minutes without Refresh; check phone width and dark theme.
2. **Paid agency staff member:** restricted panels show "No access"; no own-properties link; decide whether the workspace-wide CRM totals should be visible to this role.
3. **Free agency, real sign-in:** dashboard looks as before; no paid headings or notes; the network log shows no request to `reports/summary`, `properties/`, `site-visits/` or `activities/my-tasks` from the dashboard.
4. **Commit hygiene:** stage the current `AgencyDashboard.tsx` with all seven new files (section 2).
