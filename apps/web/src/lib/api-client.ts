import { env } from "@/lib/env";
import type {
  ApiErrorEnvelope,
  ContactSubmissionPayload,
  ContactSubmissionResponse,
  LivenessResponse,
} from "@/types/api";
import type {
  AuthSessionResponse,
  GenericActionResponse,
  LoginPayload,
  RegisterPayload,
  RegisterResponse,
  ResetPasswordPayload,
  SessionsListResponse,
  UserProfile,
  VerifyEmailResponse,
} from "@/types/auth";
import type {
  CreateCustomRolePayload,
  OrganizationMember,
  OrganizationMembersListResponse,
  PermissionCatalogResponse,
  RbacAuditLogsListResponse,
  RoleDetail,
  RolesListResponse,
  UpdateCustomRolePayload,
} from "@/types/rbac";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(message: string, status: number, code = "api_error", requestId?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

let inMemoryCsrfToken: string | null = null;

export function setInMemoryCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const match = document.cookie.match(/(?:^|;\s*)supportgpt_csrf=([^;]+)/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export function getActiveCsrfToken(): string | null {
  return readCsrfCookie() ?? inMemoryCsrfToken;
}

interface ApiFetchOptions extends RequestInit {
  timeoutMs?: number;
  includeCsrf?: boolean;
}

export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const { timeoutMs = 10000, headers, includeCsrf = false, ...init } = options;
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;

  const mergedHeaders = new Headers(headers);
  mergedHeaders.set("Accept", "application/json");

  const method = (init.method ?? "GET").toUpperCase();
  if (includeCsrf || ["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getActiveCsrfToken();
    if (csrf && !mergedHeaders.has("X-CSRF-Token")) {
      mergedHeaders.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(`${baseUrl}${normalizedPath}`, {
    ...init,
    credentials: "include",
    headers: mergedHeaders,
    signal: init.signal ?? AbortSignal.timeout(timeoutMs),
  });

  const responseCsrf = response.headers.get("X-CSRF-Token");
  if (responseCsrf) {
    setInMemoryCsrfToken(responseCsrf);
  }

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    let requestId: string | undefined;

    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (payload.error) {
        message = payload.error.message || message;
        code = payload.error.code || code;
        requestId = payload.error.request_id;
      }
    } catch {
      // Non-JSON error body; keep normalized fallback message.
    }

    throw new ApiClientError(message, response.status, code, requestId);
  }

  return (await response.json()) as T;
}

export async function ensureCsrfToken(): Promise<string> {
  const existing = getActiveCsrfToken();
  if (existing) {
    return existing;
  }
  const resp = await apiFetch<{ csrf_token: string }>("/api/v1/auth/csrf", {
    method: "GET",
    timeoutMs: 5000,
  });
  setInMemoryCsrfToken(resp.csrf_token);
  return resp.csrf_token;
}

export function fetchApiLiveness(): Promise<LivenessResponse> {
  return apiFetch<LivenessResponse>("/health", { timeoutMs: 2500 });
}

export function submitContactEnquiry(
  payload: ContactSubmissionPayload,
): Promise<ContactSubmissionResponse> {
  return apiFetch<ContactSubmissionResponse>("/api/v1/contact", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function registerOwner(payload: RegisterPayload): Promise<RegisterResponse> {
  return apiFetch<RegisterResponse>("/api/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function verifyEmailToken(token: string): Promise<VerifyEmailResponse> {
  return apiFetch<VerifyEmailResponse>("/api/v1/auth/verify-email", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
}

export function resendVerificationEmail(email: string): Promise<GenericActionResponse> {
  return apiFetch<GenericActionResponse>("/api/v1/auth/resend-verification", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
}

export async function loginWithPassword(payload: LoginPayload): Promise<AuthSessionResponse> {
  const resp = await apiFetch<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  setInMemoryCsrfToken(resp.csrf_token);
  return resp;
}

export async function refreshAuthSession(): Promise<AuthSessionResponse> {
  await ensureCsrfToken();
  const resp = await apiFetch<AuthSessionResponse>("/api/v1/auth/refresh", {
    method: "POST",
    includeCsrf: true,
  });
  setInMemoryCsrfToken(resp.csrf_token);
  return resp;
}

export function fetchCurrentUser(): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/v1/auth/me", {
    method: "GET",
    timeoutMs: 6000,
  });
}

export async function logoutCurrentSession(): Promise<GenericActionResponse> {
  await ensureCsrfToken();
  const resp = await apiFetch<GenericActionResponse>("/api/v1/auth/logout", {
    method: "POST",
    includeCsrf: true,
  });
  setInMemoryCsrfToken(null);
  return resp;
}

export async function logoutAllSessions(keepCurrent = false): Promise<GenericActionResponse> {
  await ensureCsrfToken();
  const resp = await apiFetch<GenericActionResponse>(
    `/api/v1/auth/logout-all?keep_current=${keepCurrent ? "true" : "false"}`,
    {
      method: "POST",
      includeCsrf: true,
    },
  );
  if (!keepCurrent) {
    setInMemoryCsrfToken(null);
  }
  return resp;
}

export function forgotPasswordRequest(email: string): Promise<GenericActionResponse> {
  return apiFetch<GenericActionResponse>("/api/v1/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
}

export function resetPasswordConfirm(
  payload: ResetPasswordPayload,
): Promise<GenericActionResponse> {
  return apiFetch<GenericActionResponse>("/api/v1/auth/reset-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchUserSessions(): Promise<SessionsListResponse> {
  return apiFetch<SessionsListResponse>("/api/v1/auth/sessions", {
    method: "GET",
  });
}

export async function revokeUserSession(sessionId: string): Promise<GenericActionResponse> {
  await ensureCsrfToken();
  return apiFetch<GenericActionResponse>(`/api/v1/auth/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
    includeCsrf: true,
  });
}

export function fetchRbacPermissions(): Promise<PermissionCatalogResponse> {
  return apiFetch<PermissionCatalogResponse>("/api/v1/rbac/permissions", {
    method: "GET",
  });
}

export function fetchRbacRoles(): Promise<RolesListResponse> {
  return apiFetch<RolesListResponse>("/api/v1/rbac/roles", {
    method: "GET",
  });
}

export function fetchRbacRole(roleId: string): Promise<RoleDetail> {
  return apiFetch<RoleDetail>(`/api/v1/rbac/roles/${encodeURIComponent(roleId)}`, {
    method: "GET",
  });
}

export async function createCustomRole(payload: CreateCustomRolePayload): Promise<RoleDetail> {
  await ensureCsrfToken();
  return apiFetch<RoleDetail>("/api/v1/rbac/roles", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateCustomRole(
  roleId: string,
  payload: UpdateCustomRolePayload,
): Promise<RoleDetail> {
  await ensureCsrfToken();
  return apiFetch<RoleDetail>(`/api/v1/rbac/roles/${encodeURIComponent(roleId)}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteCustomRole(roleId: string): Promise<GenericActionResponse> {
  await ensureCsrfToken();
  return apiFetch<GenericActionResponse>(`/api/v1/rbac/roles/${encodeURIComponent(roleId)}`, {
    method: "DELETE",
    includeCsrf: true,
  });
}

export function fetchOrganizationMembers(params?: {
  search?: string;
  status?: string;
}): Promise<OrganizationMembersListResponse> {
  const qs = new URLSearchParams();
  if (params?.search?.trim()) qs.set("search", params.search.trim());
  if (params?.status?.trim() && params.status !== "all") qs.set("status", params.status.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<OrganizationMembersListResponse>(`/api/v1/rbac/members${suffix}`, {
    method: "GET",
  });
}

export async function setMemberRoles(
  membershipId: string,
  roleIds: string[],
): Promise<OrganizationMember> {
  await ensureCsrfToken();
  return apiFetch<OrganizationMember>(
    `/api/v1/rbac/members/${encodeURIComponent(membershipId)}/roles`,
    {
      method: "PUT",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role_ids: roleIds }),
    },
  );
}

export async function updateMemberStatus(
  membershipId: string,
  status: "active" | "suspended",
): Promise<OrganizationMember> {
  await ensureCsrfToken();
  return apiFetch<OrganizationMember>(
    `/api/v1/rbac/members/${encodeURIComponent(membershipId)}/status`,
    {
      method: "PATCH",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    },
  );
}

export function fetchRbacAuditLogs(limit = 50): Promise<RbacAuditLogsListResponse> {
  return apiFetch<RbacAuditLogsListResponse>(`/api/v1/rbac/audit-logs?limit=${limit}`, {
    method: "GET",
  });
}
