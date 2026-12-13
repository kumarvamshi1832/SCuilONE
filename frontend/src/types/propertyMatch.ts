import type { Property } from "./property";

export interface PropertyMatch {
  id: string;
  tenant_id: string;
  buyer_requirement_id: string;
  property_id: string;
  assigned_to?: string | null;
  created_by?: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  // Enriched UI fields
  property_name?: string | null;
  property_unit_number?: string | null;
  property_address?: string | null;
  property_city?: string | null;
  property_state?: string | null;
  property_postal_code?: string | null;
  property_price?: number | null;
  property_bedrooms?: number | null;
  property_area?: number | null;
  property_area_unit?: string | null;
  property_type?: string | null;
  property_primary_image_url?: string | null;
  buyer_name?: string;
  assigned_to_name?: string;
  property?: Property;
}

export interface PropertyMatchCreate {
  buyer_requirement_id: string;
  property_id: string;
  assigned_to?: string | null;
}

