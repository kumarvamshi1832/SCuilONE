import { PROPERTY_STATUSES, PROPERTY_TYPES, LISTING_TYPES, FURNISHING_TYPES, AREA_UNITS } from "../types/property";
import type { Property, PropertyCreate, PropertyUpdate } from "../types/property";
import type { AgencyActorMeResponse } from "../types/agency";
import type { EffectivePlanResources } from "../types/subscription";
import type { VerifiedAuthSession } from "../services/authSession";
import type { ModulePermissions } from "./modulePermissions";

export const OWN_PROPERTY_FILTER_STATUSES = [
  ...PROPERTY_STATUSES,
  "Leased",
] as const;

export const BOOKING_MANAGED_PROPERTY_STATUSES = new Set<string>([
  "Reserved",
  "Sold",
  "Rented",
  "Leased",
]);

export const MANUAL_EDITABLE_PROPERTY_STATUSES = ["Available", "Inactive"] as const;

export interface OwnPropertiesAccessResult {
  allowed: boolean;
  verifiedTenantId: string | null;
  permissions: ModulePermissions;
  reason: string | null;
}

const DENIED_PERMISSIONS: ModulePermissions = {
  view: false,
  create: false,
  update: false,
  delete: false,
};

/**
 * Strictly verify whether the current signed-in user is a Paid Agency Owner
 * with active CRM subscription access, the properties module enabled, and property permissions.
 */
export function evaluateOwnPropertiesAccess(params: {
  agencyMe: AgencyActorMeResponse | null | undefined;
  hasDedicatedToken: boolean;
  hasPaidCrmSession: boolean;
  verifiedSession: VerifiedAuthSession | null;
  effectiveResources: EffectivePlanResources | null;
  propertyPermissions: ModulePermissions;
}): OwnPropertiesAccessResult {
  const {
    agencyMe,
    hasDedicatedToken,
    hasPaidCrmSession,
    verifiedSession,
    effectiveResources,
    propertyPermissions,
  } = params;

  if (hasDedicatedToken || !hasPaidCrmSession) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Paid CRM agency authentication is required.",
    };
  }

  if (
    !agencyMe ||
    agencyMe.operating_mode !== "paid_tenant" ||
    !agencyMe.can_manage_independent_crm ||
    !agencyMe.tenant_id
  ) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Own Properties requires an active Paid Agency workspace.",
    };
  }

  if (agencyMe.role !== "agency_owner") {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Only Paid Agency Owners can manage own agency properties.",
    };
  }

  if (!verifiedSession || verifiedSession.kind !== "crm") {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Verified CRM session not found.",
    };
  }

  if (
    verifiedSession.industrySlug !== "real-estate" ||
    verifiedSession.tenant?.business_type !== "real_estate_agency"
  ) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Own Properties is restricted to Paid Real Estate Agency tenants.",
    };
  }

  if (verifiedSession.crmRole !== "TENANT_ADMIN") {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Only Paid Agency Owners hold management access to own properties.",
    };
  }

  if (!verifiedSession.tenantId || verifiedSession.tenantId !== agencyMe.tenant_id) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "Agency tenant context mismatch.",
    };
  }

  if (
    !effectiveResources ||
    !effectiveResources.crm_access_allowed ||
    !Array.isArray(effectiveResources.enabled_modules) ||
    !effectiveResources.enabled_modules.includes("properties")
  ) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason:
        effectiveResources?.reason ||
        "Your subscription does not currently allow access to the Properties module.",
    };
  }

  if (!propertyPermissions.view) {
    return {
      allowed: false,
      verifiedTenantId: null,
      permissions: DENIED_PERMISSIONS,
      reason: "You do not have property.view permission.",
    };
  }

  return {
    allowed: true,
    verifiedTenantId: agencyMe.tenant_id,
    permissions: propertyPermissions,
    reason: null,
  };
}

/**
 * Filter returned Property records to guarantee only real backend records
 * strictly scoped to the verified Paid Agency tenant_id are displayed.
 */
export function filterAgencyOwnedProperties(
  items: Property[],
  verifiedTenantId: string | null
): Property[] {
  if (!verifiedTenantId || !Array.isArray(items)) return [];
  return items.filter(
    (item) =>
      Boolean(item?.id) &&
      !String(item.id).startsWith("prop-") &&
      item.tenant_id === verifiedTenantId
  );
}

