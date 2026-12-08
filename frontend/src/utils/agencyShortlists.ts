/**
 * Saved agency shortlists. The list endpoint returns ids only, so names come from the property
 * lists the agency can already read: its own inventory and the listings partners share with it.
 */
import type { AgencyShortlistRecord } from "../types/agencyWorkflow";

export interface ShortlistProperty {
  id: string;
  name?: string | null;
  city?: string | null;
  unit_number?: string | null;
  company_name?: string | null;
}

export interface SavedShortlistRow {
  id: string;
  requirementId: string;
  leadId: string;
  propertyId: string;
  isOwn: boolean;
  sourceLabel: "Your listing" | "Partner listing";
  /** Null when neither list contains the property any more. */
  propertyName: string | null;
  location: string;
  companyName: string | null;
  status: string;
  createdAt: string;
}

export function shortlistKey(requirementId: string, propertyId: string): string {
  return `${requirementId}:${propertyId}`;
}

export function shortlistedKeyMap(records: AgencyShortlistRecord[]): Record<string, boolean> {
  return Object.fromEntries(records.map((r) => [shortlistKey(r.agency_requirement_id, r.property_id), true]));
}

export function buildSavedShortlistRows(
  records: AgencyShortlistRecord[],
  ownProperties: ShortlistProperty[],
  partnerProperties: ShortlistProperty[]
): SavedShortlistRow[] {
  const own = new Map(ownProperties.map((p) => [p.id, p]));
  const partner = new Map(partnerProperties.map((p) => [p.id, p]));

  return records.map((record) => {
    const isOwn = record.source_type === "own_agency";
    const property = (isOwn ? own : partner).get(record.property_id);
    const name = property?.name
      ? property.unit_number
        ? `${property.name}, unit ${property.unit_number}`
        : property.name
      : null;
    return {
      id: record.id,
      requirementId: record.agency_requirement_id,
      leadId: record.agency_lead_id,
      propertyId: record.property_id,
      isOwn,
      sourceLabel: isOwn ? "Your listing" : "Partner listing",
      propertyName: name,
      location: property?.city || "",
      companyName: isOwn ? null : property?.company_name || null,
      status: record.status,
      createdAt: record.created_at,
    };
  });
}
