# Software Company frontend: manual authenticated test matrix

Why this exists: the automated checks in this repository (type check, build, unit tests, render checks) and the fixture-backed browser
checks do **not** prove that the screens work against a real signed-in backend session. No test credentials are stored in the project,
so those checks must be run by a person with a **local test tenant**. Never run the write steps against production data.

Conventions
- Use a disposable software-company tenant and disposable customers. Do not sign, terminate, approve or invoice real records.
- Mark each row Pass / Fail / Blocked and note the date, user role and what you saw.
- "Read-only" rows are safe on any environment. "Write" rows must use test records only.

## A. Staff (sign in as a Tenant Owner first, then repeat the permission rows)

| # | Area | Steps | Expected | Type |
|---|------|-------|----------|------|
| A1 | Contracts list | Open Software Contracts | List loads; cards show number, value, status | Read-only |
| A2 | Contract versions | Open a contract, scroll to *Contract lifecycle* | Timeline lists versions newest first; hashes shown; the notice says snapshots and authors are not returned | Read-only |
| A3 | Contract PDF | Press *Download PDF* | A PDF named after the contract number is saved; opens normally | Read-only |
| A4 | Amendment | *Create amendment* with a reason, cost 0, days 0 | New draft version appears in the timeline | Write (test contract) |
| A5 | Signature evidence | On a Draft/Sent test contract: *Record signature*, tick consent | Status becomes Signed; signer shown in the Signature tile | Write (test contract) |
| A6 | Termination | On a test contract: *Terminate*, reason, tick confirmation | Success text quotes the returned status and date; panel switches to the terminated notice | Write (test contract) |
| A7 | Requirement history | Open a requirement | Latest-revision card, author name, timeline; the limitation note is visible | Read-only |
| A8 | Compare | *Latest vs previous* then *Compare* | Before/after table matches the revision summaries | Read-only |
| A9 | Revision with Urgent | *Create revision*, set priority Urgent, save | Revision saved; reopening the standard *Edit* form keeps working and does not send Urgent | Write (test requirement) |
| A10 | Workflow | Move a test requirement Draft → Internal Review → Customer Review | Status badge updates; customer is notified (check the portal) | Write |
| A11 | Attachment link | *Attachments*: add a valid https link | Card shows *Link saved*, revision and server time. A `javascript:` link is refused client-side | Write |
| A12 | Convert to estimate | Approved test requirement → *Convert to estimate* | Estimate number is shown; a second attempt answers 409 with a readable message | Write |
| A13 | Project health | Project Delivery → *Milestones* | Server totals, overdue, due-in-14-days and health shown; the "individual records cannot be retrieved" notice is present | Read-only |
| A14 | Milestone create/edit | *New Milestone*, then *Edit* status | Appears under *Temporary session data*; totals refresh; **after a page reload it is gone** (expected) | Write |
| A15 | Task attachment | Tasks → *Details* → *Attachments* | Confirmation shows internal-only by default and the "no server time" caveat | Write |
| A16 | Dashboards | Software Dashboards, each tab | Real counts; charts render; no console errors | Read-only |
| A17 | Dashboard restriction | Sign in as Operations User | No Finance tab; management shows the "not kept in this view" notice; no money figures anywhere | Read-only |
| A18 | AI diagnostics | Owner/Admin/Manager/Auditor: *Run check* | Reachability, model, latency | Read-only |
| A19 | Existing modules | Open Projects, Estimates, Invoices, Sprints, Time Tracking, Delivery Reports, Support & SLA | Each opens and lists as before | Read-only |

## B. Customer portal (sign in as a customer of the test tenant)

| # | Area | Steps | Expected | Type |
|---|------|-------|----------|------|
| B1 | Requirements | Requirements → *Details* | Revisions and visible attachments; Approve/Reject only when status is *Customer Review* | Read-only |
| B2 | Requirement decision | Approve or reject (reason required) a test requirement | Status updates; second attempt answers 409 | Write |
| B3 | Project progress | Projects → *Inspect* | Progress, phases, milestones, deliverables, handover shown | Read-only |
| B4 | Milestone approval | Approve a test milestone | Marked approved; repeat answers 409 | Write |
| B5 | Handover | Accept a *Submitted* test handover | Status becomes Customer Accepted | Write |
| B6 | Change requests | Change Requests page | Pending notifications appear with their request number; the dialog states that full details are unavailable | Read-only |
| B7 | Change request decision | Approve or reject a test request | Result message, notification marked read; repeat shows the "already decided" message | Write |
| B8 | Contract signing | Contracts → *Inspect* → *Execute & Sign* | Signing is blocked until consent is ticked; success refreshes the contract | Write (test contract) |
| B9 | Portal PDFs | Download contract, estimate and invoice PDFs | Files save with the document number; a draft returns a readable error | Read-only |
| B10 | Warranty and AMC | Warranty & AMC | Warranties list with project names; AMC reference-entry explanation visible | Read-only |
| B11 | AMC acceptance | Enter a test AMC reference, confirm | Status shown; wrong reference answers with the "not found" message; repeat answers 409 | Write |
| B12 | AI status | AI Assistant | Banner reflects real availability; offline text is shown if the model is down | Read-only |
| B13 | AI conversation | Start, send a message, confirm or revise | Replies come from the server; nothing appears if the request fails | Write |
| B14 | Human chat separation | Messages page vs AI Assistant | The two are separate pages; the AI page links to Messages and labels replies as automated | Read-only |

## C. Cross-cutting

| # | Check | Expected |
|---|-------|----------|
| C1 | Light and dark theme on every page above | Text readable; no invisible buttons or inputs |
| C2 | Widths 1440, 1366, 768, 390 | No horizontal page scroll; dialogs fit the screen; tables scroll inside their own container |
| C3 | Keyboard | Tab reaches every control; Escape closes dialogs; focus is visible |
| C4 | Sessions | After sign-out, protected routes redirect to login; staff and customer sessions never share tokens |
| C5 | Rate limits | Repeated rapid actions show the "wait" message, not a raw error |

## Known backend limits to remember while testing
- No staff list of technical milestones; no list of requirement or task attachments; no customer list of change requests or AMC offers.
- The contract and requirement records omit version, approval and termination details; versions carry no snapshots or authors.
- The management dashboard API returns financial totals to anyone with project access, and contract sign-evidence has no status check on the server. Both need backend fixes; the frontend only avoids showing them.
