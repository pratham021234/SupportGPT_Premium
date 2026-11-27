export type ReportingPreset = "24h" | "7d" | "30d" | "90d" | "custom";
export type DashboardPeriod = ReportingPreset;
export type MetricDataStatus = "available" | "unavailable" | "restricted";
export type MetricWindowType = "period" | "current_state" | "cumulative";

export interface ReportingWindow {
  preset: ReportingPreset;
  start_at: string;
  end_at: string;
  label: string;
  bucket_granularity: "hour" | "day";
}

export interface DashboardContextInfo {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  workspace_id: string | null;
  workspace_name: string;
  workspace_timezone: string;
  workspace_language: string;
  onboarding_status: string;
  onboarding_completed_steps: number;
  onboarding_total_steps: number;
  onboarding_current_step: string;
  onboarding_redirect_recommended: boolean;
}

export interface DashboardCapabilityFlags {
  can_view_metrics: boolean;
  can_view_trends: boolean;
  can_view_knowledge: boolean;
  can_view_ai_health: boolean;
  can_view_team_workload: boolean;
  can_view_org_members: boolean;
  can_manage_team: boolean;
  can_view_audit_logs: boolean;
  can_configure_onboarding: boolean;
  can_configure_ai: boolean;
  can_create_knowledge: boolean;
}

export interface DashboardKpiMetric {
  key: string;
  label: string;
  category: "support_operations" | "workspace_foundation";
  value: number | null;
  formatted_value: string | null;
  unit: string | null;
  data_status: MetricDataStatus;
  availability_reason: string | null;
  window_type: MetricWindowType;
  formula: string;
  data_source: string;
  empty_behavior: string;
  detail_href: string | null;
}

export interface DashboardMetricsResponse {
  organization_id: string;
  window: ReportingWindow;
  generated_at: string;
  cache_hit: boolean;
  redis_cache_status: string;
  support_kpis: DashboardKpiMetric[];
  foundation_kpis: DashboardKpiMetric[];
}

export interface TrendBucketPoint {
  bucket: string;
  label: string;
  conversations_created?: number;
  conversations_resolved?: number;
  ai_runs: number;
  ai_succeeded: number;
  ai_escalated: number;
  ai_refused: number;
  ai_failed: number;
  knowledge_sources_added: number;
  operational_events: number;
}

export interface DashboardTrendsResponse {
  organization_id: string;
  window: ReportingWindow;
  generated_at: string;
  support_conversations_available: boolean;
  support_conversations_message: string;
  series: TrendBucketPoint[];
  totals_in_window: Record<string, number>;
  channel_distribution?: Record<string, number>;
}

export interface DashboardActivityItem {
  id: string;
  source: "operational" | "audit";
  category: string;
  action: string;
  outcome: string;
  description: string;
  actor_user_id: string | null;
  actor_name: string | null;
  subject_type: string;
  subject_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DashboardActivityResponse {
  organization_id: string;
  generated_at: string;
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  audit_logs_included: boolean;
  items: DashboardActivityItem[];
}

export interface KnowledgeSourceSummaryItem {
  id: string;
  name: string;
  source_type: string;
  status: string;
  chunk_count: number;
  error_message: string | null;
  updated_at: string;
  last_synced_at: string | null;
}

export interface DashboardKnowledgeHealthResponse {
  organization_id: string;
  generated_at: string;
  total_sources: number;
  indexed_sources: number;
  processing_sources: number;
  pending_sources: number;
  failed_sources: number;
  disabled_sources: number;
  total_chunks: number;
  total_documents?: number;
  indexed_documents?: number;
  processing_documents?: number;
  blocked_documents?: number;
  failed_documents?: number;
  indexed_chunks?: number;
  redis_status: string;
  qdrant_status: string;
  async_worker_available: boolean;
  vector_index_available: boolean;
  embedding_configured?: boolean;
  embedding_status?: string;
  embedding_message?: string;
  dependency_message: string;
  recent_sources: KnowledgeSourceSummaryItem[];
}

export interface DashboardProviderCapability {
  name: string;
  configured: boolean;
  adapter_available: boolean;
  detail: string;
}

export interface DashboardAiHealthResponse {
  organization_id: string;
  window: ReportingWindow;
  generated_at: string;
  configured: boolean;
  agent_name: string | null;
  provider: string | null;
  model_name: string | null;
  response_behavior: string | null;
  provider_ready: boolean;
  total_executions_in_window: number;
  succeeded_executions: number;
  refused_insufficient_evidence: number;
  escalated_executions: number;
  failed_or_unavailable_executions: number;
  avg_latency_ms: number | null;
  provider_capabilities: DashboardProviderCapability[];
  conversation_metrics_available: boolean;
  instrumentation_note: string;
}

export interface TeamRoleWorkloadCount {
  role_slug: string;
  role_name: string;
  member_count: number;
}

export interface DashboardTeamWorkloadResponse {
  organization_id: string;
  generated_at: string;
  scope: "organization" | "self" | "restricted";
  active_members_count: number | null;
  disabled_members_count: number | null;
  support_agents_count: number | null;
  support_managers_count: number | null;
  pending_invitations_count: number | null;
  assigned_conversations_count: number | null;
  unassigned_conversations_count: number | null;
  role_distribution: TeamRoleWorkloadCount[];
  inbox_operational: boolean;
  workload_note: string;
}

export interface DashboardOverviewResponse {
  context: DashboardContextInfo;
  capabilities: DashboardCapabilityFlags;
  window: ReportingWindow;
  generated_at: string;
  cache_hit: boolean;
  redis_cache_status: string;
  support_kpis: DashboardKpiMetric[];
  foundation_kpis: DashboardKpiMetric[];
  trends: DashboardTrendsResponse | null;
  ai_health: DashboardAiHealthResponse | null;
  knowledge_health: DashboardKnowledgeHealthResponse | null;
  team_workload: DashboardTeamWorkloadResponse | null;
  recent_activity: DashboardActivityResponse;
}
