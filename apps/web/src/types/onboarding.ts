export type OnboardingStatus = "not_started" | "in_progress" | "ready_for_review" | "completed";

export type OnboardingStepKey =
  | "welcome"
  | "organization_profile"
  | "workspace_setup"
  | "team_invitations"
  | "team_structure"
  | "knowledge_sources"
  | "ai_setup"
  | "human_support"
  | "widget_customization"
  | "test_agent"
  | "install_prep"
  | "go_live_review";

export interface OnboardingStepMeta {
  key: OnboardingStepKey;
  title: string;
  route: string;
  optional: boolean;
  completed: boolean;
}

export interface OnboardingStateResponse {
  id: string;
  organization_id: string;
  organization_name: string;
  status: OnboardingStatus;
  current_step: OnboardingStepKey;
  completed_steps: OnboardingStepKey[];
  steps: OnboardingStepMeta[];
  version: number;
  started_at: string | null;
  last_activity_at: string | null;
  completed_at: string | null;
  can_complete_setup: boolean;
  production_ready: boolean;
  last_test_agent_outcome: Record<string, unknown> | null;
}

export interface OrganizationProfileResponse {
  organization_id: string;
  name: string;
  slug: string;
  website_url: string | null;
  industry: string | null;
  company_size: string | null;
  country: string | null;
  timezone: string | null;
  default_language: string | null;
  support_email: string | null;
  description: string | null;
  onboarding_version: number;
}

export interface UpdateOrganizationProfilePayload {
  name: string;
  website_url?: string | null;
  industry?: string | null;
  company_size?: string | null;
  country: string;
  timezone: string;
  default_language: string;
  support_email: string;
  description?: string | null;
  expected_version?: number;
}

export interface WorkspaceSetupResponse {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  default_language: string;
  timezone: string;
  is_default: boolean;
  default_support_settings: Record<string, unknown>;
  branding_config: Record<string, unknown>;
  onboarding_version: number;
}

export interface UpdateWorkspaceSetupPayload {
  name: string;
  description: string;
  default_language: string;
  timezone: string;
  default_support_settings: Record<string, unknown>;
  branding_config: Record<string, unknown>;
  expected_version?: number;
}

export type InvitationStatus = "pending" | "accepted" | "revoked" | "expired";

export interface TeamInvitation {
  id: string;
  organization_id: string;
  email: string;
  role_ids: string[];
  role_names: string[];
  status: InvitationStatus;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  last_sent_at: string | null;
  delivery_status: string | null;
  created_at: string;
}

export interface TeamInvitationsListResponse {
  invitations: TeamInvitation[];
  delegatable_roles: Array<{
    id: string;
    organization_id: string | null;
    slug: string;
    name: string;
    description: string;
    is_system: boolean;
    permission_count: number;
    member_count: number;
    delegatable: boolean;
    can_edit: boolean;
    can_delete: boolean;
    permissions: string[];
  }>;
  total: number;
}

export interface TeamInvitationBatchResponse {
  invitations: TeamInvitation[];
  message: string;
}

export interface InvitationInspectResponse {
  organization_name: string;
  role_names: string[];
  email_masked: string;
  status: InvitationStatus;
  valid: boolean;
  expires_at: string;
  email_matches_current_user: boolean | null;
}

export interface RoleDistributionItem {
  role_id: string;
  slug: string;
  name: string;
  member_count: number;
}

export interface TeamStructureOverviewResponse {
  organization_id: string;
  organization_name: string;
  team_size: number;
  pending_invitations_count: number;
  members: Array<{
    membership_id: string;
    user_id: string;
    full_name: string;
    email: string;
    user_status: string;
    membership_status: string;
    is_email_verified: boolean;
    is_default: boolean;
    roles: Array<{
      id: string;
      slug: string;
      name: string;
      is_system: boolean;
      assigned_at?: string | null;
    }>;
    effective_permissions: string[];
    created_at: string;
    updated_at: string;
  }>;
  invitations: TeamInvitation[];
  role_distribution: RoleDistributionItem[];
}

export type KnowledgeSourceStatus = "pending" | "processing" | "indexed" | "failed" | "disabled";

