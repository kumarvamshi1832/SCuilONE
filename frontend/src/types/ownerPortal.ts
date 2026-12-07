/* ─── Owner Portal & Property Owner Management Types ─── */

export interface OwnerLoginRequest {
  email: string;
  password: string;
}

export interface OwnerLoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  owner_id: string;
}

export interface OwnerStatementProperty {
  id: string;
  name: string;
  status: string;
  listing_type: string;
}

export interface OwnerStatementPayout {
  id: string;
  collection_mode: "authorized_collection" | "direct_to_owner" | string;
  rent_collected: string;
  management_fee: string;
  net_owner_payout: string;
  management_fee_receivable: string;
  status: string;
  bank_transfer_reference: string | null;
}

export interface OwnerStatementsResponse {
  owner_id: string;
  properties: OwnerStatementProperty[];
  payouts: OwnerStatementPayout[];
}

export interface ApproveMandateResponse {
  id: string;
  status: string;
}

/* ─── CRM Staff Property Owner / Mandate / Payout Types ─── */

export interface CreatePropertyOwnerRequest {
  full_name: string;
  email: string;
  phone?: string | null;
  pan_number?: string | null;
  payout_details?: Record<string, unknown> | null;
  portal_password?: string | null;
}

export interface CreatePropertyOwnerResponse {
  id: string;
  full_name: string;
  portal_enabled: boolean;
  email_sent: boolean;
  email_error?: string | null;
}

export type ManagementFeeType = "percentage" | "fixed";
export type CollectionAuthority = "authorized_collection" | "direct_to_owner";

export interface CreateOwnerMandateRequest {
  owner_id: string;
  property_id: string;
  management_fee_type: ManagementFeeType;
  management_fee_value: number;
  collection_authority: CollectionAuthority;
  starts_at?: string | null;
  expires_at?: string | null;
  termination_notice_days?: number;
  agreement_text?: string | null;
}

export interface CreateOwnerMandateResponse {
  id: string;
  status: string;
  collection_authority: string;
}

/**
 * POST /api/v1/owner-payouts
 * The collected amount is read by the server from a Verified Rent payment and is never trusted from the client:
 *  - `rental_payment_id` is optional; when omitted the server uses the single Verified, not-yet-reconciled Rent
 *    payment of the agreement (HTTP 409 if none, HTTP 422 listing the candidates if several).
 *  - `rent_collected` is optional; when supplied it must equal the verified payment amount exactly (else HTTP 422).
 */
export interface CreateOwnerPayoutRequest {
  mandate_id: string;
  rental_agreement_id: string;
  rental_payment_id?: string | null;
  rent_collected?: number | null;
  commission_deduction?: number;
  approved_expenses?: number;
  notes?: string | null;
}

export interface CreateOwnerPayoutResponse {
  id: string;
  collection_mode: string;
  rent_collected: string;
  management_fee: string;
  net_owner_payout: string;
  management_fee_receivable: string;
  status: string;
}

export interface MarkOwnerPayoutPaidRequest {
  bank_transfer_reference: string;
  notes?: string | null;
}

export interface MarkOwnerPayoutPaidResponse {
  id: string;
  status: string;
  bank_transfer_reference: string;
}

export interface RegisteredOwnerRecord {
  id: string;
  full_name: string;
  email: string;
  phone?: string;
  portal_enabled: boolean;
  email_sent: boolean;
  created_at: string;
}

export interface RegisteredMandateRecord {
  id: string;
  owner_id: string;
  property_id: string;
  property_name?: string;
  status: string;
  collection_authority: string;
  management_fee_type: ManagementFeeType;
  management_fee_value: number;
  created_at: string;
}

export interface RegisteredPayoutRecord extends CreateOwnerPayoutResponse {
  mandate_id: string;
  rental_agreement_id: string;
  bank_transfer_reference?: string | null;
  created_at: string;
}
