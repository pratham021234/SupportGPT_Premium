"""Pydantic schemas and filter contracts for Enterprise Analytics & Reporting."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

AnalyticsDatePreset = Literal[
    "today",
    "yesterday",
    "7d",
    "30d",
    "90d",
    "this_month",
    "last_month",
    "custom",
]
AnalyticsBucketGranularity = Literal["hour", "day"]
AnalyticsMetricStatus = Literal["available", "unavailable", "partial", "restricted"]
AnalyticsDeltaDirection = Literal["up", "down", "flat", "unavailable"]
AnalyticsReportKey = Literal[
    "conversations",
    "tickets",
    "agents",
    "sla",
    "ai",
    "knowledge",
]


class AnalyticsCapabilities(BaseModel):
    can_view_overview: bool
    can_view_conversations: bool
    can_view_performance: bool
    can_view_sla: bool
    can_view_agents: bool
    can_view_tickets: bool
    can_view_ai: bool
    can_view_knowledge: bool
    can_export: bool


class AnalyticsWindowSchema(BaseModel):
    preset: AnalyticsDatePreset
    timezone: str
    start_at: datetime
    end_at: datetime
    previous_start_at: datetime
    previous_end_at: datetime
    start_date: date
    end_date: date
    bucket_granularity: AnalyticsBucketGranularity
    label: str
    previous_label: str


class AnalyticsMetricComparison(BaseModel):
    key: str
    label: str
    value: float | int | None = None
    formatted_value: str | None = None
    previous_value: float | int | None = None
    formatted_previous_value: str | None = None
    delta: float | int | None = None
    delta_percent: float | None = None
    delta_direction: AnalyticsDeltaDirection = "unavailable"
    higher_is_better: bool = True
    unit: str | None = None
    data_status: AnalyticsMetricStatus = "available"
    availability_note: str | None = None
    definition: str
    source: str


class BreakdownItem(BaseModel):
    key: str
    label: str
    count: int
    share_percent: float | None = None


class TimeSeriesPoint(BaseModel):
    bucket: str
    label: str
    values: dict[str, int | float] = Field(default_factory=dict)


class FilterOptionItem(BaseModel):
    id: str
    label: str
    secondary: str | None = None


class AnalyticsFiltersMetadataResponse(BaseModel):
    organization_id: UUID
    timezone: str
    capabilities: AnalyticsCapabilities
    presets: list[FilterOptionItem]
    channels: list[str]
    priorities: list[str]
    conversation_statuses: list[str]
    ticket_statuses: list[str]
    ticket_categories: list[str]
    tags: list[FilterOptionItem]
    agents: list[FilterOptionItem]
    sla_policies: list[FilterOptionItem]
    ai_contexts: list[FilterOptionItem]
    knowledge_collections: list[FilterOptionItem]


class AnalyticsOverviewResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    redis_cache_status: str
    capabilities: AnalyticsCapabilities
    permitted_sections: list[str]
    kpis: list[AnalyticsMetricComparison]
    volume_series: list[TimeSeriesPoint]
    data_availability_notes: list[str] = Field(default_factory=list)


class AnalyticsConversationsResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    volume_series: list[TimeSeriesPoint]
    by_channel: list[BreakdownItem]
    by_status: list[BreakdownItem]
    by_priority: list[BreakdownItem]
    by_tag: list[BreakdownItem]
    data_notes: list[str] = Field(default_factory=list)


class AnalyticsPerformanceResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    trend_series: list[TimeSeriesPoint]
    backlog_age_buckets: list[BreakdownItem]
    data_notes: list[str] = Field(default_factory=list)


class SlaPolicyComplianceRow(BaseModel):
    policy_id: UUID | None = None
    policy_name: str
    total_clocks: int
    met_count: int
    breached_count: int
    warning_count: int
    active_count: int
    compliance_rate_percent: float | None = None


class SlaAgentBreakdownRow(BaseModel):
    agent_user_id: UUID | None = None
    agent_name: str
    total_clocks: int
    met_count: int
    breached_count: int
    compliance_rate_percent: float | None = None


class AnalyticsSlaResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    trend_series: list[TimeSeriesPoint]
    by_policy: list[SlaPolicyComplianceRow]
    by_priority: list[BreakdownItem]
    by_agent: list[SlaAgentBreakdownRow]
    data_notes: list[str] = Field(default_factory=list)


class AgentPerformanceRow(BaseModel):
    agent_user_id: UUID | None = None
    agent_name: str
    agent_email: str | None = None
    role_names: list[str] = Field(default_factory=list)
    assigned_conversations_open: int = 0
    conversations_active_in_period: int = 0
    conversations_resolved_in_period: int = 0
    first_human_response_avg_seconds: float | None = None
    resolution_time_avg_seconds: float | None = None
    open_tickets_assigned: int = 0
    tickets_resolved_in_period: int = 0
    sla_met_count: int = 0
    sla_breached_count: int = 0
    sla_compliance_percent: float | None = None


class AnalyticsAgentsResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    agents: list[AgentPerformanceRow]
    unassigned_summary: AgentPerformanceRow
    data_notes: list[str] = Field(default_factory=list)


class TicketAgentBreakdownRow(BaseModel):
    agent_user_id: UUID | None = None
    agent_name: str
    open_tickets: int
    resolved_tickets: int
    breached_tickets: int


class AnalyticsTicketsResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    volume_series: list[TimeSeriesPoint]
    by_status: list[BreakdownItem]
    by_priority: list[BreakdownItem]
    by_category: list[BreakdownItem]
    by_source: list[BreakdownItem]
    by_agent: list[TicketAgentBreakdownRow]
    data_notes: list[str] = Field(default_factory=list)


class AnalyticsAiResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    usage_series: list[TimeSeriesPoint]
    by_context: list[BreakdownItem]
    draft_lifecycle: list[BreakdownItem]
    feedback_breakdown: list[BreakdownItem]
    error_breakdown: list[BreakdownItem]
    onboarding_test_runs_excluded_count: int = 0
    data_notes: list[str] = Field(default_factory=list)


class KnowledgeCollectionCoverageRow(BaseModel):
    collection_id: UUID | None = None
    collection_name: str
    visibility: str
    source_count: int
    document_count: int
    indexed_document_count: int
    chunk_count: int


class KnowledgeGapItem(BaseModel):
    query_text: str
    occurrence_count: int
    last_seen_at: datetime
    collection_id: UUID | None = None
    collection_name: str | None = None
    latest_status: str


class AnalyticsKnowledgeResponse(BaseModel):
    organization_id: UUID
    window: AnalyticsWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    metrics: list[AnalyticsMetricComparison]
    retrieval_series: list[TimeSeriesPoint]
    document_states: list[BreakdownItem]
    source_types: list[BreakdownItem]
    collections_coverage: list[KnowledgeCollectionCoverageRow]
    top_gaps: list[KnowledgeGapItem]
    restricted_collections_excluded_count: int = 0
    data_notes: list[str] = Field(default_factory=list)


class PlatformAnalyticsResponse(BaseModel):
    generated_at: datetime
    window: AnalyticsWindowSchema
    total_organizations: int
    active_organizations: int
    total_conversations_in_period: int
    total_tickets_in_period: int
    total_sla_breaches_in_period: int
    total_ai_executions_in_period: int
    ai_failure_rate_percent: float | None = None
    knowledge_documents_total: int
    knowledge_ingestion_failed_in_period: int
