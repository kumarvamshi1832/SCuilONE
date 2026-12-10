import {
  buildPortalRequirementPayload,
  emptyPortalRequirementForm,
  validatePortalRequirementForm,
  type PortalRequirementFormValues,
} from "./portalRequirementForm";

function assertEqual<T>(actual: T, expected: T, message: string): void {
  if (actual !== expected) throw new Error(`${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
}
function assertTrue(value: unknown, message: string): void {
  if (!value) throw new Error(`${message}: expected a truthy value`);
}

const VALID: PortalRequirementFormValues = {
  ...emptyPortalRequirementForm(),
  title: "  Booking app ",
  description: "  Customers book slots online.  ",
};
const errorsFor = (patch: Partial<PortalRequirementFormValues>) => validatePortalRequirementForm({ ...VALID, ...patch });

// valid minimal form
assertEqual(Object.keys(errorsFor({})).length, 0, "a title and description are enough");

// required and length rules
assertTrue(errorsFor({ title: "   " }).title, "blank title rejected");
assertTrue(errorsFor({ title: "ab" }).title, "2-character title rejected");
assertEqual(errorsFor({ title: "abc" }).title, undefined, "3-character title accepted");
assertTrue(errorsFor({ title: "a".repeat(201) }).title, "201-character title rejected");
assertTrue(errorsFor({ description: "" }).description, "blank description rejected");
assertTrue(errorsFor({ description: "abcd" }).description, "4-character description rejected");
assertTrue(errorsFor({ description: "a".repeat(10001) }).description, "over-long description rejected");
assertTrue(errorsFor({ platforms: "a".repeat(1001) }).platforms, "platforms limit");
assertTrue(errorsFor({ integrations: "a".repeat(1001) }).integrations, "integrations limit");
assertTrue(errorsFor({ notes: "a".repeat(4001) }).notes, "notes limit");
assertTrue(errorsFor({ softwareType: " " }).softwareType, "blank software type rejected");

// budgets
assertTrue(errorsFor({ minBudget: "-1" }).minBudget, "negative minimum rejected");
assertTrue(errorsFor({ maxBudget: "abc" }).maxBudget, "non-numeric maximum rejected");
assertTrue(errorsFor({ minBudget: "5000", maxBudget: "4000" }).maxBudget, "maximum below minimum rejected");
assertEqual(errorsFor({ minBudget: "4000", maxBudget: "4000" }).maxBudget, undefined, "equal budgets accepted");
assertEqual(errorsFor({ minBudget: "0" }).minBudget, undefined, "zero minimum accepted");
assertEqual(errorsFor({ maxBudget: "9000" }).maxBudget, undefined, "maximum alone accepted");

// payload
const minimal = buildPortalRequirementPayload(VALID);
assertEqual(minimal.title, "Booking app", "title trimmed");
assertEqual(minimal.description, "Customers book slots online.", "description trimmed");
assertEqual(minimal.software_type, "Web Application", "default software type");
assertEqual(minimal.priority, "Medium", "default priority");
assertEqual(minimal.currency, "INR", "currency");
assertEqual(minimal.platforms, null, "empty platforms sent as null");
assertEqual(minimal.integrations, null, "empty integrations sent as null");
assertEqual(minimal.min_budget, null, "empty minimum sent as null");
assertEqual(minimal.max_budget, null, "empty maximum sent as null");
assertEqual(minimal.target_date, null, "empty date sent as null");
assertEqual(minimal.customer_visible_notes, null, "empty notes sent as null");

const full = buildPortalRequirementPayload({
  ...VALID,
  platforms: " Web, iOS ",
  integrations: "Razorpay",
  minBudget: "100000",
  maxBudget: "250000.50",
  targetDate: "2027-03-31",
  priority: "Urgent",
  notes: " call after 5pm ",
});
assertEqual(full.platforms, "Web, iOS", "platforms trimmed");
assertEqual(full.min_budget, 100000, "minimum is a number");
assertEqual(full.max_budget, 250000.5, "maximum is a number");
assertEqual(full.target_date, "2027-03-31", "date passed through");
assertEqual(full.priority, "Urgent", "priority passed through");
assertEqual(full.customer_visible_notes, "call after 5pm", "notes trimmed");
assertEqual(Object.keys(full).sort().join(","), "currency,customer_visible_notes,description,integrations,max_budget,min_budget,platforms,priority,software_type,target_date,title", "only the backend's field names are sent");

console.log("portalRequirementForm: all assertions passed");