export interface KnowledgeSource {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  source_type: string;
  name: string;
  status: KnowledgeSourceStatus;
  source_url: string | null;
  original_filename: string | null;
  mime_type: string | null;
  file_size_bytes: number | null;
  chunk_count: number;
  error_message: string | null;
  source_metadata: Record<string, unknown>;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface IngestionDependencyReport {
  redis_status: string;
  qdrant_status: string;
  async_worker_available: boolean;
  vector_index_available: boolean;
  message: string;
}

export interface KnowledgeSourcesListResponse {
  sources: KnowledgeSource[];
  dependencies: IngestionDependencyReport;
  total: number;
}

export interface ProviderCapability {
  name: string;
  configured: boolean;
  adapter_available: boolean;
  supported_models: string[];
  detail: string;
}

export interface AiAgentConfigData {
  agent_name: string;
  agent_description: string;
  welcome_message: string;
  tone: "professional" | "concise" | "empathetic" | "technical";
  supported_language: string;
  provider: "gemini" | "openai" | "anthropic";
  model_name: string;
  selected_source_ids: string[];
  response_behavior: "strict_grounded" | "balanced_conservative";
  insufficient_evidence_behavior: "refuse_and_clarify" | "escalate_to_human";
  fallback_message: string;
  human_escalation_enabled: boolean;
  escalation_trigger_mode: "low_confidence" | "explicit_request" | "both";
}

export interface AiAgentConfigResponse {
  configured: boolean;
  config: AiAgentConfigData | null;
  provider_capabilities: ProviderCapability[];
  onboarding_version: number;
}

export interface HumanSupportConfigData {
  support_mode: "ai_only" | "ai_with_human_handoff" | "human_only";
  human_support_enabled: boolean;
  availability_status: "unconfigured" | "configured_business_hours" | "offline";
  support_email: string | null;
  contact_instructions: string;
  default_escalation_message: string;
  escalation_triggers: string[];
  timezone: string;
  business_hours: Record<string, unknown>;
  assignment_mode: "unassigned_queue" | "round_robin_future";
}

export interface HumanSupportConfigResponse {
  configured: boolean;
  config: HumanSupportConfigData | null;
  active_support_agents_count: number;
  onboarding_version: number;
}

export interface WidgetConfigData {
  public_widget_key: string;
  display_name: string;
  primary_color: string;
  launcher_position: "bottom-right" | "bottom-left";
  greeting_message: string;
  assistant_avatar_initial: string;
  appearance: "light" | "dark" | "system";
  welcome_suggestions: string[];
  language: string;
  enabled: boolean;
  allowed_domains: string[];
}

export interface WidgetConfigResponse {
  configured: boolean;
  config: WidgetConfigData | null;
  onboarding_version: number;
}

export interface UpdateWidgetConfigPayload {
  display_name: string;
  primary_color: string;
  launcher_position: "bottom-right" | "bottom-left";
  greeting_message: string;
  assistant_avatar_initial: string;
  appearance: "light" | "dark" | "system";
  welcome_suggestions: string[];
  language: string;
  enabled: boolean;
  allowed_domains: string[];
  expected_version?: number;
}

export interface TestAgentEvidence {
  source_id: string;
  source_name: string;
  source_type: string;
  excerpt: string;
  chunk_index: number;
}

export interface TestAgentResponse {
  executed: boolean;
  provider: string;
  model_name: string;
  provider_ready: boolean;
  retrieval_status: string;
  answer: string | null;
  retrieved_evidence: TestAgentEvidence[];
  escalated: boolean;
  refused_due_to_insufficient_evidence: boolean;
  error: string | null;
}

export interface InstallPreparationResponse {
  organization_id: string;
  workspace_id: string | null;
  public_widget_key: string | null;
  widget_enabled: boolean;
  allowed_domains: string[];
  snippet: string | null;
  widget_runtime_status: "pending_implementation";
  widget_runtime_detail: string;
  instructions: string[];
}

export interface ReadinessCheckItem {
  key: string;
  label: string;
  category: "setup" | "dependency";
  mandatory_for_setup: boolean;
  mandatory_for_go_live: boolean;
  passed: boolean;
  status: string;
  detail: string;
  action_route: string;
}

export interface ReadinessEvaluationResponse {
  can_complete_setup: boolean;
  production_ready: boolean;
  deployment_state: string;
  setup_checks: ReadinessCheckItem[];
  live_dependencies: ReadinessCheckItem[];
  onboarding: OnboardingStateResponse;
}
