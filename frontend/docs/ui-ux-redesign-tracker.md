# SCuilONE UI/UX redesign: audit and progress tracker

Last updated: 2026-12-04 (design direction approved; tokens and base layer, Company CRM shell, real-estate dashboard, the list views of 16 real-estate screens, their dialogs and forms, and the two transaction detail pages implemented and verified in the browser; the remaining real-estate screens and every other workspace still to do).

This file is the single place to see what has been audited, what has been redesigned, and what is next.
Update the status column of a screen when its work is finished and verified in the browser.

## Ground rules

UI/UX only. No changes to backend code, API endpoints or payloads, database schemas, Alembic migrations,
authentication, permissions, business logic, calculations, validation rules, route paths, data fetching
or state management. No features removed, no mock data, no non-functional controls. If a visual
improvement would need a functional change, stop and raise it instead.

## Stage 0: baseline (2026-12-04)

| Item | Value |
|---|---|
| Branch | `frontend-bavya` |
| Uncommitted work at baseline | 236 changed paths (67 modified, 85 untracked, 84 staged or partly staged), frontend and backend mixed. The redesign builds on top of it and overwrites none of it. |
| Stack | React 18.3, TypeScript 5.6, Vite 6, react-router-dom 7, recharts 3, lucide-react, motion. Plain CSS files; no Tailwind and no UI library. |
| Size | 137 page `.tsx` files, 135 component `.tsx` files, 105 `.css` files (84,400 lines). |
| Routes | 283 `<Route>` elements, 270 of them URL routes; every page except Login is lazy-loaded. |
| Build | `npm run build` (`tsc -b && vite build`): passes, exit 0. |
| Type check | `npx tsc --noEmit -p tsconfig.json`: passes, exit 0. |
| Tests | 19 test files, all pass. There is no `test` script and no test runner in `package.json`; the files are standalone assertion scripts. |
| Lint / format | None configured (no ESLint, Stylelint or Prettier). |

How the tests were run without adding a dependency (uses the esbuild that ships with Vite):

```bash
# from frontend/, for each *.test.ts(x) file
node_modules/.bin/esbuild <file> --bundle --platform=node --format=cjs --loader:.css=empty \
  --loader:.png=dataurl --loader:.jpg=dataurl \
  --define:import.meta.env='{"VITE_API_BASE_URL":"","DEV":false,"PROD":true,"MODE":"test"}' \
  --outfile=<tmp>.cjs && node <tmp>.cjs
```

## Stage 1: audit findings

### 1. There is no shared style layer (root cause of most inconsistency)

- `src/styles/` is empty and `main.tsx` imports no CSS. Every look is defined page by page.
- 501 distinct hex colours (9,032 uses; 261 of them used once or twice), 115 font sizes, 13 font weights,
  40 border radii, 56 breakpoints, 32 z-index values (up to 12000), 831 box shadows.
- 1,392 custom-property definitions spread over 36 files in about 40 prefix families
  (`--ag-`, `--mfa-`, `--pd-`, `--auth-`, `--sw-`, `--cp-`, `--crm-`, `--plat-` and more).
- 180 class names are styled independently by two or more stylesheets, 28 of them by five or more.
  `.modal-header`, `.modal-footer`, `.form-group`, `.btn-primary`, `.btn-secondary`, `.modal-overlay`
  and `.kpi-card` are each redefined in 9 to 11 page stylesheets. Because pages are lazy-loaded, the
  rules that win depend on which pages were opened earlier in the session.
- Global rules live in page stylesheets: `html, body, #root` in `Login.css` and `Register.css`;
  `:root` variables in `PlatformLayout.css`, `CustomerPortalLayout.css` and `InsuranceAgencyDashboard.css`.
- Seven page stylesheets are used as shared ones (`CustomerPortalTickets.css` by 22 files, `Users.css` by 19,
  `CrmInsights.css` by 16, `Leads.css` by 15).

### 2. Six shells, six visual languages

| Shell | Font | Accent | Dark theme base | Sidebar | Breadcrumbs | Mobile drawer at |
|---|---|---|---|---|---|---|
| Company CRM (`DashboardLayout`) | Inter declared but never loaded, so the system font renders | Blue `#3B82F6` | Neutral grey `#121212` | Navy, collapsed by default | No | 768px |
| Agency workspace (`AgencyLayout`) | Plus Jakarta Sans | Indigo `#4F46E5`, teal | Navy | Navy, sectioned | Yes | 768px |
| Platform admin (`PlatformLayout`) | Inter (not loaded) | Indigo / violet `#7C3AED` | Deep indigo `#050A18` | Gradient navy-violet | No | 960px |
| Customer portal (`CustomerPortalLayout`) | Inherited | Blue `#3285F6`, cyan | Slate navy `#0B1220` | Midnight navy `#17263D` | No | 820px |
| Owner portal (`OwnerPortalLayout`) | Inherited | Sky blue | Navy gradient | One item | No | 900px |
| Sign-in pages (5 separate implementations) | Plus Jakarta Sans on some | Cyan gradient, blue, indigo | Photo backdrop with glass card, slate card, indigo card | none | none | varies |

- Plus Jakarta Sans is loaded through `@import` in six separate stylesheets (render-blocking, repeated).
- Icons come from three sources: `SupportPortalIcons` (76 files), inline `<svg>` (710 in 88 files),
  lucide-react (7 files). Emoji and symbol characters are used as icons 243 times in 50 files.
- Rendered check of the sign-in pages: on a 375px phone `/login` shows the marketing hero first and the
  form starts below the fold; `/platform/login` has borderless inputs, a primary action with no button
  shape and 12 to 13.5px text.

### 3. Building blocks are hand-rolled per page

| Pattern | Shared piece that exists | Reality |
|---|---|---|
| Page header | `PageHeader` | Used by 11 agency pages only; 106 other files hand-roll an `<h1>`, 26 use `<h2>` as the title. |
| Buttons | none | About 271 distinct button class names; `.btn-primary` defined in 17 stylesheets. |
| Tables | none | 104 files render `<table>` with 54 different table classes and about 30 wrappers. |
| Pagination | `Pagination` | 12 files use it; 13 build their own pager; many long tables have none. |
| Modals | `CrmFormModal` (4 users) | 98 files contain overlay markup; 118 modal class names. |
| Form fields | none | 6+ wrapper families, 69 different error classes. |
| Status badges | 3 parallel implementations | 240 badge/pill/chip class names; 24 files define their own status-colour map. |
| Toasts / alerts | none | 25 files keep local toast state; 5 toast families; 13 inline alert families. |
| Confirm dialogs | none | 6 near-identical `*DeleteConfirm` components; native `alert`/`confirm`/`prompt` 20 times in 12 files. |
| Empty states | 2 local kits | 94 files, 80 class names. |
| Loading | `RouteLoader` (route level) | "Loading…" text 193 times; 54 files have text only; 21 separate spin keyframes. |
| KPI tiles | `Metric`, `AnimatedCountUp` | 58 files, 340 class names; `.kpi-card` defined in 9 stylesheets. |
| Charts | `DashboardCharts` (2 users) | 13 files use recharts directly, 4 with their own colour arrays; 10 more draw bars in plain CSS. |

- Inline styles: 3,835 `style={{` in 192 files (330 in `CompanyAgencyCollaboration.tsx` alone).

### 4. Decoration and motion

- 311 gradients, 101 `backdrop-filter` uses, 259 `transition: all`, 119 keyframes.
- `prefers-reduced-motion` is honoured in 13 of 105 stylesheets; none of the customer portal or sign-in
  stylesheets honour it.
- The agency workspace redesigned earlier still carries 31 gradients and 8 backdrop blurs in
  `AgencyPremium.css`; it needs a restraint pass against the current brief.

### 5. Accessibility

- 45 files give dialogs a `role`; about 57 overlay files do not. 17 files handle Escape; one handles focus.
  There is no focus trap anywhere.
- About 878 of 1,424 inputs, selects and textareas have no associated label or `aria-label` (upper-bound estimate).
- 55 of 149 icon-only buttons have no accessible name (mostly close buttons).
- 47 click targets are `div`, `tr` or `span` elements without keyboard support.
- 149 `outline: none` rules against 115 `:focus-visible` rules.
- Images: all 40 `<img>` elements have `alt`.

### 6. Responsive

- 56 different breakpoints; the four main shells switch to a drawer at four different widths.
- Wide tables rely on horizontal scroll with no consistent wrapper or pinned action column outside the agency workspace.

### 7. Functional issues noticed (out of scope; not changed, listed for a decision)

Found by reading code; only item 3 was confirmed directly.

