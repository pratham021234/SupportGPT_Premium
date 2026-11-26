"""Organization onboarding, knowledge source setup, AI/widget setup, and readiness routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthenticatedContext,
    require_any_permission,
    require_permissions,
)
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.db.session import get_db
from app.schemas.auth import GenericActionResponse
from app.schemas.onboarding import (
    AiAgentConfigResponse,
    CompleteOnboardingRequest,
    HumanSupportConfigResponse,
    InstallPreparationResponse,
    KnowledgeFaqCreateRequest,
    KnowledgeSourceResponse,
    KnowledgeSourcesListResponse,
    KnowledgeSourceStatusUpdateRequest,
    KnowledgeWebsiteCreateRequest,
    OnboardingStateResponse,
    OrganizationProfileResponse,
    ReadinessEvaluationResponse,
    StartOnboardingRequest,
    TeamInvitationBatchResponse,
    TeamInvitationCreateRequest,
    TeamInvitationResponse,
    TeamInvitationsListResponse,
    TeamStructureOverviewResponse,
    TestAgentRequest,
    TestAgentResponse,
    UpdateAiAgentConfigRequest,
    UpdateHumanSupportConfigRequest,
    UpdateOrganizationProfileRequest,
    UpdateStepProgressRequest,
    UpdateWidgetConfigRequest,
    UpdateWorkspaceSetupRequest,
    WidgetConfigResponse,
    WorkspaceSetupResponse,
)
from app.services.invitation_service import TeamInvitationService
from app.services.knowledge_onboarding_service import KnowledgeOnboardingService
from app.services.onboarding_service import OnboardingService

router = APIRouter(prefix="/onboarding")

_ONBOARDING_VIEW_PERMISSIONS = (
    "organization.settings.manage",
    "organization.update",
    "members.read",
    "members.manage",
    "knowledge.create",
    "ai.configure",
    "integrations.read",
    "integrations.manage",
)


def _request_id(request: Request) -> str | None:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    return request.headers.get("X-Request-ID")


@router.get(
    "",
    response_model=OnboardingStateResponse,
    summary="Get organization onboarding workflow status and completed steps",
)
async def get_onboarding_status(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStateResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_state(tenant=auth_ctx.tenant)


@router.post(
    "/start",
    response_model=OnboardingStateResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Initialize or resume organization onboarding",
)
async def start_onboarding(
    request: Request,
    payload: StartOnboardingRequest | None = None,
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("organization.settings.manage", "organization.update")
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStateResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).start_onboarding(
        tenant=auth_ctx.tenant,
        expected_version=payload.expected_version if payload else None,
        request_id=_request_id(request),
    )


@router.patch(
    "/progress",
    response_model=OnboardingStateResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update current onboarding step pointer and mark reviewed optional steps",
)
async def update_onboarding_progress(
    payload: UpdateStepProgressRequest,
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission(
            "organization.settings.manage",
            "organization.update",
            "members.manage",
            "knowledge.create",
            "ai.configure",
            "integrations.manage",
        )
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStateResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_step_progress(
        tenant=auth_ctx.tenant, payload=payload
    )


@router.get(
    "/organization-profile",
    response_model=OrganizationProfileResponse,
    summary="Retrieve organization profile fields for onboarding",
)
async def get_organization_profile(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> OrganizationProfileResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_organization_profile(tenant=auth_ctx.tenant)


@router.put(
    "/organization-profile",
    response_model=OrganizationProfileResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save validated organization profile metadata",
)
async def update_organization_profile(
    request: Request,
    payload: UpdateOrganizationProfileRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("organization.update")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> OrganizationProfileResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_organization_profile(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/workspace",
    response_model=WorkspaceSetupResponse,
    summary="Retrieve default workspace settings",
)
async def get_workspace_setup(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceSetupResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_workspace_setup(tenant=auth_ctx.tenant)


@router.put(
    "/workspace",
    response_model=WorkspaceSetupResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save default workspace settings scoped to the organization",
)
async def update_workspace_setup(
    request: Request,
    payload: UpdateWorkspaceSetupRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("organization.settings.manage")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceSetupResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_workspace_setup(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/invitations",
    response_model=TeamInvitationsListResponse,
    summary="List organization team invitations and delegatable roles",
)
async def list_invitations(
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("members.read", "members.manage")
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TeamInvitationsListResponse:
    assert auth_ctx.tenant is not None
    return await TeamInvitationService(db, settings).list_invitations(tenant=auth_ctx.tenant)


@router.post(
    "/invitations",
    response_model=TeamInvitationBatchResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create and email expiring team invitations with delegatable roles",
)
async def create_invitations(
    request: Request,
    payload: TeamInvitationCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.manage", "roles.assign")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TeamInvitationBatchResponse:
    assert auth_ctx.tenant is not None
    return await TeamInvitationService(db, settings).create_invitations(
        tenant=auth_ctx.tenant,
        inviter=auth_ctx.user,
        payload=payload,
        request_id=_request_id(request),
    )


@router.post(
    "/invitations/{invitation_id}/resend",
    response_model=TeamInvitationResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Rotate invitation token and resend invitation email",
)
async def resend_invitation(
    invitation_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.manage", "roles.assign")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TeamInvitationResponse:
    assert auth_ctx.tenant is not None
    return await TeamInvitationService(db, settings).resend_invitation(
        tenant=auth_ctx.tenant,
        inviter=auth_ctx.user,
        invitation_id=invitation_id,
        request_id=_request_id(request),
    )


@router.post(
    "/invitations/{invitation_id}/revoke",
    response_model=TeamInvitationResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Revoke a pending team invitation",
)
async def revoke_invitation(
    invitation_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.manage")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TeamInvitationResponse:
    assert auth_ctx.tenant is not None
    return await TeamInvitationService(db, settings).revoke_invitation(
        tenant=auth_ctx.tenant,
        actor_user_id=auth_ctx.user.id,
        invitation_id=invitation_id,
        request_id=_request_id(request),
    )


@router.get(
    "/team-overview",
    response_model=TeamStructureOverviewResponse,
    summary="Get real team members, pending invitations, and role distribution",
)
async def get_team_overview(
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.read")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TeamStructureOverviewResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_team_overview(tenant=auth_ctx.tenant)


@router.get(
    "/knowledge-sources",
    response_model=KnowledgeSourcesListResponse,
    summary="List organization knowledge sources and vector/worker readiness",
)
async def list_knowledge_sources(
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.read")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourcesListResponse:
    assert auth_ctx.tenant is not None
    return await KnowledgeOnboardingService(db, settings).list_sources(tenant=auth_ctx.tenant)


@router.post(
    "/knowledge-sources/upload",
    response_model=KnowledgeSourceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Upload and stage a PDF, DOCX, TXT, Markdown, or CSV knowledge file",
)
async def upload_knowledge_file(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.create")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    assert auth_ctx.tenant is not None
    raw_bytes = await file.read()
    return await KnowledgeOnboardingService(db, settings).upload_file_source(
        tenant=auth_ctx.tenant,
        filename=file.filename or "upload.txt",
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        display_name=name,
        request_id=_request_id(request),
    )


@router.post(
    "/knowledge-sources/website",
    response_model=KnowledgeSourceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Register a SSRF-validated public website URL knowledge source",
)
async def create_website_source(
    request: Request,
    payload: KnowledgeWebsiteCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.create")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    assert auth_ctx.tenant is not None
    return await KnowledgeOnboardingService(db, settings).create_website_source(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.post(
    "/knowledge-sources/faq",
    response_model=KnowledgeSourceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a manual FAQ knowledge entry",
)
async def create_faq_source(
    request: Request,
    payload: KnowledgeFaqCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.create")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    assert auth_ctx.tenant is not None
    return await KnowledgeOnboardingService(db, settings).create_faq_source(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.patch(
    "/knowledge-sources/{source_id}",
    response_model=KnowledgeSourceResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Retry ingestion or enable/disable an organization knowledge source",
)
async def update_knowledge_source(
    source_id: UUID,
    request: Request,
    payload: KnowledgeSourceStatusUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.update")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    assert auth_ctx.tenant is not None
    return await KnowledgeOnboardingService(db, settings).update_source_status(
        tenant=auth_ctx.tenant,
        source_id=source_id,
        action=payload.action,
        request_id=_request_id(request),
    )


@router.delete(
    "/knowledge-sources/{source_id}",
    response_model=GenericActionResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Remove an organization knowledge source and staged files",
)
async def delete_knowledge_source(
    source_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("knowledge.delete")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    assert auth_ctx.tenant is not None
    await KnowledgeOnboardingService(db, settings).delete_source(
        tenant=auth_ctx.tenant,
        source_id=source_id,
        request_id=_request_id(request),
    )
    return GenericActionResponse(message="Knowledge source removed.")


@router.get(
    "/ai-config",
    response_model=AiAgentConfigResponse,
    summary="Retrieve organization AI agent configuration and provider readiness",
)
async def get_ai_config(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AiAgentConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_ai_config(tenant=auth_ctx.tenant)


@router.put(
    "/ai-config",
    response_model=AiAgentConfigResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save validated initial AI agent behavior and provider selection",
)
async def update_ai_config(
    request: Request,
    payload: UpdateAiAgentConfigRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("ai.configure")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AiAgentConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_ai_config(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/human-support",
    response_model=HumanSupportConfigResponse,
    summary="Retrieve human support, handoff, and business-hours settings",
)
async def get_human_support(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> HumanSupportConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_human_support(tenant=auth_ctx.tenant)


@router.put(
    "/human-support",
    response_model=HumanSupportConfigResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save human support and escalation configuration",
)
async def update_human_support(
    request: Request,
    payload: UpdateHumanSupportConfigRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("organization.settings.manage")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> HumanSupportConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_human_support(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/widget",
    response_model=WidgetConfigResponse,
    summary="Retrieve chat widget customization settings",
)
async def get_widget_config(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_widget_config(tenant=auth_ctx.tenant)


@router.put(
    "/widget",
    response_model=WidgetConfigResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save validated chat widget customization settings",
)
async def update_widget_config(
    request: Request,
    payload: UpdateWidgetConfigRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("organization.settings.manage")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConfigResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).update_widget_config(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.post(
    "/test-agent",
    response_model=TestAgentResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Execute an onboarding test query against configured AI and retrieval boundaries",
)
async def run_test_agent(
    payload: TestAgentRequest,
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("ai.playground.use", "ai.configure")
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TestAgentResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).run_test_agent(
        tenant=auth_ctx.tenant,
        payload=payload,
    )


@router.get(
    "/install",
    response_model=InstallPreparationResponse,
    summary="Get workspace/widget installation preparation details and snippet",
)
async def get_install_preparation(
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission(
            "integrations.read", "integrations.manage", "organization.settings.manage"
        )
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> InstallPreparationResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).get_install_preparation(tenant=auth_ctx.tenant)


@router.get(
    "/readiness",
    response_model=ReadinessEvaluationResponse,
    summary="Evaluate backend setup completion and external dependency go-live readiness",
)
async def get_readiness(
    auth_ctx: AuthenticatedContext = Depends(require_any_permission(*_ONBOARDING_VIEW_PERMISSIONS)),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ReadinessEvaluationResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).evaluate_readiness(tenant=auth_ctx.tenant)


@router.post(
    "/complete",
    response_model=ReadinessEvaluationResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Complete organization setup wizard once backend mandatory checks pass",
)
async def complete_onboarding(
    request: Request,
    payload: CompleteOnboardingRequest | None = None,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("organization.settings.manage")),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ReadinessEvaluationResponse:
    assert auth_ctx.tenant is not None
    return await OnboardingService(db, settings).complete_onboarding(
        tenant=auth_ctx.tenant,
        payload=payload or CompleteOnboardingRequest(),
        request_id=_request_id(request),
    )
