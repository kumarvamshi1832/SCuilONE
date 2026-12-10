import { useRef, useState } from "react";
import { createPortalSoftwareRequirement, PORTAL_REQUIREMENT_LIMITS as L, PORTAL_REQUIREMENT_PRIORITIES, type PortalSoftwareRequirement } from "../../services/customerPortalSoftwareService";
import { SOFTWARE_TYPES } from "../../types/softwareRequirement";
import {
  buildPortalRequirementPayload,
  emptyPortalRequirementForm,
  validatePortalRequirementForm,
  type PortalRequirementFormErrors,
  type PortalRequirementFormValues,
} from "../../utils/portalRequirementForm";
import { PortalDialog, usePortalAction } from "./portalSoftwareShared";
import "./PortalSoftware.css";

interface Props {
  onClose: () => void;
  onCreated: (requirement: PortalSoftwareRequirement) => void;
}

/** Customer submits a new project requirement; the software team receives it as a Draft to review. */
export default function PortalRequirementSubmitDialog({ onClose, onCreated }: Props) {
  const [values, setValues] = useState<PortalRequirementFormValues>(emptyPortalRequirementForm);
  const [errors, setErrors] = useState<PortalRequirementFormErrors>({});
  const action = usePortalAction();
  const formRef = useRef<HTMLDivElement>(null);

  const set = <K extends keyof PortalRequirementFormValues>(key: K, value: PortalRequirementFormValues[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    if (errors[key]) setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const submit = () => {
    const found = validatePortalRequirementForm(values);
    setErrors(found);
    const firstKey = Object.keys(found)[0];
    if (firstKey) {
      formRef.current?.querySelector<HTMLElement>(`[data-field="${firstKey}"]`)?.focus();
      return;
    }
    void action.run(
      () => createPortalSoftwareRequirement(buildPortalRequirementPayload(values)),
      (created) => onCreated(created),
      "Your requirement could not be submitted. Please try again."
    );
  };

  const field = (key: keyof PortalRequirementFormValues) => ({
    "data-field": key,
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `req-new-${key}-error` : undefined,
    disabled: action.busy,
  });
  const fieldError = (key: keyof PortalRequirementFormValues) =>
    errors[key] ? (
      <span id={`req-new-${key}-error`} role="alert" style={{ color: "#dc2626", fontSize: "0.8125rem" }}>
        {errors[key]}
      </span>
    ) : null;

  return (
    <PortalDialog title="New requirement" submitLabel="Submit requirement" wide onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error}>
      <div ref={formRef}>
        <p className="cps-muted" style={{ marginTop: 0 }}>
          Tell your software team what you need. They will review it, may share a revised version for your approval, and then prepare an estimate.
        </p>

        <div className="cps-field">
          <label htmlFor="req-new-title">Title *</label>
          <input id="req-new-title" type="text" maxLength={L.titleMax} value={values.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. Customer booking app" {...field("title")} />
          {fieldError("title")}
        </div>

        <div className="cps-field">
          <label htmlFor="req-new-description">Description *</label>
          <textarea id="req-new-description" rows={5} maxLength={L.descriptionMax} value={values.description} onChange={(e) => set("description", e.target.value)} placeholder="What should the software do, and who will use it?" {...field("description")} />
          {fieldError("description")}
        </div>

        <div className="cps-row">
          <div className="cps-field">
            <label htmlFor="req-new-type">Software type *</label>
            <select id="req-new-type" value={values.softwareType} onChange={(e) => set("softwareType", e.target.value)} {...field("softwareType")}>
              {SOFTWARE_TYPES.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
            {fieldError("softwareType")}
          </div>
          <div className="cps-field">
            <label htmlFor="req-new-priority">Priority</label>
            <select id="req-new-priority" value={values.priority} onChange={(e) => set("priority", e.target.value as PortalRequirementFormValues["priority"])} {...field("priority")}>
              {PORTAL_REQUIREMENT_PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </select>
          </div>
          <div className="cps-field">
            <label htmlFor="req-new-date">Target date</label>
            <input id="req-new-date" type="date" value={values.targetDate} onChange={(e) => set("targetDate", e.target.value)} {...field("targetDate")} />
          </div>
        </div>

        <div className="cps-row">
          <div className="cps-field">
            <label htmlFor="req-new-min">Minimum budget (INR)</label>
            <input id="req-new-min" type="number" inputMode="decimal" min={0} step="any" value={values.minBudget} onChange={(e) => set("minBudget", e.target.value)} {...field("minBudget")} />
            {fieldError("minBudget")}
          </div>
          <div className="cps-field">
            <label htmlFor="req-new-max">Maximum budget (INR)</label>
            <input id="req-new-max" type="number" inputMode="decimal" min={0} step="any" value={values.maxBudget} onChange={(e) => set("maxBudget", e.target.value)} {...field("maxBudget")} />
            {fieldError("maxBudget")}
          </div>
        </div>

        <div className="cps-field">
          <label htmlFor="req-new-platforms">Platforms</label>
          <input id="req-new-platforms" type="text" maxLength={L.listMax} value={values.platforms} onChange={(e) => set("platforms", e.target.value)} placeholder="e.g. Web, Android, iOS" {...field("platforms")} />
          {fieldError("platforms")}
        </div>

        <div className="cps-field">
          <label htmlFor="req-new-integrations">Integrations</label>
          <input id="req-new-integrations" type="text" maxLength={L.listMax} value={values.integrations} onChange={(e) => set("integrations", e.target.value)} placeholder="e.g. Payment gateway, WhatsApp, Tally" {...field("integrations")} />
          {fieldError("integrations")}
        </div>

        <div className="cps-field">
          <label htmlFor="req-new-notes">Additional notes</label>
          <textarea id="req-new-notes" rows={3} maxLength={L.notesMax} value={values.notes} onChange={(e) => set("notes", e.target.value)} {...field("notes")} />
          {fieldError("notes")}
        </div>
      </div>
    </PortalDialog>
  );
}
