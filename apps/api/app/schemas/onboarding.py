"""Pydantic v2 contracts for organization onboarding, invitations, setup configs, and go-live."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.passwords import PASSWORD_MAX_LENGTH, validate_password_policy
from app.schemas.rbac import OrganizationMemberResponse, RoleSummaryResponse

OnboardingStatus = Literal["not_started", "in_progress", "ready_for_review", "completed"]
OnboardingStepKey = Literal[
    "welcome",
    "organization_profile",
    "workspace_setup",
    "team_invitations",
    "team_structure",
    "knowledge_sources",
    "ai_setup",
    "human_support",
    "widget_customization",
    "test_agent",
    "install_prep",
    "go_live_review",
]

STEP_DEFINITIONS: tuple[tuple[OnboardingStepKey, str, str, bool], ...] = (
    ("welcome", "Welcome", "/app/onboarding", False),
    ("organization_profile", "Organization Profile", "/app/onboarding/organization", False),
    ("workspace_setup", "Workspace Setup", "/app/onboarding/workspace", False),
    ("team_invitations", "Team Invitations", "/app/onboarding/team", True),
    ("team_structure", "Team Structure", "/app/onboarding/team-structure", True),
    ("knowledge_sources", "Knowledge Sources", "/app/onboarding/knowledge", True),
    ("ai_setup", "AI Agent Setup", "/app/onboarding/ai-setup", False),
    ("human_support", "Human Support", "/app/onboarding/human-support", False),
    ("widget_customization", "Chat Widget", "/app/onboarding/widget", False),
    ("test_agent", "Test AI Agent", "/app/onboarding/test-agent", True),
    ("install_prep", "Install Preparation", "/app/onboarding/install", True),
    ("go_live_review", "Go-Live Review", "/app/onboarding/review", False),
)

VALID_STEP_KEYS: frozenset[str] = frozenset(item[0] for item in STEP_DEFINITIONS)
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DOMAIN_RE = re.compile(r"^(\*\.)?[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9-]+)+(:\d{1,5})?$")


def strip_unsafe_html(text: str) -> str:
    return _HTML_TAG_RE.sub("", text).strip()


class OnboardingStepMeta(BaseModel):
    key: OnboardingStepKey
    title: str
    route: str
    optional: bool
    completed: bool


class OnboardingStateResponse(BaseModel):
    id: UUID
    organization_id: UUID
    organization_name: str
    status: OnboardingStatus
    current_step: OnboardingStepKey
    completed_steps: list[OnboardingStepKey]
    steps: list[OnboardingStepMeta]
    version: int
    started_at: datetime | None = None
    last_activity_at: datetime | None = None
    completed_at: datetime | None = None
    can_complete_setup: bool = False
    production_ready: bool = False
    last_test_agent_outcome: dict[str, Any] | None = None


class StartOnboardingRequest(BaseModel):
    expected_version: int | None = Field(default=None, ge=1)


class UpdateStepProgressRequest(BaseModel):
    current_step: OnboardingStepKey
    mark_reviewed: bool = False
    expected_version: int | None = Field(default=None, ge=1)


class OrganizationProfileResponse(BaseModel):
    organization_id: UUID
    name: str
    slug: str
    website_url: str | None = None
    industry: str | None = None
    company_size: str | None = None
    country: str | None = None
    timezone: str | None = None
    default_language: str | None = None
    support_email: str | None = None
    description: str | None = None
    onboarding_version: int


class UpdateOrganizationProfileRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    website_url: str | None = Field(default=None, max_length=320)
    industry: str | None = Field(default=None, max_length=120)
    company_size: str | None = Field(default=None, max_length=64)
    country: str = Field(min_length=2, max_length=120)
    timezone: str = Field(min_length=2, max_length=64)
    default_language: str = Field(min_length=2, max_length=32)
    support_email: EmailStr
    description: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("name", "country", "timezone", "default_language", mode="before")
    @classmethod
    def _strip_req(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("support_email", mode="after")
    @classmethod
    def _norm_email(cls, value: EmailStr) -> str:
        return value.strip().lower()

    @field_validator("industry", "company_size", "description", mode="before")
    @classmethod
    def _strip_opt(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return str(value)


class WorkspaceSetupResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str
    default_language: str
    timezone: str
    is_default: bool
    default_support_settings: dict[str, Any]
    branding_config: dict[str, Any]
    onboarding_version: int


class UpdateWorkspaceSetupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    default_language: str = Field(min_length=2, max_length=32)
    timezone: str = Field(min_length=2, max_length=64)
    default_support_settings: dict[str, Any] = Field(default_factory=dict)
    branding_config: dict[str, Any] = Field(default_factory=dict)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("name", "description", "default_language", "timezone", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class TeamInvitationCreateRequest(BaseModel):
    emails: list[EmailStr] = Field(min_length=1, max_length=10)
    role_ids: list[UUID] = Field(min_length=1, max_length=10)

    @field_validator("emails", mode="after")
    @classmethod
    def _dedupe_emails(cls, value: list[EmailStr]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for item in value:
            norm = str(item).strip().lower()
            if norm not in seen:
                seen.add(norm)
                result.append(norm)
        return result


class TeamInvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    email: str
    role_ids: list[UUID]
    role_names: list[str]
    status: Literal["pending", "accepted", "revoked", "expired"]
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    last_sent_at: datetime | None = None
    delivery_status: str | None = None
    created_at: datetime


class TeamInvitationBatchResponse(BaseModel):
    invitations: list[TeamInvitationResponse]
    message: str


class TeamInvitationsListResponse(BaseModel):
    invitations: list[TeamInvitationResponse]
    delegatable_roles: list[RoleSummaryResponse]
    total: int


class RoleDistributionItem(BaseModel):
    role_id: UUID
    slug: str
    name: str
    member_count: int


class TeamStructureOverviewResponse(BaseModel):
    organization_id: UUID
    organization_name: str
    team_size: int
    pending_invitations_count: int
    members: list[OrganizationMemberResponse]
    invitations: list[TeamInvitationResponse]
    role_distribution: list[RoleDistributionItem]


class InvitationInspectResponse(BaseModel):
    organization_name: str
    role_names: list[str]
    email_masked: str
    status: Literal["pending", "accepted", "revoked", "expired"]
    valid: bool
    expires_at: datetime
    email_matches_current_user: bool | None = None


class AcceptInvitationTokenRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)

    @field_validator("token", mode="before")
    @classmethod
    def _strip_token(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AcceptInvitationNewUserRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    confirm_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    accept_terms: bool

    @field_validator("token", "full_name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("password", mode="after")
    @classmethod
    def _check_pw(cls, value: str) -> str:
        return validate_password_policy(value)

    @model_validator(mode="after")
    def _check_match_and_terms(self) -> AcceptInvitationNewUserRequest:
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if not self.accept_terms:
            raise ValueError("You must accept the Terms and Privacy Policy.")
        return self


class KnowledgeWebsiteCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    source_url: str = Field(min_length=8, max_length=1000)

    @field_validator("name", "source_url", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class KnowledgeFaqCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    question: str = Field(min_length=5, max_length=500)
    answer: str = Field(min_length=10, max_length=8000)

    @field_validator("name", "question", "answer", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class KnowledgeSourceStatusUpdateRequest(BaseModel):
    action: Literal["retry", "disable", "enable"]


class KnowledgeSourceResponse(BaseModel):
    id: UUID
    organization_id: UUID
    workspace_id: UUID | None = None
    source_type: str
    name: str
    status: Literal["pending", "processing", "indexed", "failed", "disabled"]
    source_url: str | None = None
    original_filename: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    chunk_count: int
    error_message: str | None = None
    source_metadata: dict[str, Any]
    last_synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class IngestionDependencyResponse(BaseModel):
    redis_status: str
    qdrant_status: str
    async_worker_available: bool
    vector_index_available: bool
    message: str


class KnowledgeSourcesListResponse(BaseModel):
    sources: list[KnowledgeSourceResponse]
    dependencies: IngestionDependencyResponse
    total: int


class ProviderCapabilityResponse(BaseModel):
    name: str
    configured: bool
    adapter_available: bool
    supported_models: list[str]
    detail: str


class AiAgentConfigData(BaseModel):
    agent_name: str
    agent_description: str
    welcome_message: str
    tone: Literal["professional", "concise", "empathetic", "technical"]
    supported_language: str
    provider: Literal["gemini", "openai", "anthropic"]
    model_name: str
    selected_source_ids: list[UUID]
    response_behavior: Literal["strict_grounded", "balanced_conservative"]
    insufficient_evidence_behavior: Literal["refuse_and_clarify", "escalate_to_human"]
    fallback_message: str
    human_escalation_enabled: bool
    escalation_trigger_mode: Literal["low_confidence", "explicit_request", "both"]


class AiAgentConfigResponse(BaseModel):
    configured: bool
    config: AiAgentConfigData | None = None
    provider_capabilities: list[ProviderCapabilityResponse]
    onboarding_version: int


class UpdateAiAgentConfigRequest(BaseModel):
    agent_name: str = Field(min_length=2, max_length=120)
    agent_description: str = Field(default="", max_length=600)
    welcome_message: str = Field(min_length=5, max_length=1000)
    tone: Literal["professional", "concise", "empathetic", "technical"] = "professional"
    supported_language: str = Field(min_length=2, max_length=32)
    provider: Literal["gemini", "openai", "anthropic"] = "gemini"
    model_name: str = Field(min_length=2, max_length=120)
    selected_source_ids: list[UUID] = Field(default_factory=list)
    response_behavior: Literal["strict_grounded", "balanced_conservative"] = "strict_grounded"
    insufficient_evidence_behavior: Literal["refuse_and_clarify", "escalate_to_human"] = (
        "refuse_and_clarify"
    )
    fallback_message: str = Field(min_length=5, max_length=1000)
    human_escalation_enabled: bool = True
    escalation_trigger_mode: Literal["low_confidence", "explicit_request", "both"] = "both"
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator(
        "agent_name",
        "agent_description",
        "welcome_message",
        "supported_language",
        "fallback_message",
        mode="before",
    )
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class HumanSupportConfigData(BaseModel):
    support_mode: Literal["ai_only", "ai_with_human_handoff", "human_only"]
    human_support_enabled: bool
    availability_status: Literal["unconfigured", "configured_business_hours", "offline"]
    support_email: str | None = None
    contact_instructions: str
    default_escalation_message: str
    escalation_triggers: list[str]
    timezone: str
    business_hours: dict[str, Any]
    assignment_mode: Literal["unassigned_queue", "round_robin_future"]


class HumanSupportConfigResponse(BaseModel):
    configured: bool
    config: HumanSupportConfigData | None = None
    active_support_agents_count: int
    onboarding_version: int


class UpdateHumanSupportConfigRequest(BaseModel):
    support_mode: Literal["ai_only", "ai_with_human_handoff", "human_only"]
    human_support_enabled: bool
    availability_status: Literal["unconfigured", "configured_business_hours", "offline"] = (
        "configured_business_hours"
    )
    support_email: EmailStr | None = None
    contact_instructions: str = Field(default="", max_length=600)
    default_escalation_message: str = Field(min_length=5, max_length=1000)
    escalation_triggers: list[str] = Field(default_factory=list, max_length=10)
    timezone: str = Field(min_length=2, max_length=64)
    business_hours: dict[str, Any] = Field(default_factory=dict)
    assignment_mode: Literal["unassigned_queue", "round_robin_future"] = "unassigned_queue"
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("support_email", mode="after")
    @classmethod
    def _norm_email(cls, value: EmailStr | None) -> str | None:
        return value.strip().lower() if value is not None else None


class WidgetConfigData(BaseModel):
    public_widget_key: str
    display_name: str
    primary_color: str
    launcher_position: Literal["bottom-right", "bottom-left"]
    greeting_message: str
    assistant_avatar_initial: str
    appearance: Literal["light", "dark", "system"]
    welcome_suggestions: list[str]
    language: str
    enabled: bool
    allowed_domains: list[str]


class WidgetConfigResponse(BaseModel):
    configured: bool
    config: WidgetConfigData | None = None
    onboarding_version: int


class UpdateWidgetConfigRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    primary_color: str = Field(default="#1D4ED8")
    launcher_position: Literal["bottom-right", "bottom-left"] = "bottom-right"
    greeting_message: str = Field(min_length=3, max_length=500)
    assistant_avatar_initial: str = Field(default="S", min_length=1, max_length=4)
    appearance: Literal["light", "dark", "system"] = "light"
    welcome_suggestions: list[str] = Field(default_factory=list, max_length=4)
    language: str = Field(min_length=2, max_length=32)
    enabled: bool = True
    allowed_domains: list[str] = Field(default_factory=list, max_length=20)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("display_name", "greeting_message", "assistant_avatar_initial", mode="after")
    @classmethod
    def _sanitize_text(cls, value: str) -> str:
        cleaned = strip_unsafe_html(value)
        if not cleaned:
            raise ValueError("Field cannot be empty after removing unsafe markup.")
        return cleaned

    @field_validator("primary_color", mode="after")
    @classmethod
    def _check_hex_color(cls, value: str) -> str:
        cleaned = value.strip()
        if not _HEX_COLOR_RE.match(cleaned):
            raise ValueError("Primary color must be a valid 6-digit hex code (e.g. #1D4ED8).")
        return cleaned.upper()

    @field_validator("welcome_suggestions", mode="after")
    @classmethod
    def _sanitize_suggestions(cls, value: list[str]) -> list[str]:
        cleaned = [strip_unsafe_html(item)[:120] for item in value]
        return [item for item in cleaned if item]

    @field_validator("allowed_domains", mode="after")
    @classmethod
    def _validate_domains(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for raw in value:
            dom = raw.strip().lower()
            if not dom:
                continue
            if not _DOMAIN_RE.match(dom):
                raise ValueError(f"Invalid allowed domain pattern: '{raw}'.")
            if dom not in result:
                result.append(dom)
        return result


class TestAgentRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)

    @field_validator("question", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class TestAgentEvidenceResponse(BaseModel):
    source_id: UUID
    source_name: str
    source_type: str
    excerpt: str
    chunk_index: int


class TestAgentResponse(BaseModel):
    executed: bool
    provider: str
    model_name: str
    provider_ready: bool
    retrieval_status: str
    answer: str | None = None
    retrieved_evidence: list[TestAgentEvidenceResponse]
    escalated: bool
    refused_due_to_insufficient_evidence: bool
    error: str | None = None


class InstallPreparationResponse(BaseModel):
    organization_id: UUID
    workspace_id: UUID | None = None
    public_widget_key: str | None = None
    widget_enabled: bool
    allowed_domains: list[str]
    snippet: str | None = None
    widget_runtime_status: Literal["pending_implementation"]
    widget_runtime_detail: str
    instructions: list[str]


class ReadinessCheckItem(BaseModel):
    key: str
    label: str
    category: Literal["setup", "dependency"]
    mandatory_for_setup: bool
    mandatory_for_go_live: bool
    passed: bool
    status: str
    detail: str
    action_route: str


class ReadinessEvaluationResponse(BaseModel):
    can_complete_setup: bool
    production_ready: bool
    deployment_state: str
    setup_checks: list[ReadinessCheckItem]
    live_dependencies: list[ReadinessCheckItem]
    onboarding: OnboardingStateResponse


class CompleteOnboardingRequest(BaseModel):
    expected_version: int | None = Field(default=None, ge=1)
    require_production_ready: bool = False
