/* ─── Request Types ─── */

export interface CheckEmailRequest {
  email: string;
}

export interface RegisterRequest {
  company_name: string;
  company_email: string;
  phone: string;
  industry: string;
  business_type?: "real_estate_company" | "real_estate_agency";
  rera_registration_number?: string;
  city?: string;
  state?: string;
  office_address?: string;
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
}

export interface VerifyOTPRequest {
  email: string;
  otp: string;
}

export interface ResendOTPRequest {
  email: string;
  type?: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface VerifyMFARequest {
  mfa_token?: string;
  code?: string;
  email?: string;
  otp_code?: string;
  temp_token?: string;
}

export interface MFAEnrollmentStartRequest {
  mfa_token: string;
  reset?: boolean;
}

export interface MFAEnrollmentVerifyRequest {
  mfa_token: string;
  code: string;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface VerifyResetOTPRequest {
  email: string;
  otp: string;
}

export interface ResetPasswordRequest {
  email: string;
  reset_token: string;
  new_password: string;
  confirm_password: string;
}

export interface ChangeTemporaryPasswordRequest {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export interface AcceptInvitationRequest {
  invitation_token: string;
  password: string;
  confirm_password: string;
}

/* ─── Response Types ─── */

export interface User {
  id?: string;
  name?: string;
  email?: string;
  photo_url?: string | null;
  phone?: string;
  designation?: string;
  department?: string;
  employee_id?: string;
  location?: string;
}

export interface CheckEmailResponse {
  email: string;
  exists: boolean;
  is_active: boolean;
  message: string;
}

export interface VerifyResetOTPResponse {
  message: string;
  reset_token: string;
}

export interface MFAEnrollmentStartResponse {
  message: string;
  secret: string;
  otpauth_url: string;
  issuer: string;
  account: string;
  dev_code?: string;
}

export interface TokenResponse {
  access_token?: string;
  refresh_token?: string | null;
  refresh_token_expires_at?: string | null;
  token_type?: string;
  expires_in?: number;
  temp_token?: string;

  user?: User & {
    user_id?: string;
    tenant_id?: string;
    role?: string | null;
    status?: string;
    must_change_password?: boolean;
    profile_completed?: boolean;
  };

  tenant?: {
    id: string;
    name: string;
    industry?: string | null;
    is_platform?: boolean;
    business_type?: string | null;
    dashboard_type?: string | null;
    agency_id?: string | null;
    agency_code?: string | null;
  };

  account_type?: "platform" | "tenant" | string;
  role?: string | null;
  permissions?: string[];

  requires_mfa?: boolean;
  mfa_required?: boolean;
  mfa_setup_required?: boolean;
  mfa_token?: string;

  next_step?: "mfa_enrollment" | "mfa_verification";

  onboarding_required?: boolean;
  message: string;
}

export interface ChangeTemporaryPasswordResponse {
  message: string;
  profile_completed?: boolean;
  status?: string;
}

/** Response of POST /api/v1/auth/accept-invitation: always an MFA challenge. */
export interface AcceptInvitationResponse {
  message: string;
  mfa_required: boolean;
  mfa_setup_required: boolean;
  mfa_token: string;
  next_step: "mfa_enrollment" | "mfa_verification";
  email: string;
}

export interface MFAEnrollmentVerifyResponse extends TokenResponse {
  recovery_codes: string[];
  recovery_codes_message: string;
}

export interface MessageResponse {
  success?: boolean;
  message: string;
  data?: unknown;
}
