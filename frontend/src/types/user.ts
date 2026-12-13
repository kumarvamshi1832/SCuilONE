export type Role =
  | "Tenant Owner"
  | "Tenant Admin"
  | "Manager"
  | "Sales User"
  | "Operations User"
  | "Support User"
  | "Read Only"
  | "Read-only / Auditor"
  | string;

export interface User {
  id: string;
  tenant_id?: string;
  full_name: string;
  email: string;
  phone?: string;
  role: string | null;
  status: string;
  profile_completed?: boolean;
  invitation_status?: string;
  photo_url?: string | null;
  created_at?: string;
}
