export interface Contact {
  id: string;
  tenant_id: string;
  account_id?: string | null;
  full_name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  job_title: string | null;
  address: string | null;
  source: string | null;
  assigned_to: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ContactCreate {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  job_title?: string | null;
  address?: string | null;
  source?: string | null;
  account_id?: string | null;
  assigned_to?: string | null;
  notes?: string | null;
  allow_duplicate?: boolean;
  duplicate_override_reason?: string | null;
}

export interface ContactUpdate {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  job_title?: string | null;
  address?: string | null;
  source?: string | null;
  account_id?: string | null;
  assigned_to?: string | null;
  notes?: string | null;
}

/** A booking linked to a contact (e.g. an approved agency booking). */
export interface ContactBookingLink {
  booking_id: string;
  booking_reference: string;
  booking_status: string;
  request_id: string | null;
  request_status: string | null;
  property_id: string;
  property_name: string | null;
  property_city: string | null;
  agency_id: string | null;
  agency_name: string | null;
  agreed_price: string | null;
  booking_amount: string | null;
}

/** Agency origin, bookings and customer portal state of one contact. */
export interface ContactRelationship {
  contact_id: string;
  source: string | null;
  agency_name: string | null;
  alternate_phone: string | null;
  bookings: ContactBookingLink[];
  portal_status?:
    | "Not Invited"
    | "Invitation Pending"
    | "Invitation Sent"
    | "Registered"
    | "Invitation Expired"
    | "Invitation Failed"
    | "Suspended";
  contact_status?: "Active" | "Pending Invitation";
  portal_user_id?: string | null;
  invited_at?: string | null;
  invitation_expires_at?: string | null;
  last_error?: string | null;
}
