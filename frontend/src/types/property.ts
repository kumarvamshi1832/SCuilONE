export const PROPERTY_TYPES = [
  "Apartment",
  "Independent House",
  "Villa",
  "Plot",
  "Commercial",
  "Office",
  "Shop",
  "Warehouse",
  "Other",
] as const;

export type PropertyType = (typeof PROPERTY_TYPES)[number];

/** Same values as the backend ListingType. Rent and Lease listings are priced per Monthly / Quarterly / Yearly period. */
export const LISTING_TYPES = ["Sale", "Rent", "Lease"] as const;

export const PRICE_FREQUENCIES = ["One-time", "Monthly", "Quarterly", "Yearly"] as const;
export type PriceFrequency = (typeof PRICE_FREQUENCIES)[number];
export type ListingType = (typeof LISTING_TYPES)[number];

export const PROPERTY_STATUSES = [
  "Available",
  "Reserved",
  "Sold",
  "Rented",
  "Leased",
  "Inactive",
] as const;
export type PropertyStatus = (typeof PROPERTY_STATUSES)[number];

export const FURNISHING_TYPES = [
  "Unfurnished",
  "Semi-Furnished",
  "Furnished",
] as const;
export type FurnishingType = (typeof FURNISHING_TYPES)[number];

export const AREA_UNITS = ["sqft", "sqm", "sqyd", "acre"] as const;
export type AreaUnit = (typeof AREA_UNITS)[number];

export const PROPERTY_IMAGE_CATEGORIES = [
  "Exterior",
  "Interior",
  "Floor Plan",
  "Amenities",
  "Other",
] as const;
export type PropertyImageCategory = (typeof PROPERTY_IMAGE_CATEGORIES)[number];

export interface Property {
  id: string;
  tenant_id: string;
  created_by?: string | null;
  building_id?: string | null;
  unit_number?: string | null;
  name: string;
  property_type: PropertyType | string;
  listing_type: ListingType | string;
  description?: string | null;
  address: string;
  city: string;
  state: string;
  country: string;
  postal_code?: string | null;
  price: number | string;
  currency: string;
  area?: number | string | null;
  area_unit: AreaUnit | string;
  bedrooms?: number | null;
  bathrooms?: number | null;
  furnishing: FurnishingType | string;
  status: PropertyStatus | string;
  owner_name?: string | null;
  developer_name?: string | null;
  assigned_to?: string | null;
  /** Recurring price period of a Rent / Lease listing ("One-time" for a sale). */
  price_frequency?: PriceFrequency | string;
  security_deposit?: number | string | null;
  minimum_term_months?: number | null;
  maximum_term_months?: number | null;
  /** Offer rules: offers below the minimum cannot be accepted; accepted offers may need owner approval and hold the property. */
  minimum_acceptable_price?: number | string | null;
  require_owner_approval?: boolean;
  hold_on_offer_acceptance?: boolean;
  offer_hold_hours?: number;
  offer_hold_expires_at?: string | null;
  created_at: string;
  updated_at: string;
  // enriched fields
  building_name?: string;
  assigned_to_name?: string;
  primary_image_url?: string;
  images?: PropertyImage[] | string[] | Array<{ url?: string; image_url?: string }>;
}

export interface PropertyCreate {
  building_id?: string | null;
  unit_number?: string | null;
  name: string;
  property_type: string;
  listing_type: string;
  description?: string | null;
  address: string;
  city: string;
  state: string;
  country?: string;
  postal_code?: string | null;
  price: number;
  currency?: string;
  area?: number | null;
  area_unit?: string;
  bedrooms?: number | null;
  bathrooms?: number | null;
  furnishing?: string;
  status?: string;
  owner_name?: string | null;
  developer_name?: string | null;
  assigned_to?: string | null;
  price_frequency?: "One-time" | "Monthly" | "Quarterly" | "Yearly";
  security_deposit?: number | null;
  minimum_term_months?: number | null;
  maximum_term_months?: number | null;
  minimum_acceptable_price?: number | null;
  require_owner_approval?: boolean;
  hold_on_offer_acceptance?: boolean;
  offer_hold_hours?: number;
}

export interface PropertyUpdate {
  building_id?: string | null;
  unit_number?: string | null;
  name?: string;
  property_type?: string;
  listing_type?: string;
  description?: string | null;
  address?: string;
  city?: string;
  state?: string;
  country?: string;
  postal_code?: string | null;
  price?: number;
  currency?: string;
  area?: number | null;
  area_unit?: string;
  bedrooms?: number | null;
  bathrooms?: number | null;
  furnishing?: string;
  status?: string;
  owner_name?: string | null;
  developer_name?: string | null;
  assigned_to?: string | null;
  price_frequency?: "One-time" | "Monthly" | "Quarterly" | "Yearly";
  security_deposit?: number | null;
  minimum_term_months?: number | null;
  maximum_term_months?: number | null;
  minimum_acceptable_price?: number | null;
  require_owner_approval?: boolean;
  hold_on_offer_acceptance?: boolean;
  offer_hold_hours?: number;
}

export interface PropertyImage {
  id: string;
  tenant_id: string;
  property_id: string;
  uploaded_by?: string | null;
  image_url: string;
  public_id: string;
  image_type: PropertyImageCategory | string;
  is_primary: boolean;
  sort_order: number;
  created_at: string;
}

export interface PropertyImageUpdate {
  image_type?: PropertyImageCategory | string;
  is_primary?: boolean;
  sort_order?: number;
}

export interface PropertyInsightMatch {
  match_id: string;
  buyer_requirement_id: string | null;
  title: string;
  buyer_name: string;
  budget_label: string | null;
  status: string;
  fit_score: number;
  created_at: string | null;
}

export interface PropertyInsightVisit {
  id: string;
  scheduled_start: string | null;
  scheduled_end: string | null;
  status: string;
  outcome: string | null;
  customer_name: string | null;
  assigned_to_name: string | null;
}

export interface PropertyInsightBooking {
  id: string;
  kind: string;
  party_name: string;
  status: string;
  amount: number;
  date: string | null;
}

export interface PropertyInsightOffer {
  id: string;
  customer_name: string | null;
  offered_price: number;
  status: string;
  created_at: string | null;
}

export interface PropertyInsightPriceHistory {
  id: string;
  previous_price: number | null;
  new_price: number;
  changed_at: string | null;
  description: string;
}

export interface PropertyInsightActivity {
  id: string;
  title: string;
  category: "audit" | "visit" | "booking" | string;
  timestamp: string | null;
}

export interface PropertyInsights {
  property_id: string;
  building: {
    id: string;
    name: string;
    building_code: string | null;
    project_id: string | null;
    project_name: string | null;
  } | null;
  assigned_to_name: string | null;
  counts: {
    matched_buyers: number;
    offers_count: number;
    site_visits_count: number;
    bookings_count: number;
  };
  matching_requirements: PropertyInsightMatch[];
  site_visits: PropertyInsightVisit[];
  bookings: PropertyInsightBooking[];
  offers: PropertyInsightOffer[];
  price_history: PropertyInsightPriceHistory[];
  activities: PropertyInsightActivity[];
}