1. Software-company sidebar never renders the Customer Support group, so Support Tickets and Customer Chat have no nav entry there.
2. Support and Auditor roles can be shown Users, Roles and Settings links that the route guard then redirects away from.
3. Sales dashboard "View" lead link points to `/{industry}/leads/{id}`, a route that does not exist (`pages/dashboard/SalesDashboard.tsx:353`).
4. `/:industry/permissions` always redirects, so the Permissions page is unreachable.
5. Non-software industries can open the software Estimates, Contracts and Sprints pages by URL.
6. Platform routes filter by permission in the nav only; the customer portal has no cross-industry route guard.
7. Industry module keys such as students, courses, policies and campaigns have no screens.
8. Dead code: `pages/agency/AgencyLeadsRequirements.tsx` (1,484 lines), `pages/auth/SetPassword.tsx`,
   about 30 unused exports in `pages/dashboard/Placeholders.tsx`, `pages/accounts/Accounts.css`.

## Design direction (proposed, awaiting approval)

One product, one design system, shells that differ by content and not by paint.

- **Tokens.** One global token file (`src/styles/tokens.css`), light and dark, loaded once from `main.tsx`.
  - Colour: slate neutrals (`#F8FAFC` page, `#FFFFFF` surface, `#E2E8F0` border, `#64748B` secondary text,
    `#0F172A` text); navy `#172554` for the sidebar and brand; indigo `#4F46E5` for primary actions and
    selection; teal `#0D9488` as the only secondary accent; emerald, amber, rose and blue for status only.
    Dark theme is navy-based everywhere.
  - Type: Plus Jakarta Sans, loaded once; sizes 11, 12, 13, 14, 16, 20, 24; weights 400, 500, 600, 700;
    tabular numerals for figures; monospace for IDs.
  - Spacing on a 4px grid: 4, 8, 12, 16, 20, 24, 32, 40.
  - Radius: 6 (controls), 8 (cards, inputs), 12 (dialogs), pill.
  - Elevation: borders first, two shadow levels (raised, overlay).
  - Breakpoints: 560, 768, 1024, 1280. Named z-index layers. Motion 120 to 180ms on opacity and transform,
    disabled under reduced motion globally.
- **Base layer.** One `src/styles/base.css` that defines the generic classes once (`.btn-*`, `.modal-*`,
  `.form-group`, `.badge`, `.kpi-card`, `.filter-*`, tables, pagination, toasts, empty and loading states).
  Page-level copies are deleted module by module as each module is verified.
- **Aliasing.** Each shell's existing variables (`--plat-*`, `--cp-*`, `--sb-*`, `--ag-*`, `--card-background`
  and so on) are pointed at the global tokens, which repaints screens without touching their logic.
- **Shell.** Same anatomy in every shell: workspace header, grouped navigation, footer; header with
  breadcrumb on the left and search, notifications, theme and profile on the right; one collapsed rail
  behaviour with tooltips; one mobile drawer breakpoint. Every existing nav item, route and permission
  filter is kept as is.
- **Icons.** One icon set. `SupportPortalIcons` keeps its export names and renders lucide icons underneath,
  so 76 files converge without call-site changes; inline SVGs and emoji are replaced per module.
- **Screen templates.** List page: header, optional KPI strip (real data only), toolbar (search, filters,
  view toggle), table with sticky header and pinned actions, pagination. Detail page and form dialog
  templates follow the same grid. Tables stay tables.
- **Restraint.** No gradients or blur on product surfaces (sign-in imagery excepted), no decorative icons,
  no trend arrows without historical data.
- **Method.** CSS first; `.tsx` edits limited to class names, wrappers and accessibility attributes.
  Each stage ends with build, type check, the 19 tests, and a browser check in light and dark at
  1440, 1024, 768 and 375px.

## Real-estate company workspace: baseline and rendered audit (2026-12-04, second pass)

Scope of this pass: the company-side real-estate workspace only (shell, dashboard, data-dense screens).
Signed in as the tenant owner, real data, dark theme (the saved preference) plus a light-theme check.
Nothing was changed in this pass.

### Baseline re-run

| Check | Result |
|---|---|
| Type check (`tsc -p tsconfig.json --noEmit`) | exit 0 |
| Test files | 19 found, 19 pass |
| `vite build` (to a scratch folder) | exit 0, 1m 43s |
| Dev servers | 5173 and 8000 respond |

### Dashboard (`pages/dashboard/RealEstateDashboard.tsx`) as rendered

| Measure | 1440 | 1280 | 768 | 390 |
|---|---|---|---|---|
| Page height | 1,977px (viewport 830px) | 2,162px | 3,444px | 4,213px |
| KPI layout | 6 + 7 tiles in two rows | 3 and 4 columns | 2 columns | 1 column, 13 stacked tiles |
| Charts | 2 x 2, each 633 x 350px | 2 x 2 | 1 column | 1 column |
| Horizontal overflow | none | none | none | none |

- Order on the page: welcome header (50px), 13 KPI tiles (175px), four charts (716px), Recent Users with
  Quick Actions (378px), Real Estate Activity (368px). The first screen shows the tiles and the top of
  two charts; tasks, actions and activity are all below the fold.
- All 13 tiles carry equal weight. The six primary tiles each have a tinted icon, their own accent colour
  (the Bookings tile is red, which reads as an error) and a "View X" link that repeats the sidebar.
- Three task tiles (pending, completed, overdue) and the Task Overview donut show the same three numbers.
- Lead Status is a donut with four slices where one holds 11 of 16; Deals by Stage gives each bar its own
  colour although colour carries no meaning there; Account Status is a donut for two values (6 and 1).
  Each chart card is 350px tall for three or four numbers.
- With the sidebar expanded at 1440 the tile titles truncate ("Total Propert...", "Qualified Lea...").
- Quick Actions is a column of six full-width buttons far below the fold; three are filled primary.
- Recent Users table scrolls sideways inside its card at 1440.
- Type: the dashboard renders Inter while `body` is Plus Jakarta Sans; the header search input and other
  form controls render Arial; sizes are fractional (23.2, 15.2, 13.76, 12.8px).
- Light theme: page `#E9EFF6`, white cards with a hairline and a faint shadow, navy sidebar. Same layout
  problems; the six tile colours are louder on white.

### Shell (`components/layout/DashboardLayout.tsx`) as rendered

- Sidebar: 78px icon rail by default, 260px expanded, off-canvas 270px drawer below 768px. Seven groups,
  35 items; with every group open the list is 1,508px in a 726px area.
- Labels that overlap: "Deals & Bookings" (the deals list) next to "Bookings"; "Owners & Builders"
  (accounts) next to "Owner Dashboard"; "Requirements" (buyer requirements).
- Header is 70px; holds the industry label, search, theme, notifications and profile. No breadcrumb and
  no page title, so each page repeats a large title in its own style.
- At 768px the header wraps to two rows (121px at 390px); 9 tap targets are under 36px at 390px.

### Data-dense screens at 1440 (company real-estate)

| Screen | Title | Table class | Columns | Row height | Sideways overflow | Pager |
|---|---|---|---|---|---|---|
| Leads | 28/600 | `leads-table` | 9+ | 98px (date wraps to 4 lines) | yes | yes |
| Contacts | 28/600 | `leads-table` | 10 | 98px | 470px | yes |
| Accounts | 28/600 | `leads-table` | 9 | 81px | 90px | yes |
| Deals | 28/600 | `leads-table` | 8 | 98px | 46px | yes |
| Bookings | 26/700 | `bookings-table` | 9 | 86px | none | none (20 rows) |
| Site visits | 26/700 | `site-visits-table` | 6 | 87px | none | yes |
| Payments | 28/700 | `payments-table` | 7 | 74px | none | yes |
| Customer booking requests | 28/600 | `leads-table` in `ins-table-wrap` | 9 | n/a | 107px | yes |
| Rentals and leases | 24/700 | `leads-table rentals-agreements-table` | 6 | n/a | none | none |
| Properties | 26/700 | card grid (table view available) | n/a | n/a | none | n/a |
| Projects | 26/700 | card grid | n/a | n/a | none | n/a |
| Agencies | 24/700 | mixed | n/a | n/a | none | n/a |

- Page titles vary between 24 and 28px and weights 600 and 700; 9 to 13 font sizes per page.
- Rows of 74 to 98px show 6 to 8 records per screen at 1440x900.
- KPI strips above the lists use four different tile styles (uppercase labels on Bookings, sentence case
  on Properties) and four icon colours each.
- Toolbars differ per page: the view toggle is in the header on Properties and under the title on
  Bookings; primary buttons are cyan on Leads and Bookings and blue on Properties.
- Text defect (UI only): the Leads search placeholder shows a broken character sequence instead of an
  ellipsis (`pages/leads/Leads.tsx:392`).
- Not re-measured: Buyer requirements did not render within the measurement wait.

### Dashboard direction (approved 2026-12-04, implemented)

Uses only what `getDashboardSummary()`, `getRecentActivities()` and `getUsers()` already return.

1. Compact page header: title, date, and the existing permission-gated quick actions as a button row
   (one primary). No welcome banner.
