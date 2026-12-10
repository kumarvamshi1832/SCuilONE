import {
  PORTAL_REQUIREMENT_LIMITS as L,
  type PortalRequirementPriority,
  type PortalSoftwareRequirementCreate,
} from "../services/customerPortalSoftwareService";

export interface PortalRequirementFormValues {
  title: string;
  description: string;
  softwareType: string;
  platforms: string;
  integrations: string;
  minBudget: string;
  maxBudget: string;
  targetDate: string;
  priority: PortalRequirementPriority;
  notes: string;
}

export type PortalRequirementFormErrors = Partial<Record<keyof PortalRequirementFormValues, string>>;

export const emptyPortalRequirementForm = (): PortalRequirementFormValues => ({
  title: "",
  description: "",
  softwareType: "Web Application",
  platforms: "",
  integrations: "",
  minBudget: "",
  maxBudget: "",
  targetDate: "",
  priority: "Medium",
  notes: "",
});

const parseBudget = (raw: string): number | null | "invalid" => {
  const text = raw.trim();
  if (!text) return null;
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 ? value : "invalid";
};

/** Mirrors the backend limits so mistakes are caught before a request is made. */
export function validatePortalRequirementForm(values: PortalRequirementFormValues): PortalRequirementFormErrors {
  const errors: PortalRequirementFormErrors = {};
  const title = values.title.trim();
  const description = values.description.trim();

  if (!title) errors.title = "Enter a title for the requirement.";
  else if (title.length < L.titleMin) errors.title = `The title must be at least ${L.titleMin} characters.`;
  else if (title.length > L.titleMax) errors.title = `The title can be at most ${L.titleMax} characters.`;

  if (!description) errors.description = "Describe what you need.";
  else if (description.length < L.descriptionMin) errors.description = `The description must be at least ${L.descriptionMin} characters.`;
  else if (description.length > L.descriptionMax) errors.description = `The description can be at most ${L.descriptionMax} characters.`;

  if (values.softwareType.trim().length < 2) errors.softwareType = "Choose a software type.";
  if (values.platforms.length > L.listMax) errors.platforms = `Platforms can be at most ${L.listMax} characters.`;
  if (values.integrations.length > L.listMax) errors.integrations = `Integrations can be at most ${L.listMax} characters.`;
  if (values.notes.length > L.notesMax) errors.notes = `Notes can be at most ${L.notesMax} characters.`;

  const min = parseBudget(values.minBudget);
  const max = parseBudget(values.maxBudget);
  if (min === "invalid") errors.minBudget = "Enter a valid amount of 0 or more.";
  if (max === "invalid") errors.maxBudget = "Enter a valid amount of 0 or more.";
  if (typeof min === "number" && typeof max === "number" && max < min) errors.maxBudget = "The maximum budget cannot be less than the minimum.";

  return errors;
}

/** Builds the request body; call only after validation passes. Empty optional fields are sent as null. */
export function buildPortalRequirementPayload(values: PortalRequirementFormValues): PortalSoftwareRequirementCreate {
  const optional = (text: string): string | null => (text.trim() ? text.trim() : null);
  const min = parseBudget(values.minBudget);
  const max = parseBudget(values.maxBudget);
  return {
    title: values.title.trim(),
    description: values.description.trim(),
    software_type: values.softwareType.trim(),
    platforms: optional(values.platforms),
    integrations: optional(values.integrations),
    min_budget: typeof min === "number" ? min : null,
    max_budget: typeof max === "number" ? max : null,
    currency: "INR",
    target_date: values.targetDate || null,
    priority: values.priority,
    customer_visible_notes: optional(values.notes),
  };
}
