import {
  createInitialOwnPropertyForm,
  evaluateOwnPropertiesAccess,
  filterAgencyOwnedProperties,
  formatGroupedPriceDisplay,
  getCurrencySymbol,
  sanitizePriceInput,
  validateAndBuildOwnPropertyPayload,
} from "./agencyOwnPropertiesAccess";
import type { AgencyActorMeResponse } from "../types/agency";
import type { Property } from "../types/property";
import type { EffectivePlanResources } from "../types/subscription";
import type { VerifiedAuthSession } from "../services/authSession";
import type { ModulePermissions } from "./modulePermissions";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

function makeBaseAgencyMe(overrides?: Partial<AgencyActorMeResponse>): AgencyActorMeResponse {
  return {
    agency_id: "ag-paid-1",
    agency_code: "AGN-PAID-01",
    display_name: "Horizon Brokerage",
    operating_mode: "paid_tenant",
    tenant_id: "tenant-ag-1",
    email: "owner@horizon.test",
    role: "agency_owner",
    can_manage_independent_crm: true,
    ...overrides,
  };
}

function makeBaseSession(overrides?: Partial<VerifiedAuthSession & { kind: "crm" }>): VerifiedAuthSession {
  return {
    kind: "crm",
    destination: "/agency/dashboard",
    role: "Tenant Owner",
    crmRole: "TENANT_ADMIN",
    industryRaw: "Real Estate",
    industrySlug: "real-estate",
    tenant: {
      id: "tenant-ag-1",
      name: "Horizon Brokerage",
      industry: "Real Estate",
      business_type: "real_estate_agency",
      dashboard_type: "real_estate_agency",
      agency_id: "ag-paid-1",
      agency_code: "AGN-PAID-01",
    },
    user: { id: "user-1", role: "Tenant Owner", tenant_id: "tenant-ag-1" },
    tenantId: "tenant-ag-1",
    mustChangePassword: false,
    ...overrides,
  } as VerifiedAuthSession;
}

function makeResources(overrides?: Partial<EffectivePlanResources>): EffectivePlanResources {
  return {
    crm_access_allowed: true,
    status: "Trial",
    max_users: 5,
    max_branches: 1,
    storage_limit_gb: 2,
    storage_limit_bytes: 2 * 1024 * 1024 * 1024,
    enabled_modules: ["leads", "properties", "bookings"],
    features: ["core_crm"],
    limits: { leads: 500 },
    usage: { active_users: 1, storage_used_bytes: 0, leads: 0, contacts: 0, deals: 0 },
    ...overrides,
  };
}

const FULL_PERMS: ModulePermissions = {
  view: true,
  create: true,
  update: true,
  delete: true,
};