2. One pipeline band instead of six cards: Leads (with qualified as a sub-figure), Site visits, Bookings,
   Open deals, Won revenue, in workflow order, divided by hairlines, each still a link to its list.
3. A secondary row at lower weight: Properties with active listings, Contacts, Accounts.
4. A task strip that replaces both the three task tiles and the Task Overview donut: overdue first in the
   status colour, then pending and completed, as one segmented bar with the same click-through.
5. Lead status and Deals by stage as horizontal bars with direct value labels, one hue each, existing
   click-through kept. Account status as a two-value split bar.
6. Recent activity next to Recent users; the users table fitted without sideways scroll.

Needs a functional change, so not included unless approved: upcoming site visits, recent bookings,
overdue payments or period comparisons on the dashboard (the summary service counts the lists and
discards them, and there is no historical series for trends).

## Implementation log (2026-12-04)

Scope of this pass: design system foundation, Company CRM shell, real-estate dashboard, and the list views
of the real-estate workspace. No backend file, API call, route, permission check, calculation or data
fetch was changed.

### Design system

- `src/styles/tokens.css`: `--ui-*` custom properties for type (11/12/13/14/16/20/24), spacing (4px grid),
  radius (6/8/12), control heights (36/30), neutrals, one indigo primary, sidebar, status colours and two
  shadows, with light values on `:root` and dark values on `html[data-theme="dark"], body.dark`.
- `src/styles/base.css`: `ui-` building blocks (button, link, card, menu, bar list, tabular figures,
  screen-reader-only text). Both files are imported once in `src/main.tsx`.
- `index.html`: one Plus Jakarta Sans link (400/500/600/700).

### Shell (`components/layout/DashboardLayout.tsx` and `.css`)

- Shell colours and the sidebar variables now read from the tokens.
- 56px header with a hairline instead of a shadow, and the current page name beside the workspace switcher.
- Sidebar: 13px labels, tinted active row with a 3px bar, no icon bounce, visible keyboard focus.
- One-row header from 600px up; 40px tap targets and 16px content padding at 768px and below.
- The wrapper carries `ws-<industry>` so industry-scoped styles can exist without touching other industries.
- These shell changes apply to every industry that uses `DashboardLayout`.

### Real-estate dashboard

- `pages/dashboard/RealEstateDashboard.tsx` renders `components/dashboard/RealEstateSummary.tsx` (pipeline
  band, inventory and directory band, task strip) and `DashboardCharts` with `variant="bars"`
  (`components/dashboard/BarListCard.tsx`), then Recent activity beside Recent users.
  Styles: `pages/dashboard/RealEstateHome.css`.
- Same service calls, same numbers, same destinations, same permission gates on every action.
- Page height: 997px at 1440 (was 1,977), 1,253 at 1280 (was 2,162), 1,746 at 768 (was 3,444),
  2,432 at 390 (was 4,213). No sideways scroll at any of the four widths.
- `RealEstateOverview.tsx`, `RealEstateDashboard.css` and the default chart variant are untouched because
  the Manager, Sales, Operations, Support and Auditor dashboards still use them.

### List views (`src/styles/crm-screens.css`, real-estate workspace only)

One stylesheet scoped to `.dashboard-wrapper.ws-real-estate .dashboard-content` standardises the page
title and subtitle, primary and secondary buttons, view switches, filter bars and search fields, summary
tiles, tables (12px sentence-case headers, 13px cells, 10px by 14px padding), row actions, pagers, and the
property, project, building and requirement cards (flat surface, hairline border, no hover lift).

Measured at 1440, sidebar collapsed:

| Screen | Before | After |
|---|---|---|
| Leads | 98px rows | 53px rows, no sideways scroll |
| Bookings | 86px rows | 63px rows |
| Contacts | 470px sideways scroll | fits (1,297 of 1,297px), 76px rows |
| Activities | due date ran under the assignee | due date fits its column |
| Rentals | 64px header, 81px rows | 36px header, 58px rows |

Text defect fixed in `pages/leads/Leads.tsx`: two garbled ellipses ("Search leads by name, email, phone,
source…" and "Loading leads…").

### Verification

- Type check: 0 errors. Tests: 19 of 19 files pass. Production build: passes.
- Dashboard: every tile, sub-figure, bar row, task figure, quick action and More-menu item clicked and
  matched against its original destination; Create Lead opens and closes its dialog.
- 16 list views (Leads, Contacts, Accounts, Deals, Buyer requirements, Projects, Buildings, Properties,
  Site visits, Activities, Tasks, Bookings, Customer booking requests, Rentals, Payments, Documents):
  viewed at 1440 in light and dark; scanned at 1280, 768 and 390 for content wider than the viewport
  (none found) and tap targets under 32px (raised to 36px at 768px and below, except the two carousel
  arrows on property and building cards and inline lead links in the Tasks table).

### Dialogs, forms and detail pages (second pass, 2026-12-04)

Files: `src/styles/crm-dialogs.css` (new, imported from `DashboardLayout.tsx` after `crm-screens.css`),
`src/components/common/CrmFormModal.css`, `src/styles/tokens.css` (three new tokens: `--ui-input-bg`,
`--ui-input-disabled-bg`, `--ui-overlay`), detail-page rules appended to `src/styles/crm-screens.css`.
No component logic changed; the only `.tsx` edit is the one import line.

- One dialog look for the real-estate workspace: overlay without blur, panel on the surface colour with a
  1px border and 12px radius, 16px/600 title, 13px subtitle, 32px close button, 20px body padding, hairline
  header and footer, 36px footer buttons (primary, secondary, danger).
- One form look: 13px/500 sentence-case labels, 36px inputs and selects (40px at 640px and below), 14px text,
  6px radius, token background in both themes, primary focus ring, 80px minimum textarea.
- The shared `CrmFormModal` (Lead, Contact, Account and Deal forms; every industry) now reads the same
  tokens instead of its own `--crm-*` colours.
- Headings inside a dialog body are 14px/600 section headings.
- Phone (640px and below): dialogs take the screen width with an 8px gutter, footer buttons do not wrap.
- Import dialog and Export menu (`components/common/import-export`) use the same panel, header, footer,
  dropzone and table tokens.
- Booking form: the "no properties" error notice (inline light-theme colours in `Bookings.tsx`) now follows
  the theme through a CSS attribute selector, and "Add nominee" is a secondary button. The component file
  is unchanged.
- Detail pages: `.ins-card` panels are flat (surface, 1px border, 8px radius, no shadow), 14px/600 panel
  titles, tab bar, alerts, empty states and skeletons on tokens; links on the rental detail page use the
  primary text colour.

Verified in the browser:

- 12 create dialogs (Lead, Contact, Requirement, Project, Building, Property, Site visit, Activity, Task,
  Booking, Payment, Rental agreement) and 24 view and edit dialogs at 1440 in dark; 15 of them again in
  light; 14 at 390 and 8 at 768. Every one: token panel, 16px title, 36px (40px on phone) inputs, no content
  wider than the dialog or the viewport.
- Also opened in dark at 1440: Convert lead, Import leads, Export menu, Document preview, Manual match,
  Requirement details, Update site visit, Agency site visit decision.
- Booking request detail and Rental agreement detail (all seven tabs): light and dark at 1440; 768 and 390
  for overflow.
- Dialogs were only opened and closed. No form was submitted and no delete was confirmed.
- After the last edit of this pass: type check 0 errors, 20 of 20 test files pass, production build passes.

Not opened in this pass: document upload and delete dialogs, the action dialogs on the two detail pages
(record payment, ledger entry, exit request, inspection, hold and offer actions), Bookings row dialogs other
than the overdue dialog.

Left as they are: 11px uppercase field labels in read-only view dialogs; the three-column Type, Status,
Priority row in the task form stays three columns on a phone (the selects are narrow but usable).

### Not done yet

- Dialogs listed as not opened above.
- Agencies, Owner dashboard, Pipelines, Lead scoring, Emails, Reports, Forecast, Workflows, and all
  Administration screens: no screen-specific work (they inherit the shell and tokens only).
- Status badges and cyan price and link colours are still defined per page.
- Project cards keep their blue monogram banner when a project has no cover image.
- Table headers are not sticky (each table sits in its own sideways-scroll wrapper).
- Notification panel, global search results and profile menu are not restyled.
- Other industries get the new shell but not the list standardisation.
- Customer portal, platform admin, owner portal, agency workspace and sign-in pages: untouched in this pass.

### Waiting for a decision (would need a functional change)

- Dashboard: upcoming site visits, recent bookings, overdue payments, period comparisons. The summary
  service does not return these lists or any history.
- Bookings and Rentals have no pagination.
- Sidebar label "Deals & Bookings" opens Deals only; renaming it to "Deals" changes a navigation label.
- Buyer requirements loads slowly because it requests matches once per requirement.
- `MotionConfig reducedMotion="never"` in `DashboardLayout.tsx` overrides the reduced-motion preference.

## Real-estate dashboard, second redesign (2026-12-04)

The user rejected the first pass (eight identical KPI cards, one bar-list form for every breakdown,
page capped at 1440px and centred, Insights block detached). Rebuilt on a 12-column, 8/4 composition:
Sales pipeline strip (Leads, Site visits, Bookings, Open deals) beside a deep-navy Won revenue panel;
Inventory and directory beside Tasks; Lead status (ranked bars), Deals by stage (columns, pipeline order,
gridlines, hover tooltip) and Account status (segmented bar + legend); activity timeline beside users;
Insights styled as part of the page. Meters only where a real part-of-whole exists (qualified of all
leads, active listings of all properties).

- Palette from the user's brief (navy #172554, royal blue #3457D5, teal #0F8B83, warm grey page, status
  colours) in `src/styles/ws-real-estate.css`, scoped to the real-estate workspace with `:has()` on both
  the root and `body` (tokens.css sets dark values on `body.dark`, which shadows root-level overrides).
  Applies to every real-estate screen, its sidebar, header and portalled dialogs; other industries unchanged.
