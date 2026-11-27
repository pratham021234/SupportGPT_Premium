import { env } from "@/lib/env";
import type {
  AnalyticsAgentsResponse,
  AnalyticsAiResponse,
  AnalyticsConversationsResponse,
  AnalyticsFiltersMetadataResponse,
  AnalyticsKnowledgeResponse,
  AnalyticsOverviewResponse,
  AnalyticsPerformanceResponse,
  AnalyticsQueryParams,
  AnalyticsReportKey,
  AnalyticsSlaResponse,
  AnalyticsTicketsResponse,
} from "@/types/analytics";
import type {
  ApiErrorEnvelope,
  ContactSubmissionPayload,
  ContactSubmissionResponse,
  LivenessResponse,
} from "@/types/api";
import type {
  DashboardActivityResponse,
  DashboardAiHealthResponse,
  DashboardKnowledgeHealthResponse,
  DashboardMetricsResponse,
  DashboardOverviewResponse,
  DashboardTeamWorkloadResponse,
  DashboardTrendsResponse,
  ReportingPreset,
} from "@/types/dashboard";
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
  AiAgentConfigData,
  AiAgentConfigResponse,
  HumanSupportConfigData,
  HumanSupportConfigResponse,
  InstallPreparationResponse,
  InvitationInspectResponse,
  KnowledgeSource,
  KnowledgeSourcesListResponse,
  OnboardingStateResponse,
  OnboardingStepKey,
  OrganizationProfileResponse,
  ReadinessEvaluationResponse,
  TeamInvitation,
  TeamInvitationBatchResponse,
  TeamInvitationsListResponse,
  TeamStructureOverviewResponse,
  TestAgentResponse,
  UpdateOrganizationProfilePayload,
  UpdateWidgetConfigPayload,
  UpdateWorkspaceSetupPayload,
  WidgetConfigResponse,
  WorkspaceSetupResponse,
} from "@/types/onboarding";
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
import type {
  ConversationAIDraftItem,
  ConversationAIDraftsListResponse,
  ConversationAIFeedbackValue,
  ConversationAIStyle,
  ConversationCreatePayload,
  ConversationDetailResponse,
  ConversationFiltersMetadataResponse,
  ConversationListResponse,
  ConversationMessageItem,
  ConversationMessagesListResponse,
  ConversationPriority,
  ConversationQueuesResponse,
  ConversationSummary,
  ConversationTagItem,
  ConversationTagsListResponse,
  CustomerActivityListResponse,
  CustomerCreatePayload,
  CustomerListResponse,
  CustomerSummary,
  CustomerUpdatePayload,
  InboxQueueKey,
  RealtimeStatusResponse,
  ResolutionType,
} from "@/types/inbox";
import type {
  BusinessCalendarResponse,
  BusinessCalendarsListResponse,
  CalendarHolidayItem,
  EscalationActionType,
  EscalationClockFilter,
  EscalationExecutionsListResponse,
  EscalationRuleResponse,
  EscalationRulesListResponse,
  EscalationRunEvaluationResponse,
  EscalationTriggerType,
  LinkedConversationBrief,
  LinkedTicketBrief,
  SlaDeadlinePreviewRequest,
  SlaDeadlinePreviewResponse,
  SlaExecutionsListResponse,
  SlaPoliciesListResponse,
  SlaPolicyResponse,
  SlaReopenMode,
  SlaRuntimeStatusResponse,
  SlaTimingMode,
  TicketCommentItem,
  TicketCommentsListResponse,
  TicketCreatePayload,
  TicketDetailResponse,
  TicketFiltersMetadataResponse,
  TicketFromConversationPayload,
  TicketPriority,
  TicketQueueKey,
  TicketQueuesResponse,
  TicketsListResponse,
  TicketSummary,
  WorkingInterval,
} from "@/types/tickets";
import type {
  CitationVerifyResponse,
  KnowledgeActionResponse,
  KnowledgeChunkItem,
  KnowledgeChunkListResponse,
  KnowledgeCollection,
  KnowledgeCollectionListResponse,
  KnowledgeDeleteResponse,
  KnowledgeDocumentDetailResponse,
  KnowledgeDocumentListResponse,
  KnowledgeGapsResponse,
  KnowledgeIngestionJobListResponse,
  KnowledgeOverviewResponse,
  KnowledgeReadinessResponse,
  KnowledgeSearchResponse,
  KnowledgeSourceItem,
  KnowledgeSourceListResponse,
} from "@/types/knowledge";
import type {
  UpdateWidgetAdminConfigPayload,
  WidgetAdminConfigResponse,
  WidgetConversationItem,
  WidgetConversationListResponse,
  WidgetCreateTicketPayload,
  WidgetHandoffPayload,
  WidgetPublicBootstrap,
  WidgetSendMessagePayload,
  WidgetSendMessageResponse,
  WidgetSessionInitPayload,
  WidgetSessionResponse,
  WidgetStartConversationPayload,
  WidgetTicketResponse,
} from "@/types/widget";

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

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiClientError || error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred.";
}

let inMemoryCsrfToken: string | null = null;
let inMemoryActiveOrganizationId: string | null = null;
const ACTIVE_ORG_SESSION_KEY = "supportgpt:active-org-id";

export function setInMemoryCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function getActiveOrganizationId(): string | null {
  if (inMemoryActiveOrganizationId) {
    return inMemoryActiveOrganizationId;
  }
  if (typeof window !== "undefined") {
    try {
      const stored = window.sessionStorage.getItem(ACTIVE_ORG_SESSION_KEY);
      if (stored) {
        inMemoryActiveOrganizationId = stored;
        return stored;
      }
    } catch {
      // Ignore storage access errors in restricted contexts.
    }
  }
  return null;
}

export function setActiveOrganizationId(orgId: string | null): void {
  inMemoryActiveOrganizationId = orgId;
  if (typeof window !== "undefined") {
    try {
      if (orgId) {
        window.sessionStorage.setItem(ACTIVE_ORG_SESSION_KEY, orgId);
      } else {
        window.sessionStorage.removeItem(ACTIVE_ORG_SESSION_KEY);
      }
    } catch {
      // Ignore storage access errors in restricted contexts.
    }
  }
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
  const selectedOrgId = getActiveOrganizationId();
  if (selectedOrgId && !mergedHeaders.has("X-Organization-Id")) {
    mergedHeaders.set("X-Organization-Id", selectedOrgId);
  }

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

export function fetchOnboardingState(): Promise<OnboardingStateResponse> {
  return apiFetch<OnboardingStateResponse>("/api/v1/onboarding", { method: "GET" });
}

export async function startOnboardingWorkflow(
  expectedVersion?: number,
): Promise<OnboardingStateResponse> {
  await ensureCsrfToken();
  return apiFetch<OnboardingStateResponse>("/api/v1/onboarding/start", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(expectedVersion ? { expected_version: expectedVersion } : {}),
  });
}

