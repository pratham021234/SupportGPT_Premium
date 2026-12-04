export type DeliveryStatus =
  "sent" | "smtp_unconfigured" | "provider_unconfigured" | "delivery_failed" | "dev_outbox";

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  roles?: string[];
  role_names?: string[];
  effective_permissions?: string[];
  status: string;
  is_default: boolean;
}

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  is_email_verified: boolean;
  status: string;
  memberships: OrganizationSummary[];
  current_organization: OrganizationSummary | null;
  is_platform_admin?: boolean;
  platform_roles?: string[];
  platform_permissions?: string[];
}

export interface AuthSessionResponse {
  user: UserProfile;
  session_id: string;
  csrf_token: string;
  expires_at: string;
}

export interface RegisterPayload {
  full_name: string;
  work_email: string;
  organization_name: string;
  password: string;
  confirm_password: string;
  accept_terms: boolean;
}

export interface RegisterResponse {
  user_id: string;
  email: string;
  organization_id: string;
  organization_name: string;
  verification_email_sent: boolean;
  delivery_status: DeliveryStatus;
  expires_in_hours: number;
  message: string;
}

export interface VerifyEmailResponse {
  verified: boolean;
  email: string | null;
  message: string;
}

export interface LoginPayload {
  email: string;
  password: string;
  remember_me: boolean;
}

export interface ResetPasswordPayload {
  token: string;
  new_password: string;
  confirm_password: string;
}

export interface GenericActionResponse {
  message: string;
  email_delivery_configured?: boolean | null;
  delivery_status?: string | null;
}

export interface SessionInfo {
  id: string;
  is_current: boolean;
  device_label: string | null;
  user_agent: string | null;
  ip_address_masked: string | null;
  remember_me: boolean;
  created_at: string;
  last_active_at: string;
  expires_at: string;
}

export interface SessionsListResponse {
  sessions: SessionInfo[];
}
