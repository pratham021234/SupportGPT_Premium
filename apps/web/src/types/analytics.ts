export type AnalyticsDatePreset =
  | "today"
  | "yesterday"
  | "7d"
  | "30d"
  | "90d"
  | "this_month"
  | "last_month"
  | "custom";

export type AnalyticsBucketGranularity = "hour" | "day";
export type AnalyticsMetricStatus = "available" | "unavailable" | "partial" | "restricted";
export type AnalyticsDeltaDirection = "up" | "down" | "flat" | "unavailable";
export type AnalyticsReportKey =
  | "conversations"
  | "tickets"
  | "agents"
  | "sla"
  | "ai"
  | "knowledge";

export interface AnalyticsCapabilities {
  can_view_overview: boolean;
  can_view_conversations: boolean;
  can_view_performance: boolean;
  can_view_sla: boolean;
  can_view_agents: boolean;
  can_view_tickets: boolean;
  can_view_ai: boolean;
  can_view_knowledge: boolean;
  can_export: boolean;
}

export interface AnalyticsWindowSchema {
  preset: AnalyticsDatePreset;
  timezone: string;
  start_at: string;
  end_at: string;
  previous_start_at: string;
  previous_end_at: string;
  start_date: string;
  end_date: string;
  bucket_granularity: AnalyticsBucketGranularity;
  label: string;
  previous_label: string;
}

export interface AnalyticsMetricComparison {
  key: string;
  label: string;
  value: number | null;
  formatted_value: string | null;
  previous_value: number | null;
  formatted_previous_value: string | null;
  delta: number | null;
  delta_percent: number | null;
  delta_direction: AnalyticsDeltaDirection;
  higher_is_better: boolean;
  unit: string | null;
  data_status: AnalyticsMetricStatus;
  availability_note: string | null;
  definition: string;
  source: string;
}

export interface BreakdownItem {
  key: string;
  label: string;
  count: number;
  share_percent: number | null;
}

export interface TimeSeriesPoint {
  bucket: string;
  label: string;
  values: Record<string, number>;
}

export interface FilterOptionItem {
  id: string;
  label: string;
  secondary?: string | null;
}

export interface AnalyticsFiltersMetadataResponse {
  organization_id: string;
  timezone: string;
  capabilities: AnalyticsCapabilities;
  presets: FilterOptionItem[];
  channels: string[];
  priorities: string[];
  conversation_statuses: string[];
  ticket_statuses: string[];
  ticket_categories: string[];
  tags: FilterOptionItem[];
  agents: FilterOptionItem[];
  sla_policies: FilterOptionItem[];
  ai_contexts: FilterOptionItem[];
  knowledge_collections: FilterOptionItem[];
}

export interface AnalyticsOverviewResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  redis_cache_status: string;
  capabilities: AnalyticsCapabilities;
  permitted_sections: string[];
  kpis: AnalyticsMetricComparison[];
  volume_series: TimeSeriesPoint[];
  data_availability_notes: string[];
}

export interface AnalyticsConversationsResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  volume_series: TimeSeriesPoint[];
  by_channel: BreakdownItem[];
  by_status: BreakdownItem[];
  by_priority: BreakdownItem[];
  by_tag: BreakdownItem[];
  data_notes: string[];
}

export interface AnalyticsPerformanceResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  trend_series: TimeSeriesPoint[];
  backlog_age_buckets: BreakdownItem[];
  data_notes: string[];
}

export interface SlaPolicyComplianceRow {
  policy_id: string | null;
  policy_name: string;
  total_clocks: number;
  met_count: number;
  breached_count: number;
  warning_count: number;
  active_count: number;
  compliance_rate_percent: number | null;
}

export interface SlaAgentBreakdownRow {
  agent_user_id: string | null;
  agent_name: string;
  total_clocks: number;
  met_count: number;
  breached_count: number;
  compliance_rate_percent: number | null;
}

export interface AnalyticsSlaResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  trend_series: TimeSeriesPoint[];
  by_policy: SlaPolicyComplianceRow[];
  by_priority: BreakdownItem[];
  by_agent: SlaAgentBreakdownRow[];
  data_notes: string[];
}

export interface AgentPerformanceRow {
  agent_user_id: string | null;
  agent_name: string;
  agent_email: string | null;
  role_names: string[];
  assigned_conversations_open: number;
  conversations_active_in_period: number;
  conversations_resolved_in_period: number;
  first_human_response_avg_seconds: number | null;
  resolution_time_avg_seconds: number | null;
  open_tickets_assigned: number;
  tickets_resolved_in_period: number;
  sla_met_count: number;
  sla_breached_count: number;
  sla_compliance_percent: number | null;
}

export interface AnalyticsAgentsResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  agents: AgentPerformanceRow[];
  unassigned_summary: AgentPerformanceRow;
  data_notes: string[];
}

export interface TicketAgentBreakdownRow {
  agent_user_id: string | null;
  agent_name: string;
  open_tickets: number;
  resolved_tickets: number;
  breached_tickets: number;
}

export interface AnalyticsTicketsResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  volume_series: TimeSeriesPoint[];
  by_status: BreakdownItem[];
  by_priority: BreakdownItem[];
  by_category: BreakdownItem[];
  by_source: BreakdownItem[];
  by_agent: TicketAgentBreakdownRow[];
  data_notes: string[];
}

export interface AnalyticsAiResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  usage_series: TimeSeriesPoint[];
  by_context: BreakdownItem[];
  draft_lifecycle: BreakdownItem[];
  feedback_breakdown: BreakdownItem[];
  error_breakdown: BreakdownItem[];
  onboarding_test_runs_excluded_count: number;
  data_notes: string[];
}

export interface KnowledgeCollectionCoverageRow {
  collection_id: string | null;
  collection_name: string;
  visibility: string;
  source_count: number;
  document_count: number;
  indexed_document_count: number;
  chunk_count: number;
}

export interface KnowledgeGapItem {
  query_text: string;
  occurrence_count: number;
  last_seen_at: string;
  collection_id: string | null;
  collection_name: string | null;
  latest_status: string;
}

export interface AnalyticsKnowledgeResponse {
  organization_id: string;
  window: AnalyticsWindowSchema;
  generated_at: string;
  cache_hit: boolean;
  metrics: AnalyticsMetricComparison[];
  retrieval_series: TimeSeriesPoint[];
  document_states: BreakdownItem[];
  source_types: BreakdownItem[];
  collections_coverage: KnowledgeCollectionCoverageRow[];
  top_gaps: KnowledgeGapItem[];
  restricted_collections_excluded_count: number;
  data_notes: string[];
}

export interface AnalyticsQueryParams {
  preset: AnalyticsDatePreset;
  start_date?: string;
  end_date?: string;
  channel?: string;
  priority?: string;
  status?: string;
  agent_user_id?: string;
  tag_id?: string;
  category?: string;
  sla_policy_id?: string;
  ai_context?: string;
  collection_id?: string;
  refresh?: boolean;
}