function makeProperty(overrides?: Partial<Property>): Property {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    tenant_id: "tenant-ag-1",
    name: "Skyline Residency A-402",
    property_type: "Apartment",
    listing_type: "Sale",
    address: "Road No 12, Banjara Hills",
    city: "Hyderabad",
    state: "Telangana",
    country: "India",
    price: 8500000,
    currency: "INR",
    area_unit: "sqft",
    furnishing: "Unfurnished",
    status: "Available",
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

export function runOwnPropertiesTests(): void {
  // 1. Authorized Paid Agency Owner succeeds
  const okAccess = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe(),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession(),
    effectiveResources: makeResources(),
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(okAccess.allowed, true, "Paid Agency Owner must be allowed");
  assertEqual(okAccess.verifiedTenantId, "tenant-ag-1");

  // 2. Free Collaboration agency is denied
  const freeAccess = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe({
      operating_mode: "free_external",
      tenant_id: null,
      can_manage_independent_crm: false,
    }),
    hasDedicatedToken: true,
    hasPaidCrmSession: false,
    verifiedSession: null,
    effectiveResources: null,
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(freeAccess.allowed, false, "Free External agency must be denied");

  // 3. Paid Agency non-owner agent is denied
  const agentAccess = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe({ role: "agency_agent" }),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession({ crmRole: "SALES_USER", role: "Sales User" }),
    effectiveResources: makeResources(),
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(agentAccess.allowed, false, "Agency agent must be denied");

  // 4. Developer company tenant is denied (never expose tenant-owned properties as agency-owned)
  const companyAccess = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe(),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession({
      tenant: {
        id: "tenant-ag-1",
        name: "Developer Co",
        industry: "Real Estate",
        business_type: "real_estate_company",
      },
    }),
    effectiveResources: makeResources(),
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(companyAccess.allowed, false, "Developer company tenant must be denied");

  // 5. Tenant mismatch is denied
  const mismatchAccess = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe({ tenant_id: "tenant-ag-1" }),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession({ tenantId: "tenant-ag-other" }),
    effectiveResources: makeResources(),
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(mismatchAccess.allowed, false, "Cross-tenant mismatch must be denied");

  // 6. Expired subscription or disabled properties module is denied
  const expiredSub = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe(),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession(),
    effectiveResources: makeResources({ crm_access_allowed: false, enabled_modules: [] }),
    propertyPermissions: FULL_PERMS,
  });
  assertEqual(expiredSub.allowed, false, "Expired subscription must be denied");

  // 7. Missing property.view permission is denied
  const noPerm = evaluateOwnPropertiesAccess({
    agencyMe: makeBaseAgencyMe(),
    hasDedicatedToken: false,
    hasPaidCrmSession: true,
    verifiedSession: makeBaseSession(),
    effectiveResources: makeResources(),
    propertyPermissions: { view: false, create: false, update: false, delete: false },
  });
  assertEqual(noPerm.allowed, false, "Missing property.view must be denied");

  // 8. Property list isolation filter blocks other tenants and localStorage fallback items
  const filtered = filterAgencyOwnedProperties(
    [
      makeProperty({ id: "prop-real-1", tenant_id: "tenant-ag-1" }),
      makeProperty({ id: "11111111-1111-1111-1111-111111111111", tenant_id: "tenant-ag-1" }),
      makeProperty({ id: "22222222-2222-2222-2222-222222222222", tenant_id: "tenant-other-agency" }),
      makeProperty({ id: "33333333-3333-3333-3333-333333333333", tenant_id: "5d382613-ee83-42f0-b1ac-66a0af4506a5" }),
    ],
    "tenant-ag-1"
  );
  assertEqual(filtered.length, 1, "Only backend records belonging to tenant-ag-1 should survive");
  assertEqual(filtered[0]?.id, "11111111-1111-1111-1111-111111111111");

  // 9. Form validation & payload building
  const validForm = createInitialOwnPropertyForm(null);
  validForm.name = "Emerald Villa";
  validForm.price = "12000000";
  validForm.address = "Jubilee Hills";
  validForm.city = "Hyderabad";
  validForm.state = "Telangana";
  const built = validateAndBuildOwnPropertyPayload(validForm, null);
  assertEqual(built.ok, true, "Valid Sale property form should build");
  if (built.ok) {
    assertEqual(built.payload.price_frequency, "One-time");
    assertEqual(built.payload.unit_number, null);
  }

  // Invalid min > max floor price check
  validForm.minimum_acceptable_price = "15000000";
  const invalidFloor = validateAndBuildOwnPropertyPayload(validForm, null);
  assertEqual(invalidFloor.ok, false, "Minimum acceptable price > price must fail");

  // 10. Currency display & separator formatting
  assertEqual(getCurrencySymbol("INR"), "₹");
  assertEqual(getCurrencySymbol("USD"), "$");
  assertEqual(sanitizePriceInput("75,00,000.50"), "7500000.50");
  assertEqual(formatGroupedPriceDisplay("7500000", "INR"), "75,00,000");
  assertEqual(formatGroupedPriceDisplay("250000", "USD"), "250,000");
}

runOwnPropertiesTests();
console.log("✓ All Agency Own Properties access, isolation, and validation tests passed!");