- Files: `RealEstateDashboard.tsx`, `RealEstateHome.css`, `RealEstateSummary.tsx` (adds `RealEstatePortfolio`),
  `BarListCard.tsx` (`form` prop: list / columns / split), `DashboardCharts.tsx` (bars variant only),
  `RecentUsers.tsx` (role class, status dot), `InsightShortcuts.tsx` + `CrmInsights.css` (icons, figure
  vs text values), `DashboardLayout.tsx` (imports the workspace stylesheet).
- Same service calls, numbers, destinations and permission gates. Build, type check, 21 test files pass.
- Checked by screenshot through a temporary harness (real layout and page, API client stubbed with sample
  numbers, deleted afterwards) at 1920 light/dark, 1440, 1366 with sidebar expanded, 1024 dark, 390 dark,
  and the all-empty state; no sideways page overflow, no console errors from the dashboard.
- Live page checked in the browser pane, signed in as the company owner (2026-12-04, by a separate session
  that did not edit these files). Every figure matches the list APIs (leads 16 with 2 qualified, site
  visits 30, bookings 20, open deals 5 of 7, won revenue ₹30,00,000, properties 20 with 2 available,
  contacts 14, accounts 7; all chart rows). No sideways overflow and nothing off-screen at 1440, 1280,
  1024, 768 and 390; paired panels share heights. All 31 links (stages, sub-figures, revenue, figures,
  tasks, chart rows, View All, insight tiles, header actions) open the same destinations as before; the
  More menu opens and closes on Escape. A fresh load has no console errors and no failed requests.
  Type check 0 errors, 21 of 21 test files, production build pass on the settled tree.
- Found, not changed: in light theme the header eyebrow and the section note measure 4.33:1 on the page
  background (guideline 4.5:1). Bar colours are the royal-blue palette above, not the indigo / emerald /
  amber hex values of the earlier KPI brief.
- Not checked: screenshots of the live page (the app window was covered, so the check used measurements),
  and motion (the pane reports reduced motion).

## Real-estate dashboard, third pass: navy overview band (2026-12-04)

Approved direction from the proposal canvas, implemented on the live components:
- Overview band (navy): date and welcome eyebrow, serif page title ("Portfolio overview"; "CRM Workspace"
  stays for agency sessions), the same permission-gated quick actions restyled for navy, then won revenue
  (serif figure, "N won of M deals", won count read from the existing stage breakdown) beside the four
  pipeline stages. Navy loading skeleton.
- Inventory: one square per property, active listings in teal, when there are 1 to 120 properties;
  otherwise the existing meter. Tasks: overdue callout (red only when overdue > 0), bar, pending and
  completed rows. Recent users: new `variant="compact"` on RecentUsers (email under the name); the
  Auditor dashboard keeps the default. Insights: serif forecast, Trash as a dashed utility tile,
  1fr / 1fr / 0.8fr on desktop.
- Font: Newsreader 500/600 added to the existing Google Fonts link in index.html (no serif existed, no
  font package, no CSP). Shell (ws-real-estate.css, CSS only): flat teal active marker, quieter group
  guide line, search uses workspace colours and widens to 480px centred at 1280px and up. No menu
  names, order, routes or permission logic changed.
- Files: index.html, RealEstateDashboard.tsx, RealEstateSummary.tsx, RecentUsers.tsx, RealEstateHome.css,
  ws-real-estate.css.
- Type check 0 errors, production build passes, 21 of 21 test files pass.
- Checked through a temporary harness (stubbed API with sample numbers, deleted afterwards) in Playwright
  at 1920 light (More menu open), 1440 light and dark, 1366 with the sidebar expanded, 390 dark: no
  sideways overflow, no console errors from the dashboard.
- Pending: live-data check signed in as the company owner (the session redirected to /login and this
  run could not sign in).
- Dark background changed to Slate (2026-12-04, chosen by the user after Charcoal was tried and rejected).
  Dark block of `ws-real-estate.css` only: `--ui-bg` #0f172a, `--ui-surface` #1e293b, `--ui-surface-2`
  #263349, `--ui-surface-hover` #233046, `--ui-border` #334155, `--ui-border-strong` #475569,
  `--ui-chart-track` #2d3b52, and `--ui-text-3` lifted to #9aa6ba so it reads on `--ui-surface-2`
  (5.2:1; lowest text contrast on cards is 5.9:1). Applies to every real-estate screen in dark theme;
  light theme unchanged. Seen live at 1440, signed in as the company owner: dashboard renders with the
  new tokens and no sideways overflow. Production build passes.
- Slate follow-up check (same day, live, dark theme): Leads, Contacts, Accounts, Deals, Properties,
  Bookings, Site visits, Tasks, Users, Forecast, Lead scoring and Trash at 1440, the Create Lead and
  Lead view dialogs (opened and closed, nothing submitted), Leads at 768 and the dashboard at 390. No
  sideways overflow anywhere. Two fixes in `src/styles/crm-screens.css` (real-estate scope):
  the pagination bar and its disabled buttons now use the workspace surfaces instead of the fixed
  greys in `Pagination.css`; `.lead-status-badge` text uses a lighter tint in dark theme (was 3.2 to
  3.8:1 on Slate cards, now 6:1 or more; light theme unchanged). Production build passes.
- Slate leftovers fixed (same day, all in `src/styles/crm-screens.css`, real-estate scope, no page
  file edited): in dark theme the text colours that page files fix for both themes are swapped for
  lighter tints of the same hue. Class-based: `.lead-view-label`, `.lead-history-muted`, `.em-muted`,
  `.ins-kpi-note`, `.leads-results-count`, `.ins-pager`, `.leads-loading`, Users `.loading-state`
  (now `--ui-text-3`); `.badge-sold` / `.badge-cancelled`, `.badge-inactive` / `.badge-noshow`,
  `.ins-rank` and `.ins-rank.top`, the "SOLD OUT" stamp, Users Edit and Resend Invite links; the
  recharts legend text uses `--ui-text-2`. Inline colours (Bookings, Site visits) are matched on the
  exact `color: rgb(...)` declaration in the style attribute with `!important`: grey `#64748b`, cyan
  `#0891b2`, red `#ef4444`, sky `#0284c7`, FCFS green `#059669` and blue `#2563eb`. Users screen
  (both themes): table, header row and search box use the workspace surfaces and borders instead of
  the fixed greys in `Users.css`. Checked live in dark at 1440 with the contrast scan on Users,
  Properties, Lead scoring, Site visits, Bookings, Deals and Forecast, plus the Lead view dialog:
  nothing under 4.5:1 apart from the items listed next, no unknown backgrounds, no sideways overflow.
  Light theme checked on Users and Bookings: inline and link colours unchanged; the Users header row
  is now `--ui-surface-2` with `--ui-text-2` text. Production build passes.
- Contrast follow-up (same day, approved by the user): three older items fixed.
  (1) Primary buttons, dark theme: `--ui-primary` in `src/styles/ws-real-estate.css` goes from
  `#5577e6` to `#4a6ce0` (white text 4.06 to 4.65:1) and `--ui-primary-hover` from `#6a89ec` to
  `#4263d6` (5.27:1; hover now deepens instead of lightening, the hover token is only used as a fill
  and border). (2) Avatars, both themes, in `src/styles/crm-screens.css`: `.profile-avatar`,
  `.task-user-avatar` and `.lead-avatar` use `--ui-primary` instead of fixed mid blues (white
  initials were 3.05 to 3.68:1, now 6.05:1 light and 4.65:1 dark); Deals sets its avatar colour
  inline, so that rule carries `!important`. (3) Users screen, light theme: status badge text
  (Active `#1a7a43`, Pending `#9c4a00`, Expired `#b03a2e`, Inactive `#5f6b6c`) and the Edit link
  (`#2b6cb0`) are darker tints of the same hues, 4.8:1 or more; Expired and Inactive were set from
  computed ratios, no row with those states was on screen.
