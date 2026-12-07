import { renderToString } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import AttachmentForm, { SubmittedAttachmentList } from "./AttachmentForm";
import ContractLifecyclePanel from "./ContractLifecyclePanel";
import MilestonesTab from "./MilestonesTab";
import RequirementLifecyclePanel from "./RequirementLifecyclePanel";
import TaskDetailDialog from "./TaskDetailDialog";
import SoftwareDashboards from "../../pages/software/SoftwareDashboards";
import CustomerPortalChangeRequests from "../../pages/portal/CustomerPortalChangeRequests";
import CustomerPortalWarranties from "../../pages/portal/CustomerPortalWarranties";
import CustomerPortalAiAssistant from "../../pages/portal/CustomerPortalAiAssistant";
import CustomerPortalSoftwareRequirements from "../../pages/portal/CustomerPortalSoftwareRequirements";
import { PortalDialog } from "../portal/portalSoftwareShared";

/**
 * Server-side render smoke test. It renders the screens in Node for their FIRST render (effects and network calls do not
 * run), which catches crashes, missing imports, broken markup and accessibility attributes. It is not a browser test and
 * does not exercise data loading or interaction.
 */
const assert = {
  includes(html: string, text: string, message?: string): void {
    if (!html.includes(text)) throw new Error(`${message ?? "Missing"}: expected markup to include ${JSON.stringify(text)}`);
  },
  excludes(html: string, text: string, message?: string): void {
    if (html.includes(text)) throw new Error(`${message ?? "Unexpected"}: markup must not include ${JSON.stringify(text)}`);
  },
};