export interface OwnPropertyFormValues {
  name: string;
  property_type: string;
  listing_type: string;
  unit_number: string;
  price: string;
  price_frequency: "One-time" | "Monthly" | "Quarterly" | "Yearly";
  currency: string;
  security_deposit: string;
  minimum_term_months: string;
  maximum_term_months: string;
  minimum_acceptable_price: string;
  require_owner_approval: boolean;
  hold_on_offer_acceptance: boolean;
  offer_hold_hours: string;
  area: string;
  area_unit: string;
  bedrooms: string;
  bathrooms: string;
  furnishing: string;
  status: string;
  address: string;
  city: string;
  state: string;
  country: string;
  postal_code: string;
  owner_name: string;
  developer_name: string;
  description: string;
}

export function createInitialOwnPropertyForm(existing?: Property | null): OwnPropertyFormValues {
  const listingType = existing?.listing_type || "Sale";
  const isRental = listingType === "Rent" || listingType === "Lease";
  const rawFreq = existing?.price_frequency;
  const priceFrequency: OwnPropertyFormValues["price_frequency"] = isRental
    ? rawFreq === "Monthly" || rawFreq === "Quarterly" || rawFreq === "Yearly"
      ? rawFreq
      : "Monthly"
    : "One-time";

  return {
    name: existing?.name || "",
    property_type: existing?.property_type || "Apartment",
    listing_type: listingType,
    unit_number: existing?.unit_number || "",
    price: existing?.price !== undefined && existing?.price !== null ? String(existing.price) : "",
    price_frequency: priceFrequency,
    currency: existing?.currency || "INR",
    security_deposit:
      existing?.security_deposit !== undefined && existing?.security_deposit !== null
        ? String(existing.security_deposit)
        : "",
    minimum_term_months:
      existing?.minimum_term_months !== undefined && existing?.minimum_term_months !== null
        ? String(existing.minimum_term_months)
        : "",
    maximum_term_months:
      existing?.maximum_term_months !== undefined && existing?.maximum_term_months !== null
        ? String(existing.maximum_term_months)
        : "",
    minimum_acceptable_price:
      existing?.minimum_acceptable_price !== undefined && existing?.minimum_acceptable_price !== null
        ? String(existing.minimum_acceptable_price)
        : "",
    require_owner_approval: Boolean(existing?.require_owner_approval),
    hold_on_offer_acceptance: Boolean(existing?.hold_on_offer_acceptance),
    offer_hold_hours:
      existing?.offer_hold_hours !== undefined && existing?.offer_hold_hours !== null
        ? String(existing.offer_hold_hours)
        : "48",
    area: existing?.area !== undefined && existing?.area !== null ? String(existing.area) : "",
    area_unit: existing?.area_unit || "sqft",
    bedrooms:
      existing?.bedrooms !== undefined && existing?.bedrooms !== null
        ? String(existing.bedrooms)
        : "",
    bathrooms:
      existing?.bathrooms !== undefined && existing?.bathrooms !== null
        ? String(existing.bathrooms)
        : "",
    furnishing: existing?.furnishing || "Unfurnished",
    status: existing?.status || "Available",
    address: existing?.address || "",
    city: existing?.city || "",
    state: existing?.state || "",
    country: existing?.country || "India",
    postal_code: existing?.postal_code || "",
    owner_name: existing?.owner_name || "",
    developer_name: existing?.developer_name || "",
    description: existing?.description || "",
  };
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  return Number.isFinite(num) ? num : Number.NaN;
}

function parseOptionalInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (!/^\d+$/.test(trimmed)) return Number.NaN;
  return Number.parseInt(trimmed, 10);
}

/**
 * Validate Own Property form values against backend PropertyCreate/PropertyUpdate rules
 * and build a clean API payload.
 */