- Tasks screen, dark theme (found during that check): `Tasks.css` tuned its `--tk-*` surfaces to the
  old navy page, so on Slate its cards and filters were darker than the page's other screens. Its
  surface, border and input variables are re-pointed at the workspace tokens from
  `src/styles/crm-screens.css`; `Tasks.css` is not edited.
- Checked live at 1440. Dark: contrast scan on the dashboard, Leads, Contacts, Accounts, Deals,
  Properties, Bookings, Site visits, Tasks, Users, Forecast, Lead scoring and Trash; nothing under
  4.5:1 (the one dashboard flag is the column value that sits above its bar, a scan false positive),
  no sideways overflow. Light: Users rescanned, badges, Edit link and avatars pass. Production build
  passes. Not checked: 768 and 390 widths after these changes; hover and focus states by eye.
- Light-theme contrast pass (same day, approved by the user). Token: light `--ui-text-3` in
  `src/styles/ws-real-estate.css` goes from `#697586` to `#5f6b7c` (4.33 to 5.00:1 on the page, 4.21
  to 4.87:1 on table header rows), so subtitles, table headers, toggles and quiet labels pass on
  every real-estate screen. Everything else is light-only rules in `src/styles/crm-screens.css`
  (`body:not(.dark)`, real-estate scope, text colour only, backgrounds and borders untouched, no page
  file edited): class greys (`.text-dim`, `.leads-results-count`, `.ins-kpi-note`, `.ins-pager`,
  `.lead-view-label`, `.lead-history-muted`, `.em-muted`, header `.sc-profile-trigger-sub`) use
  `--ui-text-3`; recharts legend text uses `--ui-text-2`; darker tints of the same hue for
  `.lead-status-badge` (all five states), `.ins-badge` (hot, warm, cold, converted, dead), `.ins-rank`
  and `.ins-rank.top`, `.contact-pill` (all five tones), Tasks priority badges and the overdue tag,
  `.badge-inactive` / `.badge-noshow`, the "SOLD OUT" stamp, `.btn-overdue-collections` (resting
  state only, its hover fill is unchanged) and `.visit-datetime-badge`; inline colours on Bookings,
  Site visits, Properties and the list error states are matched on the exact `color: rgb(...)`
  declaration with `!important` (grey `#64748b` and `#94a3b8`, cyan, sky, amber, reds, greens, blue).
  Dashboard: the share label on the grey "neutral" split segment uses `--ui-text` (white was
  2.58:1); `RealEstateHome.css` is not edited.
- Checked live at 1440 with the contrast scan in both themes on the dashboard, Leads, Contacts,
  Accounts, Deals, Properties, Bookings, Site visits, Tasks, Users, Forecast, Lead scoring and
  Trash: nothing under 4.5:1 in either theme (the one dashboard flag in each is the column value
  that sits above its bar, a scan false positive), no sideways overflow, dark theme values
  unchanged. Seen by eye in light: dashboard, Leads, Bookings, Site visits. Production build passes.
  Not checked: dialogs in light theme; badge states with no row on screen (set from computed
  ratios); 768 and 390 widths; hover and focus states by eye.
- Forecast chart legend overlap fixed (same day, approved by the user):
  `pages/forecast/SalesForecast.tsx`, display options only. When the month labels are rotated (more
  than five bars) the X axis band is 50px tall instead of the default 30, and the extra bottom
  margin that sat under the legend is removed, so the labels no longer run into the legend. No data,
  fetch or calculation code touched. `src/styles/crm-screens.css`: tooltip rows in `.ins-chart` use
  `--ui-text` instead of the series colour (the pale "Pipeline value" row was unreadable). Checked
  live at 1440 in dark and light with the period set to 3, 6, 12 and 24 months (filter returned to
  6): 11 to 12px between the lowest label and the legend every time, no sideways overflow. Not
  checked: 768 and 390 widths.
- Still open: with 24 months the rotated month labels crowd each other along the axis (the chart
  shows every label; changing that would hide some month names).

## Agencies (company side), first pass (2026-12-04)

Files: `pages/agencies/CompanyAgencyCollaboration.tsx` (header, tabs and Overview markup only),
`pages/agencies/CompanyAgencyCollaboration.css` (rewritten on `--ui-*` tokens; `--ag-*` now alias them).

- Header: title and subtitle left, Refresh (secondary) and Invite Agency (primary) right; Site Visits
  Queue, Property Owners and Open Agency Portal become a row of quiet links under the subtitle.
- Tabs: underline tabs with a count chip (same counts as the old "(n)" labels); scroll sideways on a
  phone (`contain: inline-size` keeps them from widening the page).
- Overview: four flat cards with neutral figures and labelled breakdown rows in place of dot-separated
  sentences. Inventory adds a stacked bar of available / reserved / booked / sold out of the total.
  Each approval row opens the same destination as the old links (site visits page, Offers tab,
  Booking requests tab); Payments has no link, as before. Owners & Mandates and Manage Agency
  Commissions keep their destinations. Waiting counts get a warning chip.
