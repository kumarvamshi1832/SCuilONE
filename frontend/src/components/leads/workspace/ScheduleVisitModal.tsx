import { useState } from "react";
import { createSiteVisit } from "../../../services/siteVisitService";
import type { BuyerRequirement } from "../../../types/buyerRequirement";
import type { PropertyMatch } from "../../../types/propertyMatch";
import type { Property } from "../../../types/property";
import type { User } from "../../../types/user";
import CrmFormModal from "../../common/CrmFormModal";
import { toDateInput, toNaiveUtc } from "../../../utils/leadWorkspace";
import { Field, ModalFrame, UserOptions, useSubmit, type WorkspaceUser } from "./LeadActionModals";

interface ScheduleVisitModalProps {
  leadName: string;
  requirements: BuyerRequirement[];
  matches: PropertyMatch[];
  properties: Record<string, Property>;
  users: User[];
  me: WorkspaceUser;
  canCreateRequirement: boolean;
  canMatch: boolean;
  onCreateRequirement: () => void;
  onMatchProperties: (requirement: BuyerRequirement) => void;
  onClose: () => void;
  onSaved: (message: string) => void;
}

/** Books a visit through the existing Site Visits API, which requires a property matched to a buyer requirement. */
export default function ScheduleVisitModal({
  leadName,
  requirements,
  matches,
  properties,
  users,
  me,
  canCreateRequirement,
  canMatch,
  onCreateRequirement,
  onMatchProperties,
  onClose,
  onSaved,
}: ScheduleVisitModalProps) {
  const open = requirements.filter((r) => r.status !== "Closed");
  const [form, setForm] = useState({ matchId: "", date: "", start: "", end: "", assignedTo: "" });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));
  const openMatches = matches.filter((m) => open.some((r) => r.id === m.buyer_requirement_id));

  if (!openMatches.length) {
    const requirement = open[0];
    return (
      <CrmFormModal
        title="Schedule Site Visit"
        onClose={onClose}
        footer={
          <>
            <button type="button" className="crm-btn crm-btn-secondary" onClick={onClose}>
              Close
            </button>
            {!requirement && canCreateRequirement && (
              <button type="button" className="crm-btn crm-btn-primary" onClick={onCreateRequirement}>
                Create buyer requirement
              </button>
            )}
            {requirement && canMatch && (
              <button type="button" className="crm-btn crm-btn-primary" onClick={() => onMatchProperties(requirement)}>
                Match properties
              </button>
            )}
          </>
        }
      >
        <p className="crm-muted-text">
          {requirement
            ? `A site visit is booked against a matched property. ${leadName}'s requirement has no matched property yet.`
            : `A site visit is booked against a matched property. Create a buyer requirement for ${leadName} first.`}
        </p>
      </CrmFormModal>
    );
  }

  const submit = () => {
    if (!form.matchId) return setError("Select the property to visit.");
    const start = new Date(`${form.date}T${form.start}`);
    const end = new Date(`${form.date}T${form.end}`);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return setError("Enter the date, start time and end time.");
    if (start.getTime() <= Date.now()) return setError("A site visit must be scheduled for a future date and time.");
    if (end <= start) return setError("The end time must be after the start time.");

    void run(async () => {
      await createSiteVisit({
        property_match_id: form.matchId,
        scheduled_start: toNaiveUtc(start),
        scheduled_end: toNaiveUtc(end),
        assigned_to: form.assignedTo || null,
      });
      onSaved("Site visit scheduled");
    }, "The site visit could not be scheduled.");
  };

  return (
    <ModalFrame
      title="Schedule Site Visit"
      description={`Visit for ${leadName}`}
      formId="lead-visit-form"
      submitLabel="Schedule visit"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="visit-match" label="Matched property" required full>
        <select id="visit-match" value={form.matchId} onChange={(e) => set("matchId", e.target.value)} required>
          <option value="">Select property</option>
          {openMatches.map((match) => {
            const property = properties[match.property_id];
            return (
              <option key={match.id} value={match.id}>
                {property ? [property.name, property.city].filter(Boolean).join(", ") : `Property ${match.property_id.slice(0, 8)}`}
              </option>
            );
          })}
        </select>
      </Field>
      <Field id="visit-date" label="Visit date" required>
        <input id="visit-date" type="date" value={form.date} min={toDateInput(new Date())} onChange={(e) => set("date", e.target.value)} required />
      </Field>
      <Field id="visit-assignee" label="Sales executive">
        <select id="visit-assignee" value={form.assignedTo} onChange={(e) => set("assignedTo", e.target.value)}>
          <option value="">Match owner (automatic)</option>
          <UserOptions users={users} me={me} />
        </select>
      </Field>
      <Field id="visit-start" label="Start time" required>
        <input id="visit-start" type="time" value={form.start} onChange={(e) => set("start", e.target.value)} required />
      </Field>
      <Field id="visit-end" label="End time" required>
        <input id="visit-end" type="time" value={form.end} onChange={(e) => set("end", e.target.value)} required />
      </Field>
    </ModalFrame>
  );
}
