"""Pydantic schemas and reporting period validation for the enterprise Overview Dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ReportingPreset = Literal["24h", "7d", "30d", "90d", "custom"]
MetricDataStatus = Literal["available", "unavailable", "restricted"]
MetricWindowType = Literal["period", "current_state", "cumulative"]
ActivityCategory = Literal["onboarding", "knowledge", "team", "ai", "widget", "audit", "support"]


class ReportingWindowSchema(BaseModel):
    preset: ReportingPreset
    start_at: datetime
    end_at: datetime
    label: str
    bucket_granularity: Literal["hour", "day"]


class DashboardContextInfo(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_slug: str
    workspace_id: UUID | None = None
    workspace_name: str
    workspace_timezone: str
    workspace_language: str
    onboarding_status: str
    onboarding_completed_steps: int
    onboarding_total_steps: int
    onboarding_current_step: str
    onboarding_redirect_recommended: bool


class DashboardCapabilityFlags(BaseModel):
    can_view_metrics: bool
    can_view_trends: bool
    can_view_knowledge: bool
    can_view_ai_health: bool
    can_view_team_workload: bool
    can_view_org_members: bool
    can_manage_team: bool
    can_view_audit_logs: bool
    can_configure_onboarding: bool
    can_configure_ai: bool
    can_create_knowledge: bool


class DashboardKpiMetric(BaseModel):
    key: str
    label: str
    category: Literal["support_operations", "workspace_foundation"]
    value: float | int | None = None
    formatted_value: str | None = None
    unit: str | None = None
    data_status: MetricDataStatus
    availability_reason: str | None = None
    window_type: MetricWindowType
    formula: str
    data_source: str
    empty_behavior: str
    detail_href: str | None = None


class DashboardMetricsResponse(BaseModel):
    organization_id: UUID
    window: ReportingWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    redis_cache_status: str
    support_kpis: list[DashboardKpiMetric]
    foundation_kpis: list[DashboardKpiMetric]


class TrendBucketPoint(BaseModel):
    bucket: str
    label: str
    conversations_created: int = 0
    conversations_resolved: int = 0
    ai_runs: int
    ai_succeeded: int
    ai_escalated: int
    ai_refused: int
    ai_failed: int
    knowledge_sources_added: int
    operational_events: int


class DashboardTrendsResponse(BaseModel):
    organization_id: UUID
    window: ReportingWindowSchema
    generated_at: datetime
    support_conversations_available: bool = False
    support_conversations_message: str
    series: list[TrendBucketPoint]
    totals_in_window: dict[str, int]
    channel_distribution: dict[str, int] = Field(default_factory=dict)


class DashboardActivityItem(BaseModel):
    id: UUID
    source: Literal["operational", "audit"]
    category: str
    action: str
    outcome: str
    description: str
    actor_user_id: UUID | None = None
    actor_name: str | None = None
    subject_type: str
    subject_id: UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DashboardActivityResponse(BaseModel):
    organization_id: UUID
    generated_at: datetime
    total: int
    limit: int
    offset: int
    has_more: bool
    audit_logs_included: bool
    items: list[DashboardActivityItem]


class KnowledgeSourceSummaryItem(BaseModel):
    id: UUID
    name: str
    source_type: str
    status: str
    chunk_count: int
    error_message: str | None = None
    updated_at: datetime
    last_synced_at: datetime | None = None


class DashboardKnowledgeHealthResponse(BaseModel):
    organization_id: UUID
    generated_at: datetime
    total_sources: int
    indexed_sources: int
    processing_sources: int
    pending_sources: int
    failed_sources: int
    disabled_sources: int
    total_chunks: int
    total_documents: int = 0
    indexed_documents: int = 0
    processing_documents: int = 0
    blocked_documents: int = 0
    failed_documents: int = 0
    indexed_chunks: int = 0
    redis_status: str
    qdrant_status: str
    async_worker_available: bool
    vector_index_available: bool
    embedding_configured: bool = False
    embedding_status: str = "unconfigured"
    embedding_message: str = ""
    dependency_message: str
    recent_sources: list[KnowledgeSourceSummaryItem]


class DashboardProviderCapability(BaseModel):
    name: str
    configured: bool
    adapter_available: bool
    detail: str


class DashboardAiHealthResponse(BaseModel):
    organization_id: UUID
    window: ReportingWindowSchema
    generated_at: datetime
    configured: bool
    agent_name: str | None = None
    provider: str | None = None
    model_name: str | None = None
    response_behavior: str | None = None
    provider_ready: bool
    total_executions_in_window: int
    succeeded_executions: int
    refused_insufficient_evidence: int
    escalated_executions: int
    failed_or_unavailable_executions: int
    avg_latency_ms: float | None = None
    provider_capabilities: list[DashboardProviderCapability]
    conversation_metrics_available: bool = False
    instrumentation_note: str


class TeamRoleWorkloadCount(BaseModel):
    role_slug: str
    role_name: str
    member_count: int


class DashboardTeamWorkloadResponse(BaseModel):
    organization_id: UUID
    generated_at: datetime
    scope: Literal["organization", "self", "restricted"]
    active_members_count: int | None = None
    disabled_members_count: int | None = None
    support_agents_count: int | None = None
    support_managers_count: int | None = None
    pending_invitations_count: int | None = None
    assigned_conversations_count: int | None = None
    unassigned_conversations_count: int | None = None
    role_distribution: list[TeamRoleWorkloadCount]
    inbox_operational: bool = False
    workload_note: str


class DashboardSectionRestricted(BaseModel):
    restricted: bool = True
    reason: str


class DashboardOverviewResponse(BaseModel):
    context: DashboardContextInfo
    capabilities: DashboardCapabilityFlags
    window: ReportingWindowSchema
    generated_at: datetime
    cache_hit: bool = False
    redis_cache_status: str
    support_kpis: list[DashboardKpiMetric]
    foundation_kpis: list[DashboardKpiMetric]
    trends: DashboardTrendsResponse | None = None
    ai_health: DashboardAiHealthResponse | None = None
    knowledge_health: DashboardKnowledgeHealthResponse | None = None
    team_workload: DashboardTeamWorkloadResponse | None = None
    recent_activity: DashboardActivityResponse