- Whole page: cards, tables, inputs, secondary and primary buttons, badges, alerts, buyer-details box
  and dialog labels on tokens, so every tab follows the workspace palette in light and dark. Page
  padding removed (the shell's content area provides it).
- Same data, handlers, permission gate (`perms.manageConnections` on Invite) and loading / unavailable
  states. Type check 0 errors, production build passes.
- Checked through a temporary harness (API stubbed with the figures from the user's screenshot,
  deleted afterwards) in headless Chrome: 1440 light and dark, 1280 light, 768 dark, 390 light and dark;
  Connected Agencies, Commissions and Real Estate Profile tabs at 1440. No sideways overflow, no console
  errors.
- Booking Requests tab (second pass, same day, after the user flagged the alignment): fixed column
  widths (`table-layout: fixed`, 1140px minimum, scrolls inside its card below that), top-aligned
  cells, 20px side padding flush with the panel header. Request cell: mono reference, booking ref and
  date as quiet lines. Property cell: name, buyer name, phone · email, agency · payment preference on
  plain lines (the boxed mini-table is gone), then price / token / installment chips. Payment cell:
  status badge then Paid / Remaining / Verifying / Next due as aligned label-value rows. Actions: one
  right-aligned column of equal 32px buttons, primary first (Approve / Confirm Booking / Calculate
  Commission), Reject in danger outline, Review Details last. The green "Confirmed" text in the
  action column was dropped (the Status column already shows it). Shortcut strip and panel title
  carry a warning count chip. All inline hex colours in this table replaced by token classes; same
  calculations, handlers and permission checks. Harness-checked with four requests (Requested,
  Approved, two Confirmed) at 1440 light and dark, 1920 dark, 768 dark: no page overflow, no errors.
- Not done: the remaining tabs (Connected Agencies, Property Offers, Commissions, Invitations, and
  the payment-proof panels under the Booking Requests table) still carry their own inline colours;
  the live-data check signed in as the company owner.

## Agency dashboard redesign (2026-12-07)

Presentation only; no API, data-loading, route or business-rule change.

- New order: Needs attention and Quick actions, then the key figures, today's work, token and
  installment status, then charts, inventory and commissions. No section was removed.
- `AgencyNeedsAttention.tsx` counts only records the dashboard already loads
  (`buildAttentionItems`, tested). It does not say "nothing is waiting" when a source failed.
- Key figures are shorter and no longer carry icons. "Add client lead" is the one primary button.
- Agency-wide restraint pass in `AgencyPremium.css`: decorative gradients and blur removed
  (loading shimmer kept).
- Fixed an older double scrollbar: screen-reader text stretched the page (`.agency-content` is now
  the containing block).
- Checked on a temporary page with sample data (since removed): dashboard light and dark at 1440,
  1280, 768 and 390, free and paid variants; the other 11 agency pages render in both themes.
- Second pass, same day (`pages/agency/AgencyDashboard.css`, scoped to `.agd`): welcome header
  with date; four lead figures with icons and a quiet strip of four supporting figures; Action
  center with "Action needed" / "Waiting" labels; six quick actions; Recent activity as a
  timeline; type scale one step up on the dashboard only; dashboard width limit 1840px. Checked
  on sample data at 1440 (light, dark), 768 (light) and 390 (dark), no sideways overflow.
- Third pass, same day (KPI cards and wide screens): lead figures became icon-led cards with one
  accent each; text, padding and gaps now grow with the screen width (limit 2200px); Action
  center and Quick actions each take the full width (action rows side by side, six shortcuts in
  one row) so no card is stretched half empty; empty states are plain centred text; paid
  workspace panels sit under a "Status overview" heading. Checked on sample data, free and paid
  views, at 2200 (light, dark), 1440 (light, dark) and 390, no sideways overflow or cut labels.
- Fourth pass, same day (readability): on the dashboard only, dark-theme supporting text and
  borders are a step brighter (`--ag-text-soft`, `--ag-text-muted`, `--ag-border*` overridden on
  `.agd`), light-theme muted text a step darker; KPI title 16px semibold, number 46px at 1440;
  stronger icon tiles and dividers; Live badge matches button height; "Partner collaboration"
  heading larger; below 1360px header buttons sit under the title and the strip hides its icons.
  Checked on sample data (paid view) at 1440, 1280, 1024, 768 and 390: no sideways overflow, no
  cut text; measured text contrast 8.6:1 or higher in dark.
- Fifth pass, same day (new layout for the top area, asked for by the user): header is its own
  panel with the date as a chip; lead cards have the title left, icon top-right, a full-width
  accent line and less height; the joined strip became four separate small cards with the number
  first (two by two below 1360px). Measured on sample data (paid view, dark) at 1440, 1280, 1024,
  768 and 390: no sideways overflow, no cut text. Light theme and widths above 1440 were not
  seen in a screenshot this pass (preview pane froze).
- Still open: a signed-in check with real data. The "Sales pipeline" panel still repeats the key
  figures; removing it is a product decision.

## Software company workspace (2026-12-08)

Brief: enterprise audit and redesign of the software-company workspace, UI only. Approved with
indigo as the single primary colour. Same rules as above: no backend, route, permission, data or
handler change.

### Audit (signed in as the software-company owner, live data)

- Dashboard: 12 equal KPI tiles in 12 icon hues filled the first screen at 1440 and 1366; status
  colours had no meaning (Planned red, Accepted amber, Sent green, Rejected purple); 88 emoji used
  as icons (🔄 ⏱ 💳 📊 🔒 ⚠️); 33 of 44 targets under 32px; page 1,493px tall at 1440.
- Colour: six primary blues (#0ea5e9, #2563eb, #4a90e2, #3b82f6, #367be8, #4361ee); white on the
  cyan primary 2.77:1; two dark palettes (navy and neutral grey #1f1f1f).
- Stylesheets: five software stylesheets (~6,400 lines) with no shared token and 552 dark-theme
  selectors; about 700 inline styles in the page files, many with fixed light colours (the sprint
  task list was a white box in dark theme).
- Type: titles 24–28px, 23 different inline font sizes (0.65–1.8rem), labels in capitals.
- Tables and forms: row heights 41–111px; dark table headers 3.6:1; light badges 1.9–2.5:1
  (60+ failing text elements per page); 42px inputs, blurred backdrop.
- Responsive: card-grid pages 4,600–5,600px tall on phones; header wraps to two rows at 430/375.
- Modules named in the brief that do not exist here: Employees, Attendance, Leave, Payroll,
  Finance. Expenses and Tasks exist only as tabs of Project delivery.

### What changed

- `styles/crm-screens.css`, `styles/crm-dialogs.css`: the real-estate list, form and dialog rules
  now also apply to `ws-software-company` (`:is(.ws-real-estate, .ws-software-company)`, same
  specificity, real-estate output unchanged).
- `styles/ws-software-repaint.css` (new, generated): every non-dark rule of the four software page
  stylesheets repeated under the workspace scope with colours on tokens, sizes on the 11–24 scale,
  radii 6/8/12, no decorative shadows, lifts or blur. Generated by `swgen.cjs` (scratchpad);
  the page stylesheets are not edited.
- `styles/ws-software.css` (new): one component look for the suite (36px controls, one primary
  button, flat cards, 12px sentence-case table headers over 13px cells, one badge shape, one
  dialog and field look, focus rings), status colours with one meaning each, inline colours,
  inline font sizes and capitals mapped to tokens, Activities, Customer chat, Emails and Reports
  palettes pointed at tokens. Light theme `--ui-text-3` lifted to #5f6e85 (4.5:1 on grey headers).
- `styles/ws-software-dashboard.css` (new): dashboard variables pointed at tokens; KPI tiles in two
  labelled rows ("Delivery", "Sales and follow-ups"), neutral icons except money won (green) and
  overdue (red), whole tile clickable through its existing link; recent lists fixed-layout so
  they never scroll sideways (narrow cards drop the date / number column); charts and lists flat.
- `pages/dashboard/SoftwareCompanyDashboard.tsx`: emoji replaced by lucide icons, two section
  headings, status colour maps (grey not started, blue/indigo in motion, amber waiting, green good,
  red bad), "&gt;" link arrows to "→". Data calls, links, filters and permission states unchanged.
- `pages/software/SoftwareDeliveryReports.tsx`: seven capitalised labels to sentence case.
- `components/layout/DashboardLayout.tsx`: three stylesheet imports.

### Verification

- Suite list screens (Requirements, Estimates, Contracts, Projects, Sprints, Time tracking,
  Delivery reports, Invoices): 0 contrast failures in dark and light at 1440; 0 sideways overflow
  and 0 contrast failures at 768, 430 and 375 (light). Table view (Estimates) 60px rows, no
  overflow. New estimate dialog opened and cancelled at 1440 and 375: 36px fields, 12px radius,
  no blur, labels 13px sentence case. Remaining small targets: 1 checkbox on Time tracking.
- Dashboard: 1920, 1440, 1366 (6 tiles a row, everything above the fold at 1440), 768 (3 a row),
  430 and 375 (2 a row); 0 contrast failures dark and light, 0 overflow, recent lists 0 sideways
  scroll at every width. Clicked: KPI tile, legend filter (`?status=Completed`), "All …", "View
  all", donut centre, header shortcuts: same destinations as before.
- Shared screens in this workspace, scanned at 1440 in light theme before the last fixes:
  0 contrast failures on Leads, Contacts, Accounts, Deals (after the `--ui-text-3` lift), Sales
  targets, Meetings, Forecast, Support tickets, Users, Custom fields, Webhooks, Audit logs, Trash,
  My profile. Failures found and fixed in `ws-software.css` but not yet re-checked in the browser
  (the pane lost its sign-in twice): Activities (tags 2.1:1, white avatar initials), Customer chat
  (avatar, badges, chip), Emails and Reports (white on #3b82f6, 3.7:1), Settings (cyan values
  2.8:1), Subscription (chips 3.3:1, badges 2.0:1), Form builder (#367be8 / #778397), Company
  profile (empty hint 2.5:1, 16px "Add" link). Dark theme of the shared screens not checked.
- Sidebar: Software dashboards, Project delivery and Support and SLA had the same icons as
  Delivery reports, Projects and Support tickets; each now has its own glyph (labels, routes and
  permission checks unchanged). Not seen in the browser yet.
- Still open (browser checks skipped 2026-12-08: no signed-in browser was available): the shared
  screen fixes above in light and dark, the three sidebar icons, and Project delivery, Software
  dashboards and Support and SLA beyond the 1440 scan. Roles in this workspace still has small
  targets (a 20px-tall field and 20px icon buttons); not changed.
- Type check 0 errors; 30 of 30 test files pass; every changed stylesheet and TSX file parses
  with esbuild. Production build passes (`vite build` into a scratch folder, 20 minutes on this
  machine; a first attempt ran out of memory while rendering chunks, Windows error 1455).

### Reported, not changed (behaviour)

- Dialogs: Escape does not close, focus stays behind the dialog, 13 fields in New estimate are not
  tied to their labels, close button "✕" has no accessible name.
- Eight native `alert`/`confirm` calls in the suite.
- The Customer Support sidebar group is defined but not rendered.
- `/api/v1/emails` returns 404 on the Emails screen.

## Stage plan

| Stage | Scope | Status |
|---|---|---|
| 0 | Baseline | Done |
| 1 | Audit | Done |
| 2 | Tokens, base layer, single font load, icon set | Done for tokens, base layer and font (`styles/tokens.css`, `styles/base.css`, one Plus Jakarta Sans link). Icon set unchanged |
| 3 | Shells: Company CRM, then customer portal, platform, owner; agency restraint pass | In progress: Company CRM shell done; the other four not started |
| 4 | Dashboards: Agency Overview refinement, real-estate dashboard, role dashboards | In progress: real-estate dashboard done; role and other industry dashboards not started |
| 5a | CRM core lists: Leads, Contacts, Accounts, Deals | Done for the real-estate workspace: list views, forms and dialogs. Other industries get the shared form dialog only |
| 5b | Real-estate modules | In progress: 12 list views, their dialogs and forms, and the two detail pages done; Agencies, Owner dashboard, Pipelines, Lead scoring and Emails not started |
| 5c | Work management, reports and automation | Not started |
| 5d | Administration and support | Not started |
| 5e | Software delivery suite | In progress: 8 list screens and the dashboard done (2026-12-08); Project delivery, Dashboards, Support and SLA scanned only |
| 5f | Industry dashboards | Not started |
| 5g | Customer portal | Not started |
| 5h | Platform admin | Not started |
| 5i | Owner portal and sign-in pages | Not started |
| 6 | Responsive and accessibility sweep | In progress: dashboard and 16 list views checked at 1440, 1280, 768 and 390; dialogs and the two detail pages at 1440, 768 and 390 |
| 7 | Regression testing against this baseline | Re-run 2026-12-08 after the software workspace pass: type check 0 errors, 30/30 test files, build passes |
| 8 | Final report | Not started |

## Screen inventory and status

Status values: `Not started`, `In progress`, `Done`, `Earlier pass` (redesigned before this brief; needs the restraint review),
`List and dialogs done` (the list view plus the dialogs and forms named in the row, opened and checked in the browser),
`List view done` (page header, actions, filters, summary tiles, table or card grid and pager standardised and verified in the
browser in light and dark at 1440, and for overflow at 1280, 768 and 390; the screen's forms, modals and detail views are not reviewed yet).
Paths are relative to `src/`. `/:industry` is the tenant's industry slug.

### Company CRM (`components/layout/DashboardLayout.tsx`): 64 screens

| Group | Screen | Route | Page file | Status |
|---|---|---|---|---|
| Shell | Sidebar, header, notifications, search | all | components/layout/DashboardLayout.tsx | Done (sidebar, header, content frame; notification panel and search results not restyled) |
| Dashboards | Real estate | /:industry/dashboard | pages/dashboard/RealEstateDashboard.tsx | Navy-band pass 2026-12-04; harness-verified, live-data check of this pass pending |
| Dashboards | Software company | /:industry/dashboard | pages/dashboard/SoftwareCompanyDashboard.tsx | Done (2026-12-08: 1920, 1440, 1366, 768, 430, 375; light and dark; links clicked) |
| Dashboards | Education consulting | /:industry/dashboard | pages/dashboard/EducationConsultingDashboard.tsx | Not started |
| Dashboards | Training institute | /:industry/dashboard | pages/training-institute/TrainingInstituteDashboard.tsx | Not started |
| Dashboards | Digital marketing agency | /:industry/dashboard | pages/digital-marketing/DigitalMarketingAgencyDashboard.tsx | Not started |
| Dashboards | Insurance agency | /:industry/dashboard | pages/insurance/InsuranceAgencyDashboard.tsx | Not started |
| Dashboards | Generic industry | /:industry/dashboard | pages/dashboard/IndustryDashboard.tsx | Not started |
| Dashboards | Manager | /manager/dashboard | pages/dashboard/ManagerDashboard.tsx | Not started |
| Dashboards | Sales | /sales/dashboard | pages/dashboard/SalesDashboard.tsx | Not started |
| Dashboards | Operations | /operations/dashboard | pages/dashboard/OperationsDashboard.tsx | Not started |
| Dashboards | Support | /support/dashboard | pages/dashboard/SupportDashboard.tsx | Not started |
| Dashboards | Auditor | /auditor/dashboard | pages/dashboard/AuditorDashboard.tsx | Not started |
| Sales and CRM | Leads | /:industry/leads | pages/leads/Leads.tsx | List and dialogs done (create, edit, view, convert, delete confirm, import, export menu) |
| Sales and CRM | Contacts | /:industry/contacts | pages/contacts/Contacts.tsx | List and dialogs done |
| Sales and CRM | Accounts | /:industry/accounts | pages/accounts/Accounts.tsx | List and dialogs done |
| Sales and CRM | Deals | /:industry/deals | pages/deals/Deals.tsx | List and dialogs done |
| Sales and CRM | Pipelines | /:industry/pipelines | pages/pipelines/Pipelines.tsx | Not started |
| Sales and CRM | Buyer requirements | /:industry/buyer-requirements | pages/buyer-requirements/BuyerRequirements.tsx | List and dialogs done (add, edit, details, manual match) |
| Sales and CRM | Lead scoring | /:industry/lead-scoring | pages/lead-scoring/LeadScoring.tsx | Not started |
| Sales and CRM | Sales forecast | /:industry/forecast | pages/forecast/SalesForecast.tsx | Not started |
| Sales and CRM | Emails | /:industry/emails | pages/emails/EmailLogs.tsx | Not started |
| Property | Projects | /:industry/projects | pages/projects/Projects.tsx | List and dialogs done |
| Property | Buildings | /:industry/buildings | pages/buildings/Buildings.tsx | List and dialogs done |
| Property | Properties | /:industry/properties | pages/properties/Properties.tsx | List and dialogs done |
| Operations | Site visits | /:industry/site-visits | pages/site-visits/SiteVisits.tsx | List and dialogs done (schedule, details, update outcome, agency decision) |
| Operations | Activities | /:industry/activities | pages/activities/Activities.tsx | List and dialogs done |
| Operations | Tasks | /:industry/tasks | pages/tasks/Tasks.tsx | List and dialogs done |
| Transactions | Bookings | /:industry/bookings | pages/bookings/Bookings.tsx | List and dialogs done (create and overdue dialogs; other row dialogs not opened) |
| Transactions | Customer booking requests | /:industry/customer-booking-requests | pages/booking-workflow/CustomerBookingRequests.tsx | List view done |
| Transactions | Booking request detail | /:industry/customer-booking-requests/:id | pages/booking-workflow/CustomerBookingRequestDetail.tsx | Done (panels, facts, timeline; light and dark at 1440, overflow at 768 and 390; its action dialogs not opened) |
| Transactions | Rentals and leases | /:industry/rentals | pages/rentals/Rentals.tsx | List and dialogs done (new agreement dialog) |
| Transactions | Rental agreement detail | /:industry/rentals/:id | pages/rentals/RentalAgreementDetail.tsx | Done (all seven tabs; light and dark at 1440, overflow at 768 and 390; its record dialogs not opened) |
| Transactions | Owner dashboard | /:industry/owner-dashboard | pages/owner/CrmOwnersConsole.tsx | Not started |
| Transactions | Agencies | /:industry/agencies | pages/agencies/CompanyAgencyCollaboration.tsx | In progress: header, tabs, Overview and page-wide tokens done (harness-checked, live check pending); other tabs keep their own inline colours |
| Transactions | Payments | /:industry/payments | pages/payments/Payments.tsx | List and dialogs done (record and view) |
| Transactions | Documents | /:industry/documents | pages/documents/Documents.tsx | List view done; preview dialog checked, upload and delete dialogs not opened |
| Support | Support tickets | /:industry/support-tickets | pages/support/SupportTickets.tsx | Not started |
| Support | Customer chat | /:industry/customer-chat | pages/customer-chat/CustomerChat.tsx | Not started |
| Reports | Reports | /:industry/reports | pages/dashboard/Reports.tsx | Not started |
| Reports | Workflows and automation | /:industry/workflows | pages/workflows/Workflows.tsx, WorkflowAutomation.tsx | Not started |
| Reports | Form builder | /:industry/form-builder | pages/form-builder/FormBuilder.tsx | Not started |
| Admin | Users | /:industry/users | pages/users/Users.tsx | Not started |
| Admin | Customer portal users | /:industry/customer-portal-users | pages/customer-portal/CustomerPortalUsers.tsx | Not started |
| Admin | Roles | /:industry/roles | pages/roles/Roles.tsx | Not started |
| Admin | Permissions (unreachable today) | /:industry/permissions | pages/permissions/Permissions.tsx | Not started |
| Admin | Settings | /:industry/settings | pages/settings/IndustrySettings.tsx | Not started |
| Admin | Subscription and billing | /:industry/subscription | pages/billing/SubscriptionBilling.tsx | Not started |
| Admin | Custom fields | /:industry/custom-fields | pages/custom-fields/CustomFields.tsx | Not started |
| Admin | Audit logs | /:industry/audit-logs | pages/audit-logs/AuditLogs.tsx | Not started |
| Admin | Trash | /:industry/trash | pages/trash/Trash.tsx | Not started |
| Admin | My profile | /:industry/profile | pages/profile/MyProfile.tsx | Not started |
| Admin | Company profile | /:industry/company | pages/company/CompanyProfile.tsx | Not started |
| Admin | Help | /:industry/help | pages/dashboard/Placeholders.tsx (`Help`) | Not started |
| Software | Requirements | /:industry/software-requirements | pages/software/SoftwareRequirements.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Estimates | /:industry/software-estimates | pages/software/SoftwareEstimates.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375); New estimate dialog checked |
| Software | Contracts | /:industry/software-contracts | pages/software/SoftwareContracts.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Projects | /:industry/software-projects | pages/software/SoftwareProjects.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Sprints | /:industry/software-sprints | pages/software/SoftwareSprints.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Time tracking | /:industry/software-time-tracking | pages/software/SoftwareTimeTracking.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Delivery reports | /:industry/software-delivery-reports | pages/software/SoftwareDeliveryReports.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |
| Software | Project delivery | /:industry/software-project-delivery | pages/software/SoftwareProjectDelivery.tsx | In progress (software layer applied; scanned at 1440 only) |
| Software | Support and SLA | /:industry/software-support-sla | pages/software/SoftwareSupportSla.tsx | In progress (software layer applied; scanned at 1440 only) |
| Software | Invoices | /:industry/software-invoices | pages/software/SoftwareInvoices.tsx | List view done (software workspace, 2026-12-08: light and dark at 1440; 768, 430, 375) |

### Agency workspace (`components/agency/AgencyLayout.tsx`): 14 screens

| Screen | Route | Page file | Status |
|---|---|---|---|
| Shell | /agency/* | components/agency/AgencyLayout.tsx | Earlier pass |
| Dashboard (Agency Overview) | /agency/dashboard | pages/agency/AgencyDashboard.tsx | Redesigned 2026-12-07; signed-in check pending |
| Shared properties | /agency/properties | pages/agency/AgencySharedProperties.tsx | Earlier pass |
| Leads and clients | /agency/leads | pages/agency/AgencyLeads.tsx | Earlier pass |
| Requirements and matches | /agency/requirements | pages/agency/AgencyRequirementsMatches.tsx | Earlier pass |
| Site visits | /agency/site-visits | pages/agency/AgencySiteVisitsOffers.tsx | Earlier pass |
| Property offers | /agency/offers | pages/agency/AgencySiteVisitsOffers.tsx | Earlier pass |
| Bookings | /agency/bookings | pages/agency/AgencyBookings.tsx | Earlier pass |
| Company connections | /agency/connections | pages/agency/AgencyConnections.tsx | Earlier pass |
| Commissions | /agency/commissions | pages/agency/AgencyCommissions.tsx | Earlier pass |
| Team members | /agency/team | pages/agency/AgencyTeam.tsx | Earlier pass |
| Notifications | /agency/notifications | pages/agency/AgencyNotifications.tsx | Earlier pass |
| Upgrade plan | /agency/upgrade | pages/agency/AgencyUpgrade.tsx | Earlier pass |
| Sign-in and onboarding | /agency/login, /agency/onboard | pages/agency/AgencyLogin.tsx, AgencyOnboarding.tsx | Earlier pass |

### Customer portal (`components/portal/CustomerPortalLayout.tsx`): 26 screens

Routes exist under three prefixes (`/portal`, `/customer-portal`, `/customer_portal`). Files are in `pages/portal/`.

| Screen | Sub-path | Page file | Status |
|---|---|---|---|
| Shell and sidebar | all | CustomerPortalLayout.tsx, CustomerPortalSidebar.tsx | Not started |
| Dashboard | dashboard | CustomerPortalDashboard.tsx | Not started |
| Properties, bookings, site visits | properties, bookings, site-visits, real-estate | CustomerPortalRealEstate.tsx | Not started |
| Buyer requirements | buyer-requirements | CustomerPortalBuyerRequirements.tsx | Not started |
| Buyer requirement detail | buyer-requirements/:id | CustomerPortalBuyerRequirementDetail.tsx | Not started |
| Shortlist | shortlist | CustomerPortalShortlist.tsx | Not started |
| Rentals and leases | rentals | CustomerPortalRentals.tsx | Not started |
| Rental detail | rentals/:id | CustomerPortalRentalDetail.tsx | Not started |
| Booking journey | booking-journey | CustomerPortalBookingJourney.tsx | Not started |
| Booking requests | booking-requests | CustomerPortalBookingRequests.tsx | Not started |
| Booking request detail | booking-requests/:id | CustomerPortalBookingRequestDetail.tsx | Not started |
| Software requirements | software-requirements | CustomerPortalSoftwareRequirements.tsx | Not started |
| AI assistant | ai-assistant | CustomerPortalAiAssistant.tsx | Not started |
| Change requests | change-requests | CustomerPortalChangeRequests.tsx | Not started |
| Estimates | estimates | CustomerPortalEstimates.tsx | Not started |
| Contracts | contracts | CustomerPortalContracts.tsx | Not started |
| Projects | projects | CustomerPortalProjects.tsx | Not started |
| Invoices | invoices | CustomerPortalInvoices.tsx | Not started |
| Warranty and AMC | warranties | CustomerPortalWarranties.tsx | Not started |
| Documents | documents | CustomerPortalDocuments.tsx | Not started |
| Messages | chat | CustomerPortalChat.tsx | Not started |
| Tickets | tickets | CustomerPortalTickets.tsx | Not started |
| Ticket detail | tickets/:id | CustomerPortalTicketDetails.tsx | Not started |
| Notifications | notifications | CustomerPortalNotificationsPage.tsx | Not started |
| Profile | profile | CustomerPortalProfile.tsx | Not started |
| Sign-in, forgot, reset, activate | login, forgot-password, reset-password, activate | CustomerPortalLogin.tsx and 3 siblings | Not started |

### Platform admin (`components/platform/PlatformLayout.tsx`): 13 screens

| Screen | Route | Page file | Status |
|---|---|---|---|
| Shell | /platform/* | components/platform/PlatformLayout.tsx | Not started |
| Dashboard (super admin) | /platform/dashboard | pages/platform/PlatformDashboardPage.tsx | Not started |
| Dashboard (manager) | /platform/dashboard | pages/platform/PlatformManagerDashboardPage.tsx | Not started |
| Tenant companies | /platform/tenants | pages/platform/PlatformTenantsPage.tsx | Not started |
| Employees and teams | /platform/employees | pages/platform/PlatformEmployeesTeamsPage.tsx | Not started |
| Roles and permissions | /platform/roles | pages/platform/PlatformRolesPermissionsPage.tsx | Not started |
| Support and knowledge base | /platform/support | pages/platform/PlatformSupportKbPage.tsx | Not started |
| Plans, billing and renewals | /platform/billing | pages/platform/PlatformBillingSubsPage.tsx | Not started |
| Sales and finance | /platform/finance | pages/platform/PlatformSalesFinancePage.tsx | Not started |
| Technical, security and audit | /platform/operations | pages/platform/PlatformTechSecurityAuditPage.tsx | Not started |
| Analytics and settings | /platform/analytics | pages/platform/PlatformAnalyticsSettingsPage.tsx | Not started |
| My profile | /platform/profile | pages/platform/PlatformProfilePage.tsx | Not started |
| Sign-in and change password | /platform/login, /platform/change-password | pages/platform/PlatformLogin.tsx | Not started |

### Owner portal (`components/owner/OwnerPortalLayout.tsx`): 3 screens

| Screen | Route | Page file | Status |
|---|---|---|---|
| Shell | /owner-portal/* | components/owner/OwnerPortalLayout.tsx | Not started |
| Statements and mandates | /owner-portal/dashboard | pages/owner/OwnerDashboard.tsx | Not started |
| Sign-in | /owner-portal/login | pages/owner/OwnerPortalLogin.tsx | Not started |

### Sign-in and account pages (no shell): 10 screens

| Screen | Route | Page file | Status |
|---|---|---|---|
| Login | /login | pages/auth/Login.tsx | Not started |
| Register (company and agency modes) | /register, /agency/register | pages/auth/Register.tsx | Not started |
| MFA | /mfa | pages/auth/MFA.tsx | Not started |
| MFA setup | /mfa-setup | pages/auth/MFASetup.tsx | Not started |
| Forgot password | /forgot-password | pages/auth/ForgotPassword.tsx | Not started |
| Verify reset code | /verify-reset-otp | pages/auth/VerifyResetOTP.tsx | Not started |
| Reset password | /reset-password | pages/auth/ResetPassword.tsx | Not started |
| Accept invitation / set password | /accept-invitation, /set-password | pages/auth/AcceptInvitation.tsx | Not started |
| Complete profile | /complete-profile | pages/auth/CompleteProfile.tsx | Not started |
| Unsubscribe | /unsubscribe | pages/billing/UnsubscribeReminder.tsx | Not started |

## Rendered inspection log

| Date | What was looked at | Result |
|---|---|---|
| 2026-12-04 | Agency workspace, 12 screens, real data, light and dark, 1440px | Earlier pass verified |
| 2026-12-04 | `/login`, `/register`, `/portal/login`, `/forgot-password`, `/platform/login` at 1440px; `/login` and `/platform/login` at 375px | Findings recorded in section 2 |
| 2026-12-04 | Company CRM real-estate workspace as tenant owner: dashboard at 1440, 1280, 768 and 390 (dark) and 1440 (light); sidebar collapsed and expanded; 12 list screens at 1440 | Findings recorded in "Real-estate company workspace" |
| 2026-12-04 | After implementation, as tenant owner: dashboard at 1440, 1280, 768 and 390 (dark) and 1440 (light), every tile, bar row and action clicked through; 16 list views at 1440 in light and dark; the same 16 scanned for sideways overflow and small tap targets at 1280, 768 and 390 | Recorded in "Implementation log" |
| 2026-12-07 | Agency dashboard on sample data, light and dark at 1440, 1280, 768 and 390; other 11 agency pages at 1440 | Recorded in "Agency dashboard redesign" |
| Pending | Customer portal, platform and owner shells while signed in; other industries' dashboards | Needs a signed-in session for each |
