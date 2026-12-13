export const BUILDING_TYPES = [
  "Residential Tower",
  "Commercial Building",
  "Villa Block",
  "Office Block",
  "Other",
] as const;

export type BuildingType = (typeof BUILDING_TYPES)[number];

export const BUILDING_CONSTRUCTION_STATUSES = [
  "Planning",
  "Under Construction",
  "Completed",
  "On Hold",
] as const;

export const BUILDING_STATUSES = [
  "Active",
  "Inactive",
  "Completed",
  "On Hold",
] as const;

export const BUILDING_IMAGE_CATEGORIES = [
  "Exterior",
  "Interior",
  "Floor Plan",
  "Amenities",
  "Other",
] as const;

export type BuildingImageCategory = (typeof BUILDING_IMAGE_CATEGORIES)[number];

export interface Building {
  id: string;
  tenant_id: string;
  project_id: string;
  name: string;
  building_code?: string | null;
  building_type: BuildingType | string;
  description?: string | null;
  total_floors: number;
  total_units: number;
  construction_status: string;
  start_date?: string | null;
  expected_completion_date?: string | null;
  status: string;
  created_by?: string | null;
  created_at: string;
  updated_at: string;
  // enriched fields if joined
  project_name?: string;
  images?: (BuildingImage | string | { url?: string; image_url?: string })[];
  image_url?: string;
  primary_image_url?: string;
}

export interface BuildingCreate {
  project_id: string;
  name: string;
  building_code?: string | null;
  building_type: string;
  description?: string | null;
  total_floors: number;
  total_units?: number;
  construction_status?: string;
  start_date?: string | null;
  expected_completion_date?: string | null;
  status?: string;
}

export interface BuildingUpdate {
  project_id?: string;
  name?: string;
  building_code?: string | null;
  building_type?: string;
  description?: string | null;
  total_floors?: number;
  total_units?: number;
  construction_status?: string;
  start_date?: string | null;
  expected_completion_date?: string | null;
  status?: string;
}

export interface BuildingImage {
  id: string;
  building_id: string;
  image_url: string;
  image_type: BuildingImageCategory | string;
  is_primary: boolean;
  sort_order: number;
  uploaded_by?: string | null;
  created_at: string;
}

export interface BuildingImageUpdate {
  image_type?: string;
  is_primary?: boolean;
  sort_order?: number;
}

/* ─── Inventory summary / unit generation / release (backend/app/routes/buildings.py) ─── */

/** GET /api/v1/buildings/{id}/summary. Money values are decimal strings exactly as the backend returns them. */
export interface BuildingSummary {
  building_id: string;
  project_id: string;
  building_name: string;
  building_code?: string | null;
  construction_status: string;
  total_floors: number;
  total_units: number;
  available: number;
  reserved: number;
  booked: number;
  sold: number;
  rented_or_leased: number;
  inactive: number;
  total_agreed_value: string;
  verified_sale_collected: string;
  verified_rental_collected: string;
  total_earned: string;
}

/** GET /api/v1/projects/{id}/summary: project-wide rollup plus one BuildingSummary per building. */
export interface ProjectSummary {
  project_id: string;
  project_name: string;
  construction_status: string;
  status: string;
  actual_buildings: number;
  actual_units: number;
  available: number;
  reserved: number;
  booked: number;
  sold: number;
  rented_or_leased: number;
  inactive: number;
  total_agreed_value: string;
  verified_sale_collected: string;
  verified_rental_collected: string;
  total_earned: string;
  buildings: BuildingSummary[];
}

/** POST /api/v1/buildings/{id}/generate-units body (BuildingGenerateUnitsIn). */
export interface BuildingGenerateUnitsPayload {
  start_floor?: number;
  end_floor?: number | null;
  units_per_floor?: number;
  prefix?: string | null;
  property_type?: string;
  listing_type?: string;
}

export interface BuildingGeneratedUnit {
  id: string;
  unit_number: string | null;
  name: string;
  status: string;
}

export interface BuildingGenerateUnitsResult {
  building_id: string;
  building_name: string;
  created_count: number;
  skipped_existing_count: number;
  total_building_units: number;
  created_units: BuildingGeneratedUnit[];
}

/** POST /api/v1/buildings/{id}/release-for-sale body (BuildingReleaseForSaleIn). */
export interface BuildingReleaseForSalePayload {
  mark_building_completed?: boolean;
}

export interface BuildingReleasedUnit {
  id: string;
  unit_number: string | null;
  name: string;
  price?: string;
}

export interface BuildingReleaseForSaleResult {
  building_id: string;
  building_name: string;
  construction_status: string;
  released_count: number;
  skipped_unpriced_count: number;
  released_units: BuildingReleasedUnit[];
  skipped_unpriced_units: BuildingReleasedUnit[];
}

export interface BuildingUnitBookingInfo {
  id: string;
  status: string;
  buyer_name: string;
  buyer_email: string | null;
  buyer_phone: string | null;
  payment_preference: string;
  booking_amount: string;
  agreed_price: string;
  total_paid: string;
  balance_due: string;
  booking_date: string | null;
  updated_at: string | null;
  last_payment_date: string | null;
  last_payment_method: string | null;
  last_payment_reference: string | null;
}

export interface BuildingUnitRentalInfo {
  id: string;
  agreement_type: string;
  status: string;
  customer_name: string;
  customer_email: string | null;
  customer_phone: string | null;
  rent_amount: string;
  deposit_amount: string;
  agreement_start: string | null;
  agreement_end: string | null;
  total_rent_collected: string;
}

export interface BuildingUnitItem {
  id: string;
  unit_number: string | null;
  name: string;
  floor_number: number | null;
  property_type: string;
  listing_type: string;
  status: string;
  status_code: string;
  price: string;
  price_frequency: string;
  currency: string;
  area: number | null;
  area_unit: string;
  bedrooms: number | null;
  bathrooms: number | null;
  furnishing: string;
  description: string | null;
  primary_image_url?: string | null;
  image_count?: number;
  unit_revenue_collected: string;
  booking: BuildingUnitBookingInfo | null;
  rental: BuildingUnitRentalInfo | null;
}

export interface BuildingUnitsResponse {
  building_id: string;
  building_name: string;
  building_code: string | null;
  summary: BuildingSummary;
  units: BuildingUnitItem[];
}