export async function updateOnboardingProgress(payload: {
  current_step: OnboardingStepKey;
  mark_reviewed?: boolean;
  expected_version?: number;
}): Promise<OnboardingStateResponse> {
  await ensureCsrfToken();
  return apiFetch<OnboardingStateResponse>("/api/v1/onboarding/progress", {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchOrganizationProfile(): Promise<OrganizationProfileResponse> {
  return apiFetch<OrganizationProfileResponse>("/api/v1/onboarding/organization-profile", {
    method: "GET",
  });
}

export async function updateOrganizationProfile(
  payload: UpdateOrganizationProfilePayload,
): Promise<OrganizationProfileResponse> {
  await ensureCsrfToken();
  return apiFetch<OrganizationProfileResponse>("/api/v1/onboarding/organization-profile", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchWorkspaceSetup(): Promise<WorkspaceSetupResponse> {
  return apiFetch<WorkspaceSetupResponse>("/api/v1/onboarding/workspace", { method: "GET" });
}

export async function updateWorkspaceSetup(
  payload: UpdateWorkspaceSetupPayload,
): Promise<WorkspaceSetupResponse> {
  await ensureCsrfToken();
  return apiFetch<WorkspaceSetupResponse>("/api/v1/onboarding/workspace", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchTeamInvitations(): Promise<TeamInvitationsListResponse> {
  return apiFetch<TeamInvitationsListResponse>("/api/v1/onboarding/invitations", {
    method: "GET",
  });
}

export async function createTeamInvitations(payload: {
  emails: string[];
  role_ids: string[];
}): Promise<TeamInvitationBatchResponse> {
  await ensureCsrfToken();
  return apiFetch<TeamInvitationBatchResponse>("/api/v1/onboarding/invitations", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function resendTeamInvitation(invitationId: string): Promise<TeamInvitation> {
  await ensureCsrfToken();
  return apiFetch<TeamInvitation>(
    `/api/v1/onboarding/invitations/${encodeURIComponent(invitationId)}/resend`,
    {
      method: "POST",
      includeCsrf: true,
    },
  );
}

export async function revokeTeamInvitation(invitationId: string): Promise<TeamInvitation> {
  await ensureCsrfToken();
  return apiFetch<TeamInvitation>(
    `/api/v1/onboarding/invitations/${encodeURIComponent(invitationId)}/revoke`,
    {
      method: "POST",
      includeCsrf: true,
    },
  );
}

export function inspectTeamInvitation(token: string): Promise<InvitationInspectResponse> {
  return apiFetch<InvitationInspectResponse>(
    `/api/v1/invitations/inspect?token=${encodeURIComponent(token)}`,
    { method: "GET" },
  );
}

export async function acceptInvitationAuthenticated(
  token: string,
): Promise<{ organization_id: string; organization_name: string; message: string }> {
  await ensureCsrfToken();
  return apiFetch<{ organization_id: string; organization_name: string; message: string }>(
    "/api/v1/invitations/accept",
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    },
  );
}

export async function acceptInvitationNewUser(payload: {
  token: string;
  full_name: string;
  password: string;
  confirm_password: string;
  accept_terms: boolean;
}): Promise<AuthSessionResponse> {
  const resp = await apiFetch<AuthSessionResponse>("/api/v1/invitations/accept-new-user", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  setInMemoryCsrfToken(resp.csrf_token);
  return resp;
}

export function fetchTeamOverview(): Promise<TeamStructureOverviewResponse> {
  return apiFetch<TeamStructureOverviewResponse>("/api/v1/onboarding/team-overview", {
    method: "GET",
  });
}

export function fetchKnowledgeSources(): Promise<KnowledgeSourcesListResponse> {
  return apiFetch<KnowledgeSourcesListResponse>("/api/v1/onboarding/knowledge-sources", {
    method: "GET",
  });
}

export async function uploadKnowledgeFile(file: File, name?: string): Promise<KnowledgeSource> {
  await ensureCsrfToken();
  const formData = new FormData();
  formData.append("file", file);
  if (name?.trim()) {
    formData.append("name", name.trim());
  }
  return apiFetch<KnowledgeSource>("/api/v1/onboarding/knowledge-sources/upload", {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 25000,
    body: formData,
  });
}

export async function createKnowledgeWebsite(payload: {
  name: string;
  source_url: string;
}): Promise<KnowledgeSource> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeSource>("/api/v1/onboarding/knowledge-sources/website", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function createKnowledgeFaq(payload: {
  name: string;
  question: string;
  answer: string;
}): Promise<KnowledgeSource> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeSource>("/api/v1/onboarding/knowledge-sources/faq", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateKnowledgeSourceStatus(
  sourceId: string,
  action: "retry" | "disable" | "enable",
): Promise<KnowledgeSource> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeSource>(
    `/api/v1/onboarding/knowledge-sources/${encodeURIComponent(sourceId)}`,
    {
      method: "PATCH",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    },
  );
}

export async function deleteKnowledgeSource(sourceId: string): Promise<GenericActionResponse> {
  await ensureCsrfToken();
  return apiFetch<GenericActionResponse>(
    `/api/v1/onboarding/knowledge-sources/${encodeURIComponent(sourceId)}`,
    {
      method: "DELETE",
      includeCsrf: true,
    },
  );
}

export function fetchAiAgentConfig(): Promise<AiAgentConfigResponse> {
  return apiFetch<AiAgentConfigResponse>("/api/v1/onboarding/ai-config", { method: "GET" });
}

export async function updateAiAgentConfig(
  payload: AiAgentConfigData & { expected_version?: number },
): Promise<AiAgentConfigResponse> {
  await ensureCsrfToken();
  return apiFetch<AiAgentConfigResponse>("/api/v1/onboarding/ai-config", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchHumanSupportConfig(): Promise<HumanSupportConfigResponse> {
  return apiFetch<HumanSupportConfigResponse>("/api/v1/onboarding/human-support", {
    method: "GET",
  });
}

export async function updateHumanSupportConfig(
  payload: HumanSupportConfigData & { expected_version?: number },
): Promise<HumanSupportConfigResponse> {
  await ensureCsrfToken();
  return apiFetch<HumanSupportConfigResponse>("/api/v1/onboarding/human-support", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchWidgetConfig(): Promise<WidgetConfigResponse> {
  return apiFetch<WidgetConfigResponse>("/api/v1/onboarding/widget", { method: "GET" });
}

export async function updateWidgetConfig(
  payload: UpdateWidgetConfigPayload,
): Promise<WidgetConfigResponse> {
  await ensureCsrfToken();
  return apiFetch<WidgetConfigResponse>("/api/v1/onboarding/widget", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function executeOnboardingTestAgent(question: string): Promise<TestAgentResponse> {
  await ensureCsrfToken();
  return apiFetch<TestAgentResponse>("/api/v1/onboarding/test-agent", {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 30000,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export function fetchInstallPreparation(): Promise<InstallPreparationResponse> {
  return apiFetch<InstallPreparationResponse>("/api/v1/onboarding/install", { method: "GET" });
}

export function fetchOnboardingReadiness(): Promise<ReadinessEvaluationResponse> {
  return apiFetch<ReadinessEvaluationResponse>("/api/v1/onboarding/readiness", { method: "GET" });
}

export async function completeOnboardingWorkflow(payload?: {
  expected_version?: number;
  require_production_ready?: boolean;
}): Promise<ReadinessEvaluationResponse> {
  await ensureCsrfToken();
  return apiFetch<ReadinessEvaluationResponse>("/api/v1/onboarding/complete", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload ?? {}),
  });
}

function buildPeriodQuery(params: {
  period?: ReportingPreset;
  start_date?: string;
  end_date?: string;
  refresh?: boolean;
}): string {
  const qs = new URLSearchParams();
  if (params.period) qs.set("period", params.period);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  if (params.refresh) qs.set("refresh", "true");
  const str = qs.toString();
  return str ? `?${str}` : "";
}

export function fetchDashboardOverview(
  params: {
    period?: ReportingPreset;
    start_date?: string;
    end_date?: string;
    refresh?: boolean;
  } = {},
  signal?: AbortSignal,
): Promise<DashboardOverviewResponse> {
  return apiFetch<DashboardOverviewResponse>(
    `/api/v1/dashboard/overview${buildPeriodQuery(params)}`,
    { method: "GET", signal },
  );
}

export function fetchDashboardMetrics(
  params: {
    period?: ReportingPreset;
    start_date?: string;
    end_date?: string;
    refresh?: boolean;
  } = {},
  signal?: AbortSignal,
): Promise<DashboardMetricsResponse> {
  return apiFetch<DashboardMetricsResponse>(
    `/api/v1/dashboard/metrics${buildPeriodQuery(params)}`,
    { method: "GET", signal },
  );
}

export function fetchDashboardTrends(
  params: {
    period?: ReportingPreset;
    start_date?: string;
    end_date?: string;
  } = {},
  signal?: AbortSignal,
): Promise<DashboardTrendsResponse> {
  return apiFetch<DashboardTrendsResponse>(
    `/api/v1/dashboard/trends${buildPeriodQuery(params)}`,
    { method: "GET", signal },
  );
}

export function fetchDashboardActivity(
  params: { limit?: number; offset?: number; category?: string } = {},
  signal?: AbortSignal,
): Promise<DashboardActivityResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  if (params.category) qs.set("category", params.category);
  const str = qs.toString();
  return apiFetch<DashboardActivityResponse>(
    `/api/v1/dashboard/activity${str ? `?${str}` : ""}`,
    { method: "GET", signal },
  );
}

export function fetchDashboardKnowledgeHealth(
  signal?: AbortSignal,
): Promise<DashboardKnowledgeHealthResponse> {
  return apiFetch<DashboardKnowledgeHealthResponse>("/api/v1/dashboard/knowledge-health", {
    method: "GET",
    signal,
  });
}

export function fetchDashboardAiHealth(
  params: { period?: ReportingPreset; start_date?: string; end_date?: string } = {},
  signal?: AbortSignal,
): Promise<DashboardAiHealthResponse> {
  return apiFetch<DashboardAiHealthResponse>(
    `/api/v1/dashboard/ai-health${buildPeriodQuery(params)}`,
    { method: "GET", signal },
  );
}

export function fetchDashboardTeamWorkload(
  signal?: AbortSignal,
): Promise<DashboardTeamWorkloadResponse> {
  return apiFetch<DashboardTeamWorkloadResponse>("/api/v1/dashboard/team-workload", {
    method: "GET",
    signal,
  });
}

// ---------------------------------------------------------------------------
// Enterprise Support Inbox & Conversations (Prompt 6)
// ---------------------------------------------------------------------------

export function fetchConversations(
  params: {
    queue?: InboxQueueKey;
    status?: string;
    priority?: string;
    channel?: string;
    assigned_to?: string;
    tag_id?: string;
    customer_id?: string;
    date_from?: string;
    date_to?: string;
    search?: string;
    sort?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<ConversationListResponse> {
  const qs = new URLSearchParams();
  if (params.queue) qs.set("queue", params.queue);
  if (params.status) qs.set("status", params.status);
  if (params.priority) qs.set("priority", params.priority);
  if (params.channel) qs.set("channel", params.channel);
  if (params.assigned_to) qs.set("assigned_to", params.assigned_to);
  if (params.tag_id) qs.set("tag_id", params.tag_id);
  if (params.customer_id) qs.set("customer_id", params.customer_id);
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (params.search) qs.set("search", params.search);
  if (params.sort) qs.set("sort", params.sort);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiFetch<ConversationListResponse>(`/api/v1/conversations${query ? `?${query}` : ""}`, {
    method: "GET",
    signal,
  });
}

export function fetchConversationQueues(
  signal?: AbortSignal,
): Promise<ConversationQueuesResponse> {
  return apiFetch<ConversationQueuesResponse>("/api/v1/conversations/queues", {
    method: "GET",
    signal,
  });
}

export function fetchConversationFilters(
  signal?: AbortSignal,
): Promise<ConversationFiltersMetadataResponse> {
  return apiFetch<ConversationFiltersMetadataResponse>("/api/v1/conversations/filters", {
    method: "GET",
    signal,
  });
}

export function fetchConversationDetail(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationDetailResponse> {
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}`, {
    method: "GET",
    signal,
  });
}

export function fetchConversationMessages(
  conversationId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ConversationMessagesListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<ConversationMessagesListResponse>(
    `/api/v1/conversations/${conversationId}/messages${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export async function createConversation(
  payload: ConversationCreatePayload,
  idempotencyKey?: string,
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  return apiFetch<ConversationDetailResponse>("/api/v1/conversations", {
    method: "POST",
    includeCsrf: true,
    headers,
    body: JSON.stringify(payload),
  });
}

export async function sendConversationReply(
  conversationId: string,
  payload: {
    body: string;
    content_format?: "plain_text" | "markdown";
    idempotency_key?: string;
    source_ai_draft_id?: string | null;
  },
): Promise<ConversationMessageItem> {
  await ensureCsrfToken();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (payload.idempotency_key) headers["Idempotency-Key"] = payload.idempotency_key;
  return apiFetch<ConversationMessageItem>(`/api/v1/conversations/${conversationId}/messages`, {
    method: "POST",
    includeCsrf: true,
    headers,
    body: JSON.stringify(payload),
  });
}

export async function addConversationInternalNote(
  conversationId: string,
  payload: { body: string; content_format?: "plain_text" | "markdown"; idempotency_key?: string },
): Promise<ConversationMessageItem> {
  await ensureCsrfToken();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (payload.idempotency_key) headers["Idempotency-Key"] = payload.idempotency_key;
  return apiFetch<ConversationMessageItem>(`/api/v1/conversations/${conversationId}/notes`, {
    method: "POST",
    includeCsrf: true,
    headers,
    body: JSON.stringify(payload),
  });
}

export async function assignConversation(
  conversationId: string,
  payload: {
    assigned_user_id?: string | null;
    assigned_role_id?: string | null;
    reason?: string | null;
    expected_version?: number;
  },
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/assign`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function unassignConversation(
  conversationId: string,
  payload: {
    unassign_user?: boolean;
    unassign_team?: boolean;
    reason?: string | null;
    expected_version?: number;
  } = { unassign_user: true, unassign_team: false },
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/unassign`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateConversation(
  conversationId: string,
  payload: {
    subject?: string | null;
    status?: "open" | "pending";
    priority?: ConversationPriority;
    expected_version?: number;
  },
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function resolveConversation(
  conversationId: string,
  payload: {
    resolution_type?: ResolutionType;
    resolution_note?: string | null;
    expected_version?: number;
  } = {},
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/resolve`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function closeConversation(
  conversationId: string,
  payload: { reason?: string | null; expected_version?: number } = {},
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/close`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function markConversationRead(
  conversationId: string,
  lastReadSequence?: number,
): Promise<ConversationSummary> {
  await ensureCsrfToken();
  return apiFetch<ConversationSummary>(`/api/v1/conversations/${conversationId}/read`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(
      lastReadSequence !== undefined ? { last_read_sequence: lastReadSequence } : {},
    ),
  });
}

export function fetchConversationAiSuggestions(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationAIDraftsListResponse> {
  return apiFetch<ConversationAIDraftsListResponse>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/ai-suggestions`,
    { method: "GET", signal },
  );
}

export async function generateConversationAiSuggestion(
  conversationId: string,
  payload: {
    style?: ConversationAIStyle;
    guidance?: string | null;
    regenerate_from_draft_id?: string | null;
    include_citations?: boolean;
  } = {},
): Promise<ConversationAIDraftItem> {
  await ensureCsrfToken();
  return apiFetch<ConversationAIDraftItem>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/ai-suggestions`,
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function updateConversationAiDraft(
  conversationId: string,
  draftId: string,
  payload: { edited_reply?: string | null; mark_inserted?: boolean },
): Promise<ConversationAIDraftItem> {
  await ensureCsrfToken();
  return apiFetch<ConversationAIDraftItem>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/ai-suggestions/${encodeURIComponent(draftId)}`,
    {
      method: "PATCH",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function submitConversationAiFeedback(
  conversationId: string,
  draftId: string,
  payload: { feedback: ConversationAIFeedbackValue; note?: string | null },
): Promise<ConversationAIDraftItem> {
  await ensureCsrfToken();
  return apiFetch<ConversationAIDraftItem>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/ai-suggestions/${encodeURIComponent(draftId)}/feedback`,
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function reopenConversation(
  conversationId: string,
  payload: { reason?: string | null; expected_version?: number } = {},
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/reopen`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function escalateConversation(
  conversationId: string,
  payload: {
    reason: string;
    assigned_user_id?: string | null;
    assigned_role_id?: string | null;
    priority?: ConversationPriority | null;
    expected_version?: number;
  },
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/escalate`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchConversationTags(signal?: AbortSignal): Promise<ConversationTagsListResponse> {
  return apiFetch<ConversationTagsListResponse>("/api/v1/conversation-tags", {
    method: "GET",
    signal,
  });
}

export async function createConversationTag(payload: {
  name: string;
  color?: string;
  description?: string;
}): Promise<ConversationTagItem> {
  await ensureCsrfToken();
  return apiFetch<ConversationTagItem>("/api/v1/conversation-tags", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function applyConversationTags(
  conversationId: string,
  tagIds: string[],
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}/tags`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tag_ids: tagIds }),
  });
}

export async function removeConversationTag(
  conversationId: string,
  tagId: string,
): Promise<ConversationDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<ConversationDetailResponse>(
    `/api/v1/conversations/${conversationId}/tags/${tagId}`,
    {
      method: "DELETE",
      includeCsrf: true,
    },
  );
}

// ---------------------------------------------------------------------------
// Customer CRM & Realtime (Prompt 6)
// ---------------------------------------------------------------------------

export function fetchCustomers(
  params: {
    search?: string;
    status?: string;
    sort?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<CustomerListResponse> {
  const qs = new URLSearchParams();
  if (params.search) qs.set("search", params.search);
  if (params.status) qs.set("status", params.status);
  if (params.sort) qs.set("sort", params.sort);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiFetch<CustomerListResponse>(`/api/v1/customers${query ? `?${query}` : ""}`, {
    method: "GET",
    signal,
  });
}

export async function createCustomer(payload: CustomerCreatePayload): Promise<CustomerSummary> {
  await ensureCsrfToken();
  return apiFetch<CustomerSummary>("/api/v1/customers", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchCustomerDetail(
  customerId: string,
  signal?: AbortSignal,
): Promise<CustomerSummary> {
  return apiFetch<CustomerSummary>(`/api/v1/customers/${customerId}`, {
    method: "GET",
    signal,
  });
}

export async function updateCustomer(
  customerId: string,
  payload: CustomerUpdatePayload,
): Promise<CustomerSummary> {
  await ensureCsrfToken();
  return apiFetch<CustomerSummary>(`/api/v1/customers/${customerId}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchCustomerConversations(
  customerId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ConversationListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<ConversationListResponse>(
    `/api/v1/customers/${customerId}/conversations${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export function fetchCustomerActivity(
  customerId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<CustomerActivityListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<CustomerActivityListResponse>(
    `/api/v1/customers/${customerId}/activity${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export function getCustomersExportUrl(): string {
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  return `${baseUrl}/api/v1/customers/export`;
}

export function fetchRealtimeStatus(
  organizationId?: string | null,
  signal?: AbortSignal,
): Promise<RealtimeStatusResponse> {
  const qs = new URLSearchParams();
  if (organizationId) qs.set("organization_id", organizationId);
  const q = qs.toString();
  return apiFetch<RealtimeStatusResponse>(`/api/v1/realtime/status${q ? `?${q}` : ""}`, {
    method: "GET",
    signal,
  });
}

// ---------------------------------------------------------------------------
// Enterprise Tickets, Lifecycle, SLA Policies & Escalations (Prompt 7)
// ---------------------------------------------------------------------------

export function fetchTickets(
  params: {
    queue?: TicketQueueKey;
    status?: string;
    priority?: string;
    category?: string;
    assigned_to?: string;
    customer_id?: string;
    source?: string;
    sla_state?: string;
    search?: string;
    sort?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<TicketsListResponse> {
  const qs = new URLSearchParams();
  if (params.queue) qs.set("queue", params.queue);
  if (params.status) qs.set("status", params.status);
  if (params.priority) qs.set("priority", params.priority);
  if (params.category) qs.set("category", params.category);
  if (params.assigned_to) qs.set("assigned_to", params.assigned_to);
  if (params.customer_id) qs.set("customer_id", params.customer_id);
  if (params.source) qs.set("source", params.source);
  if (params.sla_state) qs.set("sla_state", params.sla_state);
  if (params.search) qs.set("search", params.search);
  if (params.sort) qs.set("sort", params.sort);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<TicketsListResponse>(`/api/v1/tickets${q ? `?${q}` : ""}`, {
    method: "GET",
    signal,
  });
}

export function fetchTicketQueues(signal?: AbortSignal): Promise<TicketQueuesResponse> {
  return apiFetch<TicketQueuesResponse>("/api/v1/tickets/queues", { method: "GET", signal });
}

export function fetchTicketFilters(signal?: AbortSignal): Promise<TicketFiltersMetadataResponse> {
  return apiFetch<TicketFiltersMetadataResponse>("/api/v1/tickets/filters", {
    method: "GET",
    signal,
  });
}

export function getTicketsExportUrl(
  params: { queue?: string; status?: string; priority?: string; sla_state?: string } = {},
): string {
  const qs = new URLSearchParams();
  if (params.queue) qs.set("queue", params.queue);
  if (params.status) qs.set("status", params.status);
  if (params.priority) qs.set("priority", params.priority);
  if (params.sla_state) qs.set("sla_state", params.sla_state);
  const q = qs.toString();
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  return `${baseUrl}/api/v1/tickets/export${q ? `?${q}` : ""}`;
}

export async function createTicket(payload: TicketCreatePayload): Promise<TicketDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<TicketDetailResponse>("/api/v1/tickets", {
    method: "POST",
    includeCsrf: true,
    headers: {
      "Content-Type": "application/json",
      ...(payload.idempotency_key ? { "Idempotency-Key": payload.idempotency_key } : {}),
    },
    body: JSON.stringify(payload),
  });
}

export function fetchTicketDetail(
  ticketId: string,
  signal?: AbortSignal,
): Promise<TicketDetailResponse> {
  return apiFetch<TicketDetailResponse>(`/api/v1/tickets/${encodeURIComponent(ticketId)}`, {
    method: "GET",
    signal,
  });
}

export async function updateTicket(
  ticketId: string,
  payload: {
    subject?: string;
    description?: string;
    priority?: TicketPriority;
    category?: string | null;
    subcategory?: string | null;
    expected_version?: number;
  },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function assignTicket(
  ticketId: string,
  payload: {
    assigned_user_id?: string | null;
    assigned_role_id?: string | null;
    reason?: string;
    expected_version?: number;
  },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/assign`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function transitionTicketStatus(
  ticketId: string,
  payload: {
    target_status: "new" | "open" | "pending" | "on_hold";
    reason?: string;
    expected_version?: number;
  },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/transition`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function resolveTicket(
  ticketId: string,
  payload: {
    resolution_summary: string;
    resolution_code?: string;
    expected_version?: number;
  },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/resolve`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function closeTicket(
  ticketId: string,
  payload: { close_note?: string; expected_version?: number },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/close`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function reopenTicket(
  ticketId: string,
  payload: { reason: string; expected_version?: number },
): Promise<TicketSummary> {
  await ensureCsrfToken();
  return apiFetch<TicketSummary>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/reopen`, {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchTicketComments(
  ticketId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<TicketCommentsListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<TicketCommentsListResponse>(
    `/api/v1/tickets/${encodeURIComponent(ticketId)}/comments${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export async function postTicketReply(
  ticketId: string,
  payload: { body: string; idempotency_key?: string; deliver_via_conversation_id?: string | null },
): Promise<TicketCommentItem> {
  await ensureCsrfToken();
  return apiFetch<TicketCommentItem>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/comments`, {
    method: "POST",
    includeCsrf: true,
    headers: {
      "Content-Type": "application/json",
      ...(payload.idempotency_key ? { "Idempotency-Key": payload.idempotency_key } : {}),
    },
    body: JSON.stringify(payload),
  });
}

export async function postTicketInternalNote(
  ticketId: string,
  payload: { body: string; idempotency_key?: string },
): Promise<TicketCommentItem> {
  await ensureCsrfToken();
  return apiFetch<TicketCommentItem>(`/api/v1/tickets/${encodeURIComponent(ticketId)}/notes`, {
    method: "POST",
    includeCsrf: true,
    headers: {
      "Content-Type": "application/json",
      ...(payload.idempotency_key ? { "Idempotency-Key": payload.idempotency_key } : {}),
    },
    body: JSON.stringify(payload),
  });
}

export async function linkConversationToTicket(
  ticketId: string,
  payload: { conversation_id: string; link_type?: "primary" | "related"; expected_version?: number },
): Promise<LinkedConversationBrief[]> {
  await ensureCsrfToken();
  return apiFetch<LinkedConversationBrief[]>(
    `/api/v1/tickets/${encodeURIComponent(ticketId)}/links/conversations`,
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function unlinkConversationFromTicket(
  ticketId: string,
  conversationId: string,
): Promise<void> {
  await ensureCsrfToken();
  await apiFetch<void>(
    `/api/v1/tickets/${encodeURIComponent(ticketId)}/links/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "DELETE",
      includeCsrf: true,
    },
  );
}

export function fetchConversationLinkedTickets(
  conversationId: string,
  signal?: AbortSignal,
): Promise<LinkedTicketBrief[]> {
  return apiFetch<LinkedTicketBrief[]>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/tickets`,
    { method: "GET", signal },
  );
}

export async function createTicketFromConversation(
  conversationId: string,
  payload: TicketFromConversationPayload,
): Promise<TicketDetailResponse> {
  await ensureCsrfToken();
  return apiFetch<TicketDetailResponse>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/tickets`,
    {
      method: "POST",
      includeCsrf: true,
      headers: {
        "Content-Type": "application/json",
        ...(payload.idempotency_key ? { "Idempotency-Key": payload.idempotency_key } : {}),
      },
      body: JSON.stringify(payload),
    },
  );
}

export async function linkExistingTicketToConversation(
  conversationId: string,
  payload: { ticket_id: string; link_type?: "primary" | "related"; expected_version?: number },
): Promise<LinkedTicketBrief[]> {
  await ensureCsrfToken();
  return apiFetch<LinkedTicketBrief[]>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/tickets/link`,
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export function fetchSlaCalendars(signal?: AbortSignal): Promise<BusinessCalendarsListResponse> {
  return apiFetch<BusinessCalendarsListResponse>("/api/v1/sla/calendars", {
    method: "GET",
    signal,
  });
}

export async function createSlaCalendar(payload: {
  name: string;
  description?: string;
  timezone: string;
  is_active?: boolean;
  is_default?: boolean;
  weekly_schedule: Record<string, WorkingInterval[]>;
}): Promise<BusinessCalendarResponse> {
  await ensureCsrfToken();
  return apiFetch<BusinessCalendarResponse>("/api/v1/sla/calendars", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateSlaCalendar(
  calendarId: string,
  payload: {
    name?: string;
    description?: string;
    timezone?: string;
    is_active?: boolean;
    is_default?: boolean;
    weekly_schedule?: Record<string, WorkingInterval[]>;
    expected_version?: number;
  },
): Promise<BusinessCalendarResponse> {
  await ensureCsrfToken();
  return apiFetch<BusinessCalendarResponse>(
    `/api/v1/sla/calendars/${encodeURIComponent(calendarId)}`,
    {
      method: "PATCH",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function addCalendarHoliday(
  calendarId: string,
  payload: {
    holiday_date: string;
    name: string;
    is_closed: boolean;
    override_intervals?: WorkingInterval[];
  },
): Promise<CalendarHolidayItem> {
  await ensureCsrfToken();
  return apiFetch<CalendarHolidayItem>(
    `/api/v1/sla/calendars/${encodeURIComponent(calendarId)}/holidays`,
    {
      method: "POST",
      includeCsrf: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function deleteCalendarHoliday(
  calendarId: string,
  holidayId: string,
): Promise<void> {
  await ensureCsrfToken();
  await apiFetch<void>(
    `/api/v1/sla/calendars/${encodeURIComponent(calendarId)}/holidays/${encodeURIComponent(holidayId)}`,
    { method: "DELETE", includeCsrf: true },
  );
}

export function fetchSlaPolicies(signal?: AbortSignal): Promise<SlaPoliciesListResponse> {
  return apiFetch<SlaPoliciesListResponse>("/api/v1/sla/policies", { method: "GET", signal });
}

export async function createSlaPolicy(payload: {
  name: string;
  description?: string;
  is_active?: boolean;
  priority?: TicketPriority | null;
  category?: string | null;
  first_response_minutes?: number | null;
  resolution_minutes: number;
  warning_threshold_percent?: number;
  timing_mode?: SlaTimingMode;
  pause_on_pending?: boolean;
  pause_on_on_hold?: boolean;
  reopen_sla_mode?: SlaReopenMode;
  calendar_id?: string | null;
}): Promise<SlaPolicyResponse> {
  await ensureCsrfToken();
  return apiFetch<SlaPolicyResponse>("/api/v1/sla/policies", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateSlaPolicy(
  policyId: string,
  payload: {
    name?: string;
    description?: string;
    is_active?: boolean;
    priority?: TicketPriority | null;
    category?: string | null;
    first_response_minutes?: number | null;
    resolution_minutes?: number;
    warning_threshold_percent?: number;
    timing_mode?: SlaTimingMode;
    pause_on_pending?: boolean;
    pause_on_on_hold?: boolean;
    reopen_sla_mode?: SlaReopenMode;
    calendar_id?: string | null;
  },
): Promise<SlaPolicyResponse> {
  await ensureCsrfToken();
  return apiFetch<SlaPolicyResponse>(`/api/v1/sla/policies/${encodeURIComponent(policyId)}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function previewSlaDeadlines(
  payload: SlaDeadlinePreviewRequest,
): Promise<SlaDeadlinePreviewResponse> {
  await ensureCsrfToken();
  return apiFetch<SlaDeadlinePreviewResponse>("/api/v1/sla/preview", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchSlaExecutions(
  params: { ticket_id?: string; state?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<SlaExecutionsListResponse> {
  const qs = new URLSearchParams();
  if (params.ticket_id) qs.set("ticket_id", params.ticket_id);
  if (params.state) qs.set("state", params.state);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<SlaExecutionsListResponse>(`/api/v1/sla/executions${q ? `?${q}` : ""}`, {
    method: "GET",
    signal,
  });
}

export function fetchSlaRuntimeStatus(signal?: AbortSignal): Promise<SlaRuntimeStatusResponse> {
  return apiFetch<SlaRuntimeStatusResponse>("/api/v1/sla/runtime-status", {
    method: "GET",
    signal,
  });
}

export function fetchEscalationRules(signal?: AbortSignal): Promise<EscalationRulesListResponse> {
  return apiFetch<EscalationRulesListResponse>("/api/v1/escalations/rules", {
    method: "GET",
    signal,
  });
}

export async function createEscalationRule(payload: {
  name: string;
  description?: string;
  is_active?: boolean;
  trigger_type: EscalationTriggerType;
  clock_type: EscalationClockFilter;
  delay_minutes?: number;
  priority_filter?: TicketPriority[];
  category_filter?: string[];
  action_type: EscalationActionType;
  target_user_id?: string | null;
  target_role_id?: string | null;
  target_priority?: TicketPriority | null;
}): Promise<EscalationRuleResponse> {
  await ensureCsrfToken();
  return apiFetch<EscalationRuleResponse>("/api/v1/escalations/rules", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateEscalationRule(
  ruleId: string,
  payload: {
    name?: string;
    description?: string;
    is_active?: boolean;
    trigger_type?: EscalationTriggerType;
    clock_type?: EscalationClockFilter;
    delay_minutes?: number;
    priority_filter?: TicketPriority[];
    category_filter?: string[];
    action_type?: EscalationActionType;
    target_user_id?: string | null;
    target_role_id?: string | null;
    target_priority?: TicketPriority | null;
  },
): Promise<EscalationRuleResponse> {
  await ensureCsrfToken();
  return apiFetch<EscalationRuleResponse>(`/api/v1/escalations/rules/${encodeURIComponent(ruleId)}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchEscalationExecutions(
  params: { ticket_id?: string; status?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<EscalationExecutionsListResponse> {
  const qs = new URLSearchParams();
  if (params.ticket_id) qs.set("ticket_id", params.ticket_id);
  if (params.status) qs.set("status", params.status);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<EscalationExecutionsListResponse>(
    `/api/v1/escalations/executions${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export async function evaluateEscalations(): Promise<EscalationRunEvaluationResponse> {
  await ensureCsrfToken();
  return apiFetch<EscalationRunEvaluationResponse>("/api/v1/escalations/evaluate", {
    method: "POST",
    includeCsrf: true,
  });
}

// ------------------------------------------------------------------
// Knowledge & RAG API
// ------------------------------------------------------------------

export function fetchKnowledgeOverview(
  signal?: AbortSignal,
): Promise<KnowledgeOverviewResponse> {
  return apiFetch<KnowledgeOverviewResponse>("/api/v1/knowledge/overview", {
    method: "GET",
    signal,
  });
}

export function fetchKnowledgeReadiness(
  signal?: AbortSignal,
): Promise<KnowledgeReadinessResponse> {
  return apiFetch<KnowledgeReadinessResponse>("/api/v1/knowledge/readiness", {
    method: "GET",
    signal,
  });
}

export function fetchKnowledgeCollections(
  includeArchived = false,
  signal?: AbortSignal,
): Promise<KnowledgeCollectionListResponse> {
  const qs = includeArchived ? "?include_archived=true" : "";
  return apiFetch<KnowledgeCollectionListResponse>(`/api/v1/knowledge/collections${qs}`, {
    method: "GET",
    signal,
  });
}

export async function createKnowledgeCollection(payload: {
  name: string;
  slug?: string;
  description?: string;
  color?: string;
  visibility?: "workspace" | "restricted";
  allowed_role_ids?: string[];
}): Promise<KnowledgeCollection> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeCollection>("/api/v1/knowledge/collections", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateKnowledgeCollection(
  collectionId: string,
  payload: {
    name?: string;
    description?: string;
    color?: string;
    visibility?: "workspace" | "restricted";
    allowed_role_ids?: string[];
    is_archived?: boolean;
  },
): Promise<KnowledgeCollection> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeCollection>(`/api/v1/knowledge/collections/${collectionId}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteKnowledgeCollection(
  collectionId: string,
): Promise<KnowledgeDeleteResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeDeleteResponse>(`/api/v1/knowledge/collections/${collectionId}`, {
    method: "DELETE",
    includeCsrf: true,
  });
}

export function fetchKnowledgeSourcesList(
  params: {
    collection_id?: string;
    source_type?: string;
    status?: string;
    search?: string;
    include_archived?: boolean;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<KnowledgeSourceListResponse> {
  const qs = new URLSearchParams();
  if (params.collection_id) qs.set("collection_id", params.collection_id);
  if (params.source_type) qs.set("source_type", params.source_type);
  if (params.status) qs.set("status", params.status);
  if (params.search) qs.set("search", params.search);
  if (params.include_archived) qs.set("include_archived", "true");
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<KnowledgeSourceListResponse>(`/api/v1/knowledge/sources${q ? `?${q}` : ""}`, {
    method: "GET",
    signal,
  });
}

export async function uploadKnowledgeFileSource(payload: {
  file: File;
  name?: string;
  description?: string;
  collection_id?: string;
  process_now?: boolean;
}): Promise<KnowledgeActionResponse> {
  await ensureCsrfToken();
  const form = new FormData();
  form.append("file", payload.file);
  if (payload.name) form.append("name", payload.name);
  if (payload.description) form.append("description", payload.description);
  if (payload.collection_id) form.append("collection_id", payload.collection_id);
  form.append("process_now", String(payload.process_now ?? true));
  return apiFetch<KnowledgeActionResponse>("/api/v1/knowledge/sources/upload", {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 30000,
    body: form,
  });
}

export async function createKnowledgeUrlSource(payload: {
  name: string;
  url: string;
  description?: string;
  collection_id?: string;
  process_now?: boolean;
}): Promise<KnowledgeActionResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeActionResponse>("/api/v1/knowledge/sources/url", {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 25000,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function createKnowledgeManualSource(payload: {
  name: string;
  content: string;
  source_type?: "manual" | "faq";
  description?: string;
  collection_id?: string;
  process_now?: boolean;
}): Promise<KnowledgeActionResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeActionResponse>("/api/v1/knowledge/sources/manual", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateKnowledgeSource(
  sourceId: string,
  payload: {
    name?: string;
    description?: string;
    collection_id?: string | null;
    clear_collection?: boolean;
    status?: "disabled" | "pending";
  },
): Promise<KnowledgeSourceItem> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeSourceItem>(`/api/v1/knowledge/sources/${sourceId}`, {
    method: "PATCH",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function reprocessKnowledgeSource(
  sourceId: string,
): Promise<KnowledgeActionResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeActionResponse>(`/api/v1/knowledge/sources/${sourceId}/reprocess`, {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 25000,
  });
}

export async function deleteKnowledgeSourceRecord(
  sourceId: string,
): Promise<KnowledgeDeleteResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeDeleteResponse>(`/api/v1/knowledge/sources/${sourceId}`, {
    method: "DELETE",
    includeCsrf: true,
  });
}

export function fetchKnowledgeDocuments(
  params: {
    source_id?: string;
    collection_id?: string;
    processing_state?: string;
    indexing_state?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<KnowledgeDocumentListResponse> {
  const qs = new URLSearchParams();
  if (params.source_id) qs.set("source_id", params.source_id);
  if (params.collection_id) qs.set("collection_id", params.collection_id);
  if (params.processing_state) qs.set("processing_state", params.processing_state);
  if (params.indexing_state) qs.set("indexing_state", params.indexing_state);
  if (params.search) qs.set("search", params.search);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<KnowledgeDocumentListResponse>(
    `/api/v1/knowledge/documents${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export function fetchKnowledgeDocumentDetail(
  documentId: string,
  signal?: AbortSignal,
): Promise<KnowledgeDocumentDetailResponse> {
  return apiFetch<KnowledgeDocumentDetailResponse>(`/api/v1/knowledge/documents/${documentId}`, {
    method: "GET",
    signal,
  });
}

export async function reprocessKnowledgeDocument(
  documentId: string,
): Promise<KnowledgeActionResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeActionResponse>(`/api/v1/knowledge/documents/${documentId}/reprocess`, {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 25000,
  });
}

export async function deleteKnowledgeDocumentRecord(
  documentId: string,
): Promise<KnowledgeDeleteResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeDeleteResponse>(`/api/v1/knowledge/documents/${documentId}`, {
    method: "DELETE",
    includeCsrf: true,
  });
}

export function fetchKnowledgeChunks(
  params: {
    document_id?: string;
    source_id?: string;
    collection_id?: string;
    indexing_state?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<KnowledgeChunkListResponse> {
  const qs = new URLSearchParams();
  if (params.document_id) qs.set("document_id", params.document_id);
  if (params.source_id) qs.set("source_id", params.source_id);
  if (params.collection_id) qs.set("collection_id", params.collection_id);
  if (params.indexing_state) qs.set("indexing_state", params.indexing_state);
  if (params.search) qs.set("search", params.search);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<KnowledgeChunkListResponse>(`/api/v1/knowledge/chunks${q ? `?${q}` : ""}`, {
    method: "GET",
    signal,
  });
}

export function fetchKnowledgeChunkDetail(
  chunkId: string,
  signal?: AbortSignal,
): Promise<KnowledgeChunkItem> {
  return apiFetch<KnowledgeChunkItem>(`/api/v1/knowledge/chunks/${chunkId}`, {
    method: "GET",
    signal,
  });
}

export async function searchKnowledgePlayground(payload: {
  query: string;
  top_k?: number;
  similarity_threshold?: number;
  collection_id?: string;
  source_id?: string;
  document_id?: string;
}): Promise<KnowledgeSearchResponse> {
  await ensureCsrfToken();
  return apiFetch<KnowledgeSearchResponse>("/api/v1/knowledge/search", {
    method: "POST",
    includeCsrf: true,
    timeoutMs: 20000,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function verifyKnowledgeCitations(
  citations: Array<{ chunk_id?: string; stable_chunk_id?: string; score?: number }>,
): Promise<CitationVerifyResponse> {
  await ensureCsrfToken();
  return apiFetch<CitationVerifyResponse>("/api/v1/knowledge/citations/verify", {
    method: "POST",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ citations }),
  });
}

export function fetchKnowledgeJobs(
  params: { source_id?: string; status?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<KnowledgeIngestionJobListResponse> {
  const qs = new URLSearchParams();
  if (params.source_id) qs.set("source_id", params.source_id);
  if (params.status) qs.set("status", params.status);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return apiFetch<KnowledgeIngestionJobListResponse>(
    `/api/v1/knowledge/jobs${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export function fetchKnowledgeGaps(signal?: AbortSignal): Promise<KnowledgeGapsResponse> {
  return apiFetch<KnowledgeGapsResponse>("/api/v1/knowledge/gaps", {
    method: "GET",
    signal,
  });
}

// ---------------------------------------------------------------------------
// Customer Support Widget (Workspace Admin & Public Visitor Runtime)
// ---------------------------------------------------------------------------

export function fetchAdminWidgetSettings(signal?: AbortSignal): Promise<WidgetAdminConfigResponse> {
  return apiFetch<WidgetAdminConfigResponse>("/api/v1/settings/widget", {
    method: "GET",
    signal,
  });
}

export async function updateAdminWidgetSettings(
  payload: UpdateWidgetAdminConfigPayload,
): Promise<WidgetAdminConfigResponse> {
  await ensureCsrfToken();
  return apiFetch<WidgetAdminConfigResponse>("/api/v1/settings/widget", {
    method: "PUT",
    includeCsrf: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

async function widgetPublicFetch<T>(
  path: string,
  options: {
    method?: string;
    sessionToken?: string | null;
    body?: unknown;
    timeoutMs?: number;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const { method = "GET", sessionToken, body, timeoutMs = 20000, signal } = options;
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const headers = new Headers({ Accept: "application/json" });
  if (sessionToken) {
    headers.set("X-Widget-Session", sessionToken);
  }
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${baseUrl}${normalizedPath}`, {
    method,
    credentials: "omit",
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal: signal ?? AbortSignal.timeout(timeoutMs),
  });
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (payload.error) {
        message = payload.error.message || message;
        code = payload.error.code || code;
      }
    } catch {
      // Non-JSON error body
    }
    throw new ApiClientError(message, response.status, code);
  }
  return (await response.json()) as T;
}

export function bootstrapPublicWidget(
  widgetId: string,
  hostOrigin?: string | null,
  signal?: AbortSignal,
): Promise<WidgetPublicBootstrap> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<WidgetPublicBootstrap>(
    `/api/v1/widget/bootstrap/${encodeURIComponent(widgetId)}${q ? `?${q}` : ""}`,
    { method: "GET", signal },
  );
}

export function initWidgetSession(
  payload: WidgetSessionInitPayload,
): Promise<WidgetSessionResponse> {
  return widgetPublicFetch<WidgetSessionResponse>("/api/v1/widget/sessions", {
    method: "POST",
    body: payload,
  });
}

export function rotateWidgetSession(
  sessionToken: string,
  hostOrigin?: string | null,
): Promise<WidgetSessionResponse> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<WidgetSessionResponse>(
    `/api/v1/widget/sessions/rotate${q ? `?${q}` : ""}`,
    { method: "POST", sessionToken },
  );
}

export function revokeWidgetSession(
  sessionToken: string,
  hostOrigin?: string | null,
): Promise<{ session_id: string; visitor_id: string; status: string; revoked_at: string }> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<{
    session_id: string;
    visitor_id: string;
    status: string;
    revoked_at: string;
  }>(`/api/v1/widget/sessions/revoke${q ? `?${q}` : ""}`, { method: "POST", sessionToken });
}

export function fetchWidgetConversations(
  sessionToken: string,
  hostOrigin?: string | null,
  signal?: AbortSignal,
): Promise<WidgetConversationListResponse> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<WidgetConversationListResponse>(
    `/api/v1/widget/conversations${q ? `?${q}` : ""}`,
    { method: "GET", sessionToken, signal },
  );
}

export function startWidgetConversation(
  sessionToken: string,
  payload: WidgetStartConversationPayload,
): Promise<WidgetSendMessageResponse> {
  return widgetPublicFetch<WidgetSendMessageResponse>("/api/v1/widget/conversations", {
    method: "POST",
    sessionToken,
    body: payload,
    timeoutMs: 30000,
  });
}

export function fetchWidgetConversation(
  sessionToken: string,
  conversationId: string,
  hostOrigin?: string | null,
  signal?: AbortSignal,
): Promise<WidgetConversationItem> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<WidgetConversationItem>(
    `/api/v1/widget/conversations/${encodeURIComponent(conversationId)}${q ? `?${q}` : ""}`,
    { method: "GET", sessionToken, signal },
  );
}

export function sendWidgetMessage(
  sessionToken: string,
  conversationId: string,
  payload: WidgetSendMessagePayload,
): Promise<WidgetSendMessageResponse> {
  return widgetPublicFetch<WidgetSendMessageResponse>(
    `/api/v1/widget/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      sessionToken,
      body: payload,
      timeoutMs: 30000,
    },
  );
}

export function requestWidgetHandoff(
  sessionToken: string,
  conversationId: string,
  payload: WidgetHandoffPayload,
): Promise<WidgetConversationItem> {
  return widgetPublicFetch<WidgetConversationItem>(
    `/api/v1/widget/conversations/${encodeURIComponent(conversationId)}/handoff`,
    { method: "POST", sessionToken, body: payload },
  );
}

export function createWidgetTicket(
  sessionToken: string,
  conversationId: string,
  payload: WidgetCreateTicketPayload,
): Promise<WidgetTicketResponse> {
  return widgetPublicFetch<WidgetTicketResponse>(
    `/api/v1/widget/conversations/${encodeURIComponent(conversationId)}/ticket`,
    { method: "POST", sessionToken, body: payload },
  );
}

export function closeWidgetConversation(
  sessionToken: string,
  conversationId: string,
  hostOrigin?: string | null,
): Promise<WidgetConversationItem> {
  const qs = new URLSearchParams();
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  const q = qs.toString();
  return widgetPublicFetch<WidgetConversationItem>(
    `/api/v1/widget/conversations/${encodeURIComponent(conversationId)}/close${q ? `?${q}` : ""}`,
    { method: "POST", sessionToken },
  );
}

export function buildWidgetEventsUrl(
  conversationId: string,
  sessionToken: string,
  hostOrigin?: string | null,
): string {
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  const qs = new URLSearchParams({ session_token: sessionToken });
  if (hostOrigin) {
    qs.set("host_origin", hostOrigin);
  }
  return `${baseUrl}/api/v1/widget/conversations/${encodeURIComponent(conversationId)}/events?${qs.toString()}`;
}

function buildAnalyticsSearchParams(params: AnalyticsQueryParams): string {
  const qs = new URLSearchParams({ preset: params.preset });
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  if (params.channel) qs.set("channel", params.channel);
  if (params.priority) qs.set("priority", params.priority);
  if (params.status) qs.set("status", params.status);
  if (params.agent_user_id) qs.set("agent_user_id", params.agent_user_id);
  if (params.tag_id) qs.set("tag_id", params.tag_id);
  if (params.category) qs.set("category", params.category);
  if (params.sla_policy_id) qs.set("sla_policy_id", params.sla_policy_id);
  if (params.ai_context) qs.set("ai_context", params.ai_context);
  if (params.collection_id) qs.set("collection_id", params.collection_id);
  if (params.refresh) qs.set("refresh", "true");
  return qs.toString();
}

export function fetchAnalyticsFilters(): Promise<AnalyticsFiltersMetadataResponse> {
  return apiFetch<AnalyticsFiltersMetadataResponse>("/api/v1/analytics/filters");
}

export function fetchAnalyticsOverview(
  params: AnalyticsQueryParams,
): Promise<AnalyticsOverviewResponse> {
  return apiFetch<AnalyticsOverviewResponse>(
    `/api/v1/analytics/overview?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsConversations(
  params: AnalyticsQueryParams,
): Promise<AnalyticsConversationsResponse> {
  return apiFetch<AnalyticsConversationsResponse>(
    `/api/v1/analytics/conversations?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsPerformance(
  params: AnalyticsQueryParams,
): Promise<AnalyticsPerformanceResponse> {
  return apiFetch<AnalyticsPerformanceResponse>(
    `/api/v1/analytics/performance?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsSla(
  params: AnalyticsQueryParams,
): Promise<AnalyticsSlaResponse> {
  return apiFetch<AnalyticsSlaResponse>(
    `/api/v1/analytics/sla?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsAgents(
  params: AnalyticsQueryParams,
): Promise<AnalyticsAgentsResponse> {
  return apiFetch<AnalyticsAgentsResponse>(
    `/api/v1/analytics/agents?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsTickets(
  params: AnalyticsQueryParams,
): Promise<AnalyticsTicketsResponse> {
  return apiFetch<AnalyticsTicketsResponse>(
    `/api/v1/analytics/tickets?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsAi(
  params: AnalyticsQueryParams,
): Promise<AnalyticsAiResponse> {
  return apiFetch<AnalyticsAiResponse>(
    `/api/v1/analytics/ai?${buildAnalyticsSearchParams(params)}`,
  );
}

export function fetchAnalyticsKnowledge(
  params: AnalyticsQueryParams,
): Promise<AnalyticsKnowledgeResponse> {
  return apiFetch<AnalyticsKnowledgeResponse>(
    `/api/v1/analytics/knowledge?${buildAnalyticsSearchParams(params)}`,
  );
}

export function getAnalyticsExportUrl(
  report: AnalyticsReportKey,
  params: AnalyticsQueryParams,
): string {
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  return `${baseUrl}/api/v1/analytics/export/${encodeURIComponent(report)}?${buildAnalyticsSearchParams(params)}`;
}

export const apiClient = {
  fetchDashboardOverview,
  fetchDashboardMetrics,
  fetchDashboardTrends,
  fetchDashboardActivity,
  fetchDashboardKnowledgeHealth,
  fetchDashboardAiHealth,
  fetchDashboardTeamWorkload,
  fetchConversations,
  fetchConversationQueues,
  fetchConversationFilters,
  fetchConversationDetail,
  fetchConversationMessages,
  createConversation,
  sendConversationReply,
  addConversationInternalNote,
  assignConversation,
  unassignConversation,
  updateConversation,
  resolveConversation,
  closeConversation,
  markConversationRead,
  fetchConversationAiSuggestions,
  generateConversationAiSuggestion,
  updateConversationAiDraft,
  submitConversationAiFeedback,
  reopenConversation,
  escalateConversation,
  fetchConversationTags,
  createConversationTag,
  applyConversationTags,
  removeConversationTag,
  fetchCustomers,
  createCustomer,
  fetchCustomerDetail,
  updateCustomer,
  fetchCustomerConversations,
  fetchCustomerActivity,
  getCustomersExportUrl,
  fetchRealtimeStatus,
  fetchTickets,
  fetchTicketQueues,
  fetchTicketFilters,
  getTicketsExportUrl,
  createTicket,
  fetchTicketDetail,
  updateTicket,
  assignTicket,
  transitionTicketStatus,
  resolveTicket,
  closeTicket,
  reopenTicket,
  fetchTicketComments,
  postTicketReply,
  postTicketInternalNote,
  linkConversationToTicket,
  unlinkConversationFromTicket,
  fetchConversationLinkedTickets,
  createTicketFromConversation,
  linkExistingTicketToConversation,
  fetchSlaCalendars,
  createSlaCalendar,
  updateSlaCalendar,
  addCalendarHoliday,
  deleteCalendarHoliday,
  fetchSlaPolicies,
  createSlaPolicy,
  updateSlaPolicy,
  previewSlaDeadlines,
  fetchSlaExecutions,
  fetchSlaRuntimeStatus,
  fetchEscalationRules,
  createEscalationRule,
  updateEscalationRule,
  fetchEscalationExecutions,
  evaluateEscalations,
  fetchRbacRoles,
  fetchKnowledgeOverview,
  fetchKnowledgeReadiness,
  fetchKnowledgeCollections,
  createKnowledgeCollection,
  updateKnowledgeCollection,
  deleteKnowledgeCollection,
  fetchKnowledgeSourcesList,
  uploadKnowledgeFileSource,
  createKnowledgeUrlSource,
  createKnowledgeManualSource,
  updateKnowledgeSource,
  reprocessKnowledgeSource,
  deleteKnowledgeSourceRecord,
  fetchKnowledgeDocuments,
  fetchKnowledgeDocumentDetail,
  reprocessKnowledgeDocument,
  deleteKnowledgeDocumentRecord,
  fetchKnowledgeChunks,
  fetchKnowledgeChunkDetail,
  searchKnowledgePlayground,
  verifyKnowledgeCitations,
  fetchKnowledgeJobs,
  fetchKnowledgeGaps,
  fetchAdminWidgetSettings,
  updateAdminWidgetSettings,
  bootstrapPublicWidget,
  initWidgetSession,
  rotateWidgetSession,
  revokeWidgetSession,
  fetchWidgetConversations,
  startWidgetConversation,
  fetchWidgetConversation,
  sendWidgetMessage,
  requestWidgetHandoff,
  createWidgetTicket,
  closeWidgetConversation,
  buildWidgetEventsUrl,
  fetchAnalyticsFilters,
  fetchAnalyticsOverview,
  fetchAnalyticsConversations,
  fetchAnalyticsPerformance,
  fetchAnalyticsSla,
  fetchAnalyticsAgents,
  fetchAnalyticsTickets,
  fetchAnalyticsAi,
  fetchAnalyticsKnowledge,
  getAnalyticsExportUrl,
};