export function validateAndBuildOwnPropertyPayload(
  values: OwnPropertyFormValues,
  editingProperty?: Property | null
):
  | { ok: true; payload: PropertyCreate | PropertyUpdate }
  | { ok: false; error: string } {
  const name = values.name.trim();
  const address = values.address.trim();
  const city = values.city.trim();
  const state = values.state.trim();
  const country = values.country.trim() || "India";
  const currency = (values.currency.trim() || "INR").toUpperCase();

  if (!name || name.length > 200) {
    return { ok: false, error: "Property name is required (max 200 characters)." };
  }
  if (!(PROPERTY_TYPES as readonly string[]).includes(values.property_type) && values.property_type !== "flat") {
    return { ok: false, error: "Please select a valid property type." };
  }
  if (!(LISTING_TYPES as readonly string[]).includes(values.listing_type)) {
    return { ok: false, error: "Please select a valid listing type." };
  }
  if (!address) {
    return { ok: false, error: "Address is required." };
  }
  if (!city || city.length > 100) {
    return { ok: false, error: "City is required (max 100 characters)." };
  }
  if (!state || state.length > 100) {
    return { ok: false, error: "State is required (max 100 characters)." };
  }
  if (currency.length !== 3) {
    return { ok: false, error: "Currency must be a valid 3-letter ISO code (e.g. INR)." };
  }

  const price = Number(values.price);
  if (!Number.isFinite(price) || price <= 0) {
    return { ok: false, error: "Price must be greater than 0." };
  }

  const isRental = values.listing_type === "Rent" || values.listing_type === "Lease";
  const priceFrequency: OwnPropertyFormValues["price_frequency"] = isRental
    ? values.price_frequency === "One-time"
      ? "Monthly"
      : values.price_frequency
    : "One-time";

  const minAcceptable = parseOptionalNumber(values.minimum_acceptable_price);
  if (minAcceptable !== null) {
    if (!Number.isFinite(minAcceptable) || minAcceptable <= 0) {
      return { ok: false, error: "Minimum acceptable price must be greater than 0." };
    }
    if (minAcceptable > price) {
      return { ok: false, error: "Minimum acceptable price cannot exceed the listing price." };
    }
  }

  const offerHoldHours = parseOptionalInt(values.offer_hold_hours) ?? 48;
  if (!Number.isInteger(offerHoldHours) || offerHoldHours < 1 || offerHoldHours > 720) {
    return { ok: false, error: "Offer hold hours must be between 1 and 720." };
  }

  const securityDeposit = isRental ? parseOptionalNumber(values.security_deposit) : null;
  if (securityDeposit !== null && (!Number.isFinite(securityDeposit) || securityDeposit < 0)) {
    return { ok: false, error: "Security deposit must be 0 or greater." };
  }

  const minTerm = isRental ? parseOptionalInt(values.minimum_term_months) : null;
  if (minTerm !== null && (!Number.isInteger(minTerm) || minTerm < 1 || minTerm > 600)) {
    return { ok: false, error: "Minimum term must be between 1 and 600 months." };
  }

  const maxTerm = isRental ? parseOptionalInt(values.maximum_term_months) : null;
  if (maxTerm !== null && (!Number.isInteger(maxTerm) || maxTerm < 1 || maxTerm > 600)) {
    return { ok: false, error: "Maximum term must be between 1 and 600 months." };
  }

  if (minTerm !== null && maxTerm !== null && minTerm > maxTerm) {
    return { ok: false, error: "Minimum term cannot exceed maximum term." };
  }

  const area = parseOptionalNumber(values.area);
  if (area !== null && (!Number.isFinite(area) || area <= 0)) {
    return { ok: false, error: "Area must be greater than 0." };
  }

  const bedrooms = parseOptionalInt(values.bedrooms);
  if (bedrooms !== null && (!Number.isInteger(bedrooms) || bedrooms < 0 || bedrooms > 100)) {
    return { ok: false, error: "Bedrooms must be a whole number between 0 and 100." };
  }

  const bathrooms = parseOptionalInt(values.bathrooms);
  if (bathrooms !== null && (!Number.isInteger(bathrooms) || bathrooms < 0 || bathrooms > 100)) {
    return { ok: false, error: "Bathrooms must be a whole number between 0 and 100." };
  }

  if (!(AREA_UNITS as readonly string[]).includes(values.area_unit)) {
    return { ok: false, error: "Please select a valid area unit." };
  }
  if (!(FURNISHING_TYPES as readonly string[]).includes(values.furnishing)) {
    return { ok: false, error: "Please select a valid furnishing option." };
  }

  const isExistingBookingManaged =
    Boolean(editingProperty) &&
    BOOKING_MANAGED_PROPERTY_STATUSES.has(String(editingProperty?.status || ""));

  if (!editingProperty && BOOKING_MANAGED_PROPERTY_STATUSES.has(values.status)) {
    return {
      ok: false,
      error: "New properties can only be created with Available or Inactive status.",
    };
  }

  if (
    editingProperty &&
    values.status !== editingProperty.status &&
    (isExistingBookingManaged || BOOKING_MANAGED_PROPERTY_STATUSES.has(values.status))
  ) {
    return {
      ok: false,
      error:
        "Reserved, Sold, Rented, and Leased statuses are controlled by the transaction lifecycle and cannot be changed manually.",
    };
  }

  const unitNumber = values.unit_number.trim() || null;
  if (unitNumber && unitNumber.length > 50) {
    return { ok: false, error: "Unit number cannot exceed 50 characters." };
  }

  const basePayload: PropertyCreate = {
    building_id: editingProperty?.building_id ?? null,
    unit_number: unitNumber,
    name,
    property_type: values.property_type,
    listing_type: values.listing_type,
    description: values.description.trim() || null,
    address,
    city,
    state,
    country,
    postal_code: values.postal_code.trim() || null,
    price,
    currency,
    price_frequency: priceFrequency,
    security_deposit: securityDeposit,
    minimum_term_months: minTerm,
    maximum_term_months: maxTerm,
    minimum_acceptable_price: minAcceptable,
    require_owner_approval: values.require_owner_approval,
    hold_on_offer_acceptance: values.hold_on_offer_acceptance,
    offer_hold_hours: offerHoldHours,
    area,
    area_unit: values.area_unit,
    bedrooms,
    bathrooms,
    furnishing: values.furnishing,
    status: values.status,
    owner_name: values.owner_name.trim() || null,
    developer_name: values.developer_name.trim() || null,
  };

  if (editingProperty && isExistingBookingManaged) {
    // Avoid sending status/listing_type mutations for transaction-locked listings.
    const { status: _s, listing_type: _lt, ...updateSafe } = basePayload;
    return { ok: true, payload: updateSafe };
  }

  return { ok: true, payload: basePayload };
}