class MemoryStorage {
  private store = new Map<string, string>();
  getItem(key: string): string | null {
    return this.store.has(key) ? (this.store.get(key) as string) : null;
  }
  setItem(key: string, value: string): void {
    this.store.set(key, value);
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
  clear(): void {
    this.store.clear();
  }
}
const session = new MemoryStorage();
(globalThis as any).sessionStorage = session;
(globalThis as any).localStorage = new MemoryStorage();
const signInAs = (role: string | null) => {
  session.clear();
  if (role) session.setItem("user", JSON.stringify({ role, full_name: "Test User" }));
};

const inRouter = (node: React.ReactElement) => renderToString(<MemoryRouter initialEntries={["/software-company/x"]}>{node}</MemoryRouter>);

const contract = { id: "c1", contract_number: "CNT-1", title: "Platform build", status: "Sent", currency: "INR", contract_value: 1000, end_date: null };
const requirement = {
  id: "r1",
  title: "Portal",
  description: "d",
  software_type: "Web Application",
  currency: "INR",
  priority: "Medium",
};
const task = {
  id: "t1",
  title: "Build login",
  phase_id: null,
  sprint_id: null,
  parent_task_id: null,
  change_request_id: null,
  status: "Todo",
  priority: "High",
  due_date: null,
  estimated_hours: 4,
  actual_hours: 1,
  is_billable: true,
  is_customer_visible: false,
};
const noop = () => undefined;

function run(): void {
  signInAs("Tenant Owner");

  let html = renderToString(<ContractLifecyclePanel contract={contract} onChanged={noop} />);
  assert.includes(html, "Contract lifecycle");
  assert.includes(html, "Highest recorded version", "the version is labelled as derived, not authoritative");
  assert.includes(html, "Create amendment", "owner can amend");
  assert.includes(html, "Record signature", "a Sent contract can be signed");
  assert.includes(html, "Terminate");
  console.log("✓ Test 1: the contract panel renders its lifecycle actions for an owner");

  signInAs("Read-only / Auditor");
  html = renderToString(<ContractLifecyclePanel contract={contract} onChanged={noop} />);
  assert.includes(html, "Contract lifecycle", "an auditor can view");
  assert.excludes(html, "Create amendment", "an auditor cannot amend");
  assert.excludes(html, "Terminate", "an auditor cannot terminate");
  signInAs("Tenant Owner");
  console.log("✓ Test 2: the contract panel hides write actions from a read-only role");

  html = inRouter(<RequirementLifecyclePanel requirement={requirement} onChanged={noop} />);
  assert.includes(html, "Requirement lifecycle");
  assert.excludes(html, "Latest recorded revision v1", "a revision number must not be invented before history loads");
  assert.includes(html, "No revision recorded yet");
  assert.includes(html, "Create revision");
  assert.includes(html, "Revisions");
  console.log("✓ Test 3: the requirement panel renders");

  html = renderToString(<MilestonesTab projectId="p1" canEdit users={[]} onChanged={noop} />);
  assert.includes(html, "Loading milestones", "the saved list comes from the server");
  assert.excludes(html, "No milestones yet", "an empty list is not claimed before the answer arrives");
  assert.includes(html, "+ New Milestone");
  html = renderToString(<MilestonesTab projectId="p1" canEdit={false} users={[]} onChanged={noop} />);
  assert.excludes(html, "+ New Milestone", "view-only users cannot create");
  console.log("✓ Test 4: the milestone tab loads the saved list and respects edit permission");

  html = renderToString(<AttachmentForm idPrefix="t" defaultCustomerVisible={false} onSubmit={async () => undefined} />);
  assert.includes(html, "The file itself is not uploaded here", "no pretend upload");
  assert.includes(html, 'for="t-url"');
  assert.includes(html, "Visible to the customer in their portal");
  html = renderToString(<SubmittedAttachmentList items={[]} />);
  assert.includes(html, "Added during this visit");
  assert.includes(html, "cannot list attachments saved earlier");
  console.log("✓ Test 5: the attachment form says it links files, and the list separates this visit from stored data");

  html = renderToString(
    <TaskDetailDialog projectId="p" task={task} phaseName="No phase" canEdit submitted={[]} onSubmitted={noop} onAddDependency={noop} onAddComment={noop} onClose={noop} />
  );
  assert.includes(html, 'role="dialog"');
  assert.includes(html, 'aria-modal="true"');
  assert.includes(html, "Build login");
  assert.includes(html, "Add dependency");
  console.log("✓ Test 6: the task detail dialog renders as an accessible modal");

  html = inRouter(<SoftwareDashboards />);
  assert.includes(html, "Software Dashboards");
  assert.includes(html, 'role="tablist"');
  assert.includes(html, "Management");
  assert.includes(html, "Customer AI assistant", "an owner has audit.view, so the diagnostics card shows");
  signInAs("Sales User");
  html = inRouter(<SoftwareDashboards />);
  assert.excludes(html, "Customer AI assistant", "diagnostics need audit.view");
  assert.includes(html, "Sales", "Sales User sees the Sales dashboard");
  signInAs("Operations User");
  html = inRouter(<SoftwareDashboards />);
  assert.excludes(html, ">Finance<", "Operations User has no invoice access, so no Finance tab");
  assert.excludes(html, "Total invoiced", "and no financial figure is rendered");
  signInAs(null);
  html = inRouter(<SoftwareDashboards />);
  assert.includes(html, "No dashboards available for your role");
  signInAs("Tenant Owner");
  console.log("✓ Test 7: dashboards show only the tabs a role may open");

  html = inRouter(<CustomerPortalChangeRequests />);
  assert.includes(html, "Change Requests");
  html = inRouter(<CustomerPortalWarranties />);
  assert.includes(html, "Accept a maintenance contract");
  assert.includes(html, "cannot list maintenance offers", "the discovery limitation is stated");
  html = inRouter(<CustomerPortalAiAssistant />);
  assert.includes(html, "written automatically by an AI assistant", "AI replies are labelled as automated");
  assert.includes(html, "/portal/chat", "and the human chat is linked separately");
  html = inRouter(<CustomerPortalSoftwareRequirements />);
  assert.includes(html, "Project Requirements");
  console.log("✓ Test 8: the customer portal pages render with their honest explanations");

  html = renderToString(
    <PortalDialog title="Confirm" submitLabel="Go" onClose={noop} onSubmit={noop} error="Something failed">
      <p>body</p>
    </PortalDialog>
  );
  assert.includes(html, 'role="dialog"');
  assert.includes(html, 'aria-label="Close dialog"');
  assert.includes(html, "Something failed");
  console.log("✓ Test 9: the portal dialog is an accessible modal that shows errors");

  console.log("All render smoke tests passed.");
}

run();