export const OWN_PROPERTY_CURRENCIES = [
  { code: "INR", symbol: "₹", label: "INR (₹) – Indian Rupee" },
  { code: "USD", symbol: "$", label: "USD ($) – US Dollar" },
  { code: "EUR", symbol: "€", label: "EUR (€) – Euro" },
  { code: "GBP", symbol: "£", label: "GBP (£) – British Pound" },
  { code: "AED", symbol: "AED", label: "AED – UAE Dirham" },
] as const;

export function getCurrencySymbol(currency?: string | null): string {
  const code = String(currency || "INR").trim().toUpperCase();
  const match = OWN_PROPERTY_CURRENCIES.find((c) => c.code === code);
  return match ? match.symbol : code || "₹";
}

export function sanitizePriceInput(rawInput: string): string {
  const stripped = String(rawInput || "").replace(/,/g, "").replace(/[^\d.]/g, "");
  const dotIdx = stripped.indexOf(".");
  if (dotIdx === -1) return stripped;
  const intPart = stripped.slice(0, dotIdx);
  const decPart = stripped.slice(dotIdx + 1).replace(/\./g, "").slice(0, 2);
  return `${intPart}.${decPart}`;
}

export function formatGroupedPriceDisplay(rawValue: string, currency = "INR"): string {
  const clean = String(rawValue || "").trim();
  if (!clean) return "";
  const dotIdx = clean.indexOf(".");
  const intRaw = dotIdx === -1 ? clean : clean.slice(0, dotIdx);
  const decRaw = dotIdx === -1 ? "" : clean.slice(dotIdx);
  if (!intRaw && decRaw) return `0${decRaw}`;
  const num = Number(intRaw);
  if (!Number.isFinite(num)) return clean;
  const locale = String(currency || "INR").toUpperCase() === "INR" ? "en-IN" : "en-US";
  return `${num.toLocaleString(locale)}${decRaw}`;
}
