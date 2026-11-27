"""Resumable organization onboarding orchestration, configuration persistence, and readiness."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError
from app.core.security import TenantContext
from app.models.onboarding import OrganizationOnboarding
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig, WidgetConfig
from app.models.organization import Organization
from app.models.workspace import Workspace
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.rbac_repository import RbacRepository
from app.schemas.onboarding import (
    STEP_DEFINITIONS,
    AiAgentConfigData,
    AiAgentConfigResponse,
    CompleteOnboardingRequest,
    HumanSupportConfigData,
    HumanSupportConfigResponse,
    InstallPreparationResponse,
    OnboardingStateResponse,
    OnboardingStepKey,
    OnboardingStepMeta,
    OrganizationProfileResponse,
    ProviderCapabilityResponse,
    ReadinessCheckItem,
    ReadinessEvaluationResponse,
    RoleDistributionItem,
    TeamStructureOverviewResponse,
    TestAgentEvidenceResponse,
    TestAgentRequest,
    TestAgentResponse,
    UpdateAiAgentConfigRequest,
    UpdateHumanSupportConfigRequest,
    UpdateOrganizationProfileRequest,
    UpdateStepProgressRequest,
    UpdateWidgetConfigRequest,
    UpdateWorkspaceSetupRequest,
    WidgetConfigData,
    WidgetConfigResponse,
    WorkspaceSetupResponse,
)
from app.services.ai_onboarding_service import (
    SUPPORTED_PROVIDER_MODELS,
    execute_onboarding_test_agent,
    inspect_provider_capabilities,
    is_provider_valid,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.invitation_service import TeamInvitationService
from app.services.knowledge_ingestion import inspect_ingestion_dependencies
from app.services.rbac_seed import ensure_rbac_seeded
from app.services.rbac_service import RbacService
from app.services.url_security import normalize_optional_website_url


class OnboardingService:
    """Authoritative backend workflow for resumable onboarding and go-live readiness."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = OnboardingRepository(session)
        self._rbac_repo = RbacRepository(session)
        self._rbac_service = RbacService(session)
        self._authz = AuthorizationService(session)

    @staticmethod
    def _org_profile_is_complete(org: Organization) -> bool:
        return bool(
            org.name.strip()
            and org.country
            and org.country.strip()
            and org.timezone
            and org.timezone.strip()
            and org.default_language
            and org.default_language.strip()
            and org.support_email
            and org.support_email.strip()
        )

    @staticmethod
    def _workspace_is_complete(workspace: Workspace | None) -> bool:
        if workspace is None:
            return False
        return bool(
            workspace.name.strip()
            and workspace.timezone.strip()
            and workspace.default_language.strip()
        )

    async def _recompute_completed_steps(
        self,
        *,
        org: Organization,
        onboarding: OrganizationOnboarding,
        workspace: Workspace | None,
        ai_cfg: AIAgentConfig | None,
        human_cfg: HumanSupportConfig | None,
        widget_cfg: WidgetConfig | None,
    ) -> list[OnboardingStepKey]:
        sources = await self._repo.list_knowledge_sources(org.id)
        invitations = await self._repo.list_invitations(org.id)
        reviewed: set[str] = set(onboarding.step_payloads.get("reviewed_steps", []))
        completed: list[OnboardingStepKey] = []

        if onboarding.status != "not_started" or onboarding.started_at is not None:
            completed.append("welcome")
        if self._org_profile_is_complete(org):
            completed.append("organization_profile")
        if self._workspace_is_complete(workspace):
            completed.append("workspace_setup")
        if (
            invitations
            or "team_invitations" in reviewed
            or "team_invitations" in onboarding.completed_steps
        ):
            completed.append("team_invitations")
        if "team_structure" in reviewed or "team_structure" in onboarding.completed_steps:
            completed.append("team_structure")
        if sources or "knowledge_sources" in reviewed:
            completed.append("knowledge_sources")
        if ai_cfg is not None:
            completed.append("ai_setup")
        if human_cfg is not None:
            completed.append("human_support")
        if widget_cfg is not None:
            completed.append("widget_customization")
        test_summary = onboarding.step_payloads.get("test_agent")
        if isinstance(test_summary, dict) and test_summary.get("executed") is True:
            completed.append("test_agent")
        if "install_prep" in reviewed or "install_prep" in onboarding.completed_steps:
            completed.append("install_prep")
        if onboarding.status == "completed":
            completed.append("go_live_review")

        return completed

    async def _build_state_response(
        self,
        *,
        org: Organization,
        onboarding: OrganizationOnboarding,
        can_complete_setup: bool,
        production_ready: bool,
    ) -> OnboardingStateResponse:
        workspace = await self._repo.get_default_workspace(org.id)
        ai_cfg = await self._repo.get_ai_config(org.id)
        human_cfg = await self._repo.get_human_support_config(org.id)
        widget_cfg = await self._repo.get_widget_config(org.id)
        verified_completed = await self._recompute_completed_steps(
            org=org,
            onboarding=onboarding,
            workspace=workspace,
            ai_cfg=ai_cfg,
            human_cfg=human_cfg,
            widget_cfg=widget_cfg,
        )
        if verified_completed != list(onboarding.completed_steps):
            onboarding.completed_steps = list(verified_completed)

        completed_set = set(verified_completed)
        steps_meta = [
            OnboardingStepMeta(
                key=key,
                title=title,
                route=route,
                optional=optional,
                completed=key in completed_set,
            )
            for key, title, route, optional in STEP_DEFINITIONS
        ]
        raw_test = onboarding.step_payloads.get("test_agent")
        last_test = raw_test if isinstance(raw_test, dict) else None
        return OnboardingStateResponse(
            id=onboarding.id,
            organization_id=org.id,
            organization_name=org.name,
            status=onboarding.status,  # type: ignore[arg-type]
            current_step=onboarding.current_step,  # type: ignore[arg-type]
            completed_steps=verified_completed,
            steps=steps_meta,
            version=onboarding.version,
            started_at=onboarding.started_at,
            last_activity_at=onboarding.last_activity_at,
            completed_at=onboarding.completed_at,
            can_complete_setup=can_complete_setup,
            production_ready=production_ready,
            last_test_agent_outcome=last_test,
        )

    async def get_state(self, *, tenant: TenantContext) -> OnboardingStateResponse:
        readiness = await self.evaluate_readiness(tenant=tenant)
        return readiness.onboarding

    async def start_onboarding(
        self,
        *,
        tenant: TenantContext,
        expected_version: int | None,
        request_id: str | None = None,
    ) -> OnboardingStateResponse:
        if not self._authz.has_any_permission(
            tenant.permissions, ("organization.settings.manage", "organization.update")
        ):
            raise AuthorizationError("Insufficient permissions to start workspace onboarding.")

        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
            if onboarding.current_step == "welcome":
                onboarding.current_step = "organization_profile"
            self._repo.assert_and_bump_version(
                onboarding, expected_version=expected_version, actor_user_id=tenant.actor_id
            )
            self._repo.add_audit_event(
                organization_id=tenant.organization_id,
                actor_user_id=tenant.actor_id,
                action="onboarding.started",
                target_type="organization_onboarding",
                target_id=onboarding.id,
                request_id=request_id,
            )
            self._repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="onboarding.started",
                category="onboarding",
                outcome="info",
                actor_user_id=tenant.actor_id,
                subject_type="organization_onboarding",
                subject_id=onboarding.id,
                summary="Started workspace onboarding setup wizard.",
            )
            await self._session.commit()
            await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)

        return await self.get_state(tenant=tenant)

    async def update_step_progress(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateStepProgressRequest,
    ) -> OnboardingStateResponse:
        if not self._authz.has_any_permission(
            tenant.permissions,
            (
                "organization.settings.manage",
                "organization.update",
                "members.manage",
                "knowledge.create",
                "ai.configure",
                "integrations.manage",
            ),
        ):
            raise AuthorizationError("Read-only members cannot modify onboarding progress.")

        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = payload.current_step

        # Optional/review steps can be recorded as visited; mandatory steps check DB validity.
        if payload.mark_reviewed and payload.current_step in {
            "team_invitations",
            "team_structure",
            "knowledge_sources",
            "install_prep",
        }:
            step_payloads = dict(onboarding.step_payloads)
            reviewed = list(step_payloads.get("reviewed_steps", []))
            if payload.current_step not in reviewed:
                reviewed.append(payload.current_step)
            step_payloads["reviewed_steps"] = reviewed
            onboarding.step_payloads = step_payloads

        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )
        await self._session.commit()
        return await self.get_state(tenant=tenant)

    async def get_organization_profile(
        self, *, tenant: TenantContext
    ) -> OrganizationProfileResponse:
        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        await self._session.commit()
        return OrganizationProfileResponse(
            organization_id=org.id,
            name=org.name,
            slug=org.slug,
            website_url=org.website_url,
            industry=org.industry,
            company_size=org.company_size,
            country=org.country,
            timezone=org.timezone,
            default_language=org.default_language,
            support_email=org.support_email,
            description=org.description,
            onboarding_version=onboarding.version,
        )

    async def update_organization_profile(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateOrganizationProfileRequest,
        request_id: str | None = None,
    ) -> OrganizationProfileResponse:
        if not self._authz.has_permission(tenant.permissions, "organization.update"):
            raise AuthorizationError("Missing required permission organization.update.")

        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        normalized_website = (
            normalize_optional_website_url(payload.website_url)
            if payload.website_url is not None
            else org.website_url
        )

        org.name = payload.name
        if payload.website_url is not None:
            org.website_url = normalized_website
        if payload.industry is not None:
            org.industry = payload.industry
        if payload.company_size is not None:
            org.company_size = payload.company_size
        org.country = payload.country
        org.timezone = payload.timezone
        org.default_language = payload.default_language
        org.support_email = payload.support_email
        if payload.description is not None:
            org.description = payload.description

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=org.id, actor_user_id=tenant.actor_id
        )
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = "workspace_setup"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )

        self._repo.add_audit_event(
            organization_id=org.id,
            actor_user_id=tenant.actor_id,
            action="onboarding.organization_profile.updated",
            target_type="organization",
            target_id=org.id,
            request_id=request_id,
            event_metadata={
                "name": org.name,
                "country": org.country,
                "timezone": org.timezone,
            },
        )
        await self._session.commit()
        return await self.get_organization_profile(tenant=tenant)

    async def get_workspace_setup(self, *, tenant: TenantContext) -> WorkspaceSetupResponse:
        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=org.id, actor_user_id=tenant.actor_id
        )
        workspace = await self._repo.get_default_workspace(org.id)
        if workspace is None:
            workspace = Workspace(
                organization_id=org.id,
                name=f"{org.name} Support",
                slug="default",
                description=org.description or "",
                default_language=org.default_language or "en",
                timezone=org.timezone or "UTC",
                is_default=True,
                default_support_settings={"auto_greet": True, "require_citations": True},
                branding_config={"accent_color": "#1D4ED8"},
            )
            self._session.add(workspace)
            await self._session.commit()
        else:
            await self._session.commit()

        return WorkspaceSetupResponse(
            id=workspace.id,
            organization_id=workspace.organization_id,
            name=workspace.name,
            slug=workspace.slug,
            description=workspace.description,
            default_language=workspace.default_language,
            timezone=workspace.timezone,
            is_default=workspace.is_default,
            default_support_settings=dict(workspace.default_support_settings),
            branding_config=dict(workspace.branding_config),
            onboarding_version=onboarding.version,
        )

    async def update_workspace_setup(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateWorkspaceSetupRequest,
        request_id: str | None = None,
    ) -> WorkspaceSetupResponse:
        if not self._authz.has_permission(tenant.permissions, "organization.settings.manage"):
            raise AuthorizationError("Missing required permission organization.settings.manage.")

        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=org.id, actor_user_id=tenant.actor_id
        )
        workspace = await self._repo.get_default_workspace(org.id)
        if workspace is None:
            workspace = Workspace(
                organization_id=org.id,
                name=payload.name,
                slug="default",
                description=payload.description,
                default_language=payload.default_language,
                timezone=payload.timezone,
                is_default=True,
                default_support_settings=payload.default_support_settings,
                branding_config=payload.branding_config,
            )
            self._session.add(workspace)
            await self._session.flush()
        else:
            workspace.name = payload.name
            workspace.description = payload.description
            workspace.default_language = payload.default_language
            workspace.timezone = payload.timezone
            workspace.default_support_settings = payload.default_support_settings
            workspace.branding_config = payload.branding_config

        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = "team_invitations"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )
        self._repo.add_audit_event(
            organization_id=org.id,
            actor_user_id=tenant.actor_id,
            action="onboarding.workspace.updated",
            target_type="workspace",
            target_id=workspace.id,
            request_id=request_id,
            event_metadata={"name": workspace.name, "timezone": workspace.timezone},
        )
        await self._session.commit()
        return await self.get_workspace_setup(tenant=tenant)

    async def get_team_overview(self, *, tenant: TenantContext) -> TeamStructureOverviewResponse:
        members_list = await self._rbac_service.list_members(tenant=tenant)
        invitations_resp = await TeamInvitationService(
            self._session, self._settings
        ).list_invitations(tenant=tenant)
        roles = await self._rbac_repo.list_roles_for_organization(tenant.organization_id)
        counts = await self._rbac_repo.get_role_member_counts(tenant.organization_id)
        distribution = [
            RoleDistributionItem(
                role_id=r.id,
                slug=r.slug,
                name=r.name,
                member_count=counts.get(r.id, 0),
            )
            for r in roles
            if counts.get(r.id, 0) > 0 or r.is_system
        ]
        pending_count = sum(1 for inv in invitations_resp.invitations if inv.status == "pending")
        return TeamStructureOverviewResponse(
            organization_id=members_list.organization_id,
            organization_name=members_list.organization_name,
            team_size=members_list.total,
            pending_invitations_count=pending_count,
            members=members_list.members,
            invitations=invitations_resp.invitations,
            role_distribution=distribution,
        )

    async def get_ai_config(self, *, tenant: TenantContext) -> AiAgentConfigResponse:
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_ai_config(tenant.organization_id)
        await self._session.commit()

        caps = [
            ProviderCapabilityResponse(
                name=c.name,
                configured=c.configured,
                adapter_available=c.adapter_available,
                supported_models=list(c.supported_models),
                detail=c.detail,
            )
            for c in inspect_provider_capabilities(self._settings)
        ]

        data = (
            AiAgentConfigData(
                agent_name=cfg.agent_name,
                agent_description=cfg.agent_description,
                welcome_message=cfg.welcome_message,
                tone=cfg.tone,  # type: ignore[arg-type]
                supported_language=cfg.supported_language,
                provider=cfg.provider,  # type: ignore[arg-type]
                model_name=cfg.model_name,
                selected_source_ids=[UUID(sid) for sid in cfg.selected_source_ids],
                response_behavior=cfg.response_behavior,  # type: ignore[arg-type]
                insufficient_evidence_behavior=cfg.insufficient_evidence_behavior,  # type: ignore[arg-type]
                fallback_message=cfg.fallback_message,
                human_escalation_enabled=cfg.human_escalation_enabled,
                escalation_trigger_mode=cfg.escalation_trigger_mode,  # type: ignore[arg-type]
            )
            if cfg is not None
            else None
        )
        return AiAgentConfigResponse(
            configured=cfg is not None,
            config=data,
            provider_capabilities=caps,
            onboarding_version=onboarding.version,
        )

    async def update_ai_config(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateAiAgentConfigRequest,
        request_id: str | None = None,
    ) -> AiAgentConfigResponse:
        if not self._authz.has_permission(tenant.permissions, "ai.configure"):
            raise AuthorizationError("Missing required permission ai.configure.")

        if not is_provider_valid(payload.provider, payload.model_name):
            allowed = ", ".join(SUPPORTED_PROVIDER_MODELS.get(payload.provider, ()))
            raise AppError(
                f"Model '{payload.model_name}' is not supported for provider '{payload.provider}' "
                f"(supported: {allowed}).",
                code="invalid_ai_model",
                status_code=400,
            )

        org_sources = await self._repo.list_knowledge_sources(tenant.organization_id)
        org_source_ids = {s.id for s in org_sources}
        for sid in payload.selected_source_ids:
            if sid not in org_source_ids:
                raise AppError(
                    "One or more selected knowledge sources do not belong to this organization.",
                    code="invalid_knowledge_source_selection",
                    status_code=404,
                )

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_ai_config(tenant.organization_id)
        source_id_strs = [str(sid) for sid in dict.fromkeys(payload.selected_source_ids)]
        if cfg is None:
            cfg = AIAgentConfig(
                organization_id=tenant.organization_id,
                agent_name=payload.agent_name,
                agent_description=payload.agent_description,
                welcome_message=payload.welcome_message,
                tone=payload.tone,
                supported_language=payload.supported_language,
                provider=payload.provider,
                model_name=payload.model_name,
                selected_source_ids=source_id_strs,
                response_behavior=payload.response_behavior,
                insufficient_evidence_behavior=payload.insufficient_evidence_behavior,
                fallback_message=payload.fallback_message,
                human_escalation_enabled=payload.human_escalation_enabled,
                escalation_trigger_mode=payload.escalation_trigger_mode,
                updated_by_user_id=tenant.actor_id,
            )
            self._session.add(cfg)
            await self._session.flush()
        else:
            cfg.agent_name = payload.agent_name
            cfg.agent_description = payload.agent_description
            cfg.welcome_message = payload.welcome_message
            cfg.tone = payload.tone
            cfg.supported_language = payload.supported_language
            cfg.provider = payload.provider
            cfg.model_name = payload.model_name
            cfg.selected_source_ids = source_id_strs
            cfg.response_behavior = payload.response_behavior
            cfg.insufficient_evidence_behavior = payload.insufficient_evidence_behavior
            cfg.fallback_message = payload.fallback_message
            cfg.human_escalation_enabled = payload.human_escalation_enabled
            cfg.escalation_trigger_mode = payload.escalation_trigger_mode
            cfg.updated_by_user_id = tenant.actor_id

        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = "human_support"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="onboarding.ai_config.updated",
            target_type="ai_agent_config",
            target_id=cfg.id,
            request_id=request_id,
            event_metadata={"provider": cfg.provider, "model_name": cfg.model_name},
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ai.config.updated",
            category="ai",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="ai_agent_config",
            subject_id=cfg.id,
            summary=f"Updated AI agent '{cfg.agent_name}' ({cfg.provider}/{cfg.model_name}).",
            event_metadata={"provider": cfg.provider, "model_name": cfg.model_name},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return await self.get_ai_config(tenant=tenant)

    async def get_human_support(self, *, tenant: TenantContext) -> HumanSupportConfigResponse:
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_human_support_config(tenant.organization_id)
        await ensure_rbac_seeded(self._session)
        agents_count = await self._rbac_repo.count_active_memberships_with_role_slug(
            tenant.organization_id, "support_agent"
        )
        managers_count = await self._rbac_repo.count_active_memberships_with_role_slug(
            tenant.organization_id, "support_manager"
        )
        await self._session.commit()

        data = (
            HumanSupportConfigData(
                support_mode=cfg.support_mode,  # type: ignore[arg-type]
                human_support_enabled=cfg.human_support_enabled,
                availability_status=cfg.availability_status,  # type: ignore[arg-type]
                support_email=cfg.support_email,
                contact_instructions=cfg.contact_instructions,
                default_escalation_message=cfg.default_escalation_message,
                escalation_triggers=list(cfg.escalation_triggers),
                timezone=cfg.timezone,
                business_hours=dict(cfg.business_hours),
                assignment_mode=cfg.assignment_mode,  # type: ignore[arg-type]
            )
            if cfg is not None
            else None
        )
        return HumanSupportConfigResponse(
            configured=cfg is not None,
            config=data,
            active_support_agents_count=agents_count + managers_count,
            onboarding_version=onboarding.version,
        )

    async def update_human_support(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateHumanSupportConfigRequest,
        request_id: str | None = None,
    ) -> HumanSupportConfigResponse:
        if not self._authz.has_permission(tenant.permissions, "organization.settings.manage"):
            raise AuthorizationError("Missing required permission organization.settings.manage.")

        if payload.support_mode == "ai_only" and payload.human_support_enabled:
            raise AppError(
                "AI-only support mode cannot have human handoff enabled simultaneously.",
                code="invalid_human_support_mode",
                status_code=400,
            )
        if payload.support_mode in {"ai_with_human_handoff", "human_only"} and not (
            payload.human_support_enabled
        ):
            raise AppError(
                "Human support must be enabled for human-handoff or human-only modes.",
                code="invalid_human_support_mode",
                status_code=400,
            )

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_human_support_config(tenant.organization_id)
        if cfg is None:
            cfg = HumanSupportConfig(
                organization_id=tenant.organization_id,
                support_mode=payload.support_mode,
                human_support_enabled=payload.human_support_enabled,
                availability_status=payload.availability_status,
                support_email=payload.support_email,
                contact_instructions=payload.contact_instructions,
                default_escalation_message=payload.default_escalation_message,
                escalation_triggers=payload.escalation_triggers,
                timezone=payload.timezone,
                business_hours=payload.business_hours,
                assignment_mode=payload.assignment_mode,
                updated_by_user_id=tenant.actor_id,
            )
            self._session.add(cfg)
            await self._session.flush()
        else:
            cfg.support_mode = payload.support_mode
            cfg.human_support_enabled = payload.human_support_enabled
            cfg.availability_status = payload.availability_status
            cfg.support_email = payload.support_email
            cfg.contact_instructions = payload.contact_instructions
            cfg.default_escalation_message = payload.default_escalation_message
            cfg.escalation_triggers = payload.escalation_triggers
            cfg.timezone = payload.timezone
            cfg.business_hours = payload.business_hours
            cfg.assignment_mode = payload.assignment_mode
            cfg.updated_by_user_id = tenant.actor_id

        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = "widget_customization"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="onboarding.human_support.updated",
            target_type="human_support_config",
            target_id=cfg.id,
            request_id=request_id,
            event_metadata={"support_mode": cfg.support_mode},
        )
        await self._session.commit()
        return await self.get_human_support(tenant=tenant)

    async def get_widget_config(self, *, tenant: TenantContext) -> WidgetConfigResponse:
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_widget_config(tenant.organization_id)
        await self._session.commit()

        data = (
            WidgetConfigData(
                public_widget_key=cfg.public_widget_key,
                display_name=cfg.display_name,
                primary_color=cfg.primary_color,
                launcher_position=cfg.launcher_position,  # type: ignore[arg-type]
                greeting_message=cfg.greeting_message,
                assistant_avatar_initial=cfg.assistant_avatar_initial,
                appearance=cfg.appearance,  # type: ignore[arg-type]
                welcome_suggestions=list(cfg.welcome_suggestions),
                language=cfg.language,
                enabled=cfg.enabled,
                allowed_domains=list(cfg.allowed_domains),
            )
            if cfg is not None
            else None
        )
        return WidgetConfigResponse(
            configured=cfg is not None,
            config=data,
            onboarding_version=onboarding.version,
        )

    async def update_widget_config(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateWidgetConfigRequest,
        request_id: str | None = None,
    ) -> WidgetConfigResponse:
        if not self._authz.has_permission(tenant.permissions, "organization.settings.manage"):
            raise AuthorizationError("Missing required permission organization.settings.manage.")

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        cfg = await self._repo.get_widget_config(tenant.organization_id)
        if cfg is None:
            cfg = WidgetConfig(
                organization_id=tenant.organization_id,
                public_widget_key=f"wgt_{secrets.token_hex(12)}",
                display_name=payload.display_name,
                primary_color=payload.primary_color,
                launcher_position=payload.launcher_position,
                greeting_message=payload.greeting_message,
                assistant_avatar_initial=payload.assistant_avatar_initial,
                appearance=payload.appearance,
                welcome_suggestions=payload.welcome_suggestions,
                language=payload.language,
                enabled=payload.enabled,
                allowed_domains=payload.allowed_domains,
                updated_by_user_id=tenant.actor_id,
            )
            self._session.add(cfg)
            await self._session.flush()
        else:
            cfg.display_name = payload.display_name
            cfg.primary_color = payload.primary_color
            cfg.launcher_position = payload.launcher_position
            cfg.greeting_message = payload.greeting_message
            cfg.assistant_avatar_initial = payload.assistant_avatar_initial
            cfg.appearance = payload.appearance
            cfg.welcome_suggestions = payload.welcome_suggestions
            cfg.language = payload.language
            cfg.enabled = payload.enabled
            cfg.allowed_domains = payload.allowed_domains
            cfg.updated_by_user_id = tenant.actor_id

        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        onboarding.current_step = "test_agent"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=payload.expected_version, actor_user_id=tenant.actor_id
        )
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="onboarding.widget_config.updated",
            target_type="widget_config",
            target_id=cfg.id,
            request_id=request_id,
            event_metadata={"enabled": cfg.enabled, "appearance": cfg.appearance},
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="widget.config.updated",
            category="widget",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="widget_config",
            subject_id=cfg.id,
            summary=f"Updated chat widget '{cfg.display_name}' ({cfg.appearance}).",
            event_metadata={"enabled": cfg.enabled, "appearance": cfg.appearance},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return await self.get_widget_config(tenant=tenant)

    async def run_test_agent(
        self,
        *,
        tenant: TenantContext,
        payload: TestAgentRequest,
    ) -> TestAgentResponse:
        if not self._authz.has_any_permission(
            tenant.permissions, ("ai.playground.use", "ai.configure")
        ):
            raise AuthorizationError("Missing permission to run onboarding AI agent tests.")

        ai_cfg = await self._repo.get_ai_config(tenant.organization_id)
        human_cfg = await self._repo.get_human_support_config(tenant.organization_id)
        sources = await self._repo.list_knowledge_sources(tenant.organization_id)
        documents = await self._repo.list_documents_for_org(tenant.organization_id)

        result = await execute_onboarding_test_agent(
            question=payload.question,
            settings=self._settings,
            ai_config=ai_cfg,
            human_config=human_cfg,
            sources=sources,
            documents=documents,
        )

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        step_payloads = dict(onboarding.step_payloads)
        step_payloads["test_agent"] = {
            "executed": result.executed,
            "provider": result.provider,
            "model_name": result.model_name,
            "provider_ready": result.provider_ready,
            "retrieval_status": result.retrieval_status,
            "escalated": result.escalated,
            "refused_due_to_insufficient_evidence": result.refused_due_to_insufficient_evidence,
            "error": result.error,
            "tested_at": datetime.now(UTC).isoformat(),
        }
        onboarding.step_payloads = step_payloads
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        self._repo.assert_and_bump_version(
            onboarding, expected_version=None, actor_user_id=tenant.actor_id
        )

        if result.executed:
            if result.escalated:
                exec_status = "escalated"
            elif result.refused_due_to_insufficient_evidence:
                exec_status = "refused_insufficient_evidence"
            else:
                exec_status = "succeeded"
        elif not result.provider_ready:
            exec_status = "provider_unavailable"
        else:
            exec_status = "failed"

        workspace = await self._repo.get_default_workspace(tenant.organization_id)
        self._repo.add_ai_execution_event(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            actor_user_id=tenant.actor_id,
            source_context="onboarding_test",
            provider=result.provider,
            model_name=result.model_name,
            status=exec_status,
            retrieval_status=result.retrieval_status,
            retrieved_chunks_count=len(result.retrieved_evidence),
            latency_ms=result.latency_ms,
            escalated=result.escalated,
            refused_due_to_insufficient_evidence=result.refused_due_to_insufficient_evidence,
            error_code=None if result.executed else exec_status,
            error_message=result.error,
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            event_type="ai.test_agent.executed",
            category="ai",
            outcome="success" if result.executed else "warning",
            actor_user_id=tenant.actor_id,
            subject_type="ai_agent_config",
            subject_id=ai_cfg.id if ai_cfg else None,
            summary=f"Tested AI agent ({result.provider}/{result.model_name}): {exec_status}.",
            event_metadata={
                "status": exec_status,
                "provider": result.provider,
                "model_name": result.model_name,
            },
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)

        return TestAgentResponse(
            executed=result.executed,
            provider=result.provider,
            model_name=result.model_name,
            provider_ready=result.provider_ready,
            retrieval_status=result.retrieval_status,
            answer=result.answer,
            retrieved_evidence=[
                TestAgentEvidenceResponse(
                    source_id=UUID(ev.source_id),
                    source_name=ev.source_name,
                    source_type=ev.source_type,
                    excerpt=ev.excerpt,
                    chunk_index=ev.chunk_index,
                )
                for ev in result.retrieved_evidence
            ],
            escalated=result.escalated,
            refused_due_to_insufficient_evidence=result.refused_due_to_insufficient_evidence,
            error=result.error,
        )

    async def get_install_preparation(
        self,
        *,
        tenant: TenantContext,
    ) -> InstallPreparationResponse:
        if not self._authz.has_any_permission(
            tenant.permissions,
            ("integrations.read", "integrations.manage", "organization.settings.manage"),
        ):
            raise AuthorizationError("Missing permission to view installation preparation.")

        workspace = await self._repo.get_default_workspace(tenant.organization_id)
        widget = await self._repo.get_widget_config(tenant.organization_id)
        base_app = self._settings.FRONTEND_PUBLIC_URL.rstrip("/")

        snippet: str | None = None
        if widget is not None:
            snippet = (
                "<!-- SupportGPT Widget Embed (Pending Public Widget Runtime Deployment) -->\n"
                "<script>\n"
                "  window.SupportGPTConfig = {\n"
                f'    organizationId: "{tenant.organization_id}",\n'
                f'    widgetKey: "{widget.public_widget_key}",\n'
                f'    apiBaseUrl: "{base_app}",\n'
                f'    appearance: "{widget.appearance}"\n'
                "  };\n"
                "</script>"
            )

        return InstallPreparationResponse(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            public_widget_key=widget.public_widget_key if widget else None,
            widget_enabled=bool(widget and widget.enabled),
            allowed_domains=list(widget.allowed_domains) if widget else [],
            snippet=snippet,
            widget_runtime_status="pending_implementation",
            widget_runtime_detail=(
                "The public widget bundle endpoint and live domain installation verifier are not "
                "yet implemented in this phase. Installation remains pending until the Widget "
                "Runtime module is deployed."
            ),
            instructions=[
                "Save allowed production domains on the Widget Customization step.",
                (
                    "Copy the generated configuration block using your public workspace and "
                    "widget IDs (no secret keys are included)."
                ),
                (
                    "Wait until the public widget runtime phase is deployed before routing "
                    "customer traffic live."
                ),
            ],
        )

    async def evaluate_readiness(self, *, tenant: TenantContext) -> ReadinessEvaluationResponse:
        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=org.id, actor_user_id=tenant.actor_id
        )
        workspace = await self._repo.get_default_workspace(org.id)
        sources = await self._repo.list_knowledge_sources(org.id)
        ai_cfg = await self._repo.get_ai_config(org.id)
        human_cfg = await self._repo.get_human_support_config(org.id)
        widget_cfg = await self._repo.get_widget_config(org.id)

        org_ok = self._org_profile_is_complete(org)
        ws_ok = self._workspace_is_complete(workspace)
        ai_ok = ai_cfg is not None
        human_ok = human_cfg is not None
        widget_ok = widget_cfg is not None

        setup_checks = [
            ReadinessCheckItem(
                key="organization_profile",
                label="Organization profile complete",
                category="setup",
                mandatory_for_setup=True,
                mandatory_for_go_live=True,
                passed=org_ok,
                status="complete" if org_ok else "incomplete",
                detail=(
                    f"{org.name} ({org.country}, {org.timezone})"
                    if org_ok
                    else (
                        "Complete required organization name, country, timezone, language, "
                        "and support email."
                    )
                ),
                action_route="/app/onboarding/organization",
            ),
            ReadinessCheckItem(
                key="workspace_setup",
                label="Default workspace configured",
                category="setup",
                mandatory_for_setup=True,
                mandatory_for_go_live=True,
                passed=ws_ok,
                status="complete" if ws_ok else "incomplete",
                detail=(
                    f"Workspace '{workspace.name}' configured."
                    if ws_ok and workspace
                    else "Configure default workspace name, language, and timezone."
                ),
                action_route="/app/onboarding/workspace",
            ),
            ReadinessCheckItem(
                key="ai_configuration",
                label="AI agent configuration saved",
                category="setup",
                mandatory_for_setup=True,
                mandatory_for_go_live=True,
                passed=ai_ok,
                status="complete" if ai_ok else "incomplete",
                detail=(
                    f"Agent '{ai_cfg.agent_name}' ({ai_cfg.provider}/{ai_cfg.model_name})"
                    if ai_ok and ai_cfg
                    else "Save AI agent identity, provider selection, and fallback behavior."
                ),
                action_route="/app/onboarding/ai-setup",
            ),
            ReadinessCheckItem(
                key="human_support",
                label="Human support rules reviewed",
                category="setup",
                mandatory_for_setup=True,
                mandatory_for_go_live=True,
                passed=human_ok,
                status="complete" if human_ok else "incomplete",
                detail=(
                    f"Support mode: {human_cfg.support_mode}"
                    if human_ok and human_cfg
                    else "Configure support mode, availability, and escalation message."
                ),
                action_route="/app/onboarding/human-support",
            ),
            ReadinessCheckItem(
                key="widget_configuration",
                label="Chat widget customization saved",
                category="setup",
                mandatory_for_setup=True,
                mandatory_for_go_live=True,
                passed=widget_ok,
                status="complete" if widget_ok else "incomplete",
                detail=(
                    f"Widget '{widget_cfg.display_name}' ({widget_cfg.primary_color})"
                    if widget_ok and widget_cfg
                    else "Configure widget display name, theme, color, and greeting."
                ),
                action_route="/app/onboarding/widget",
            ),
        ]

        can_complete_setup = all(item.passed for item in setup_checks if item.mandatory_for_setup)
        if can_complete_setup and onboarding.status == "in_progress":
            onboarding.status = "ready_for_review"

        indexed_sources = [s for s in sources if s.status == "indexed"]
        deps_report = await inspect_ingestion_dependencies(self._settings)
        caps = {c.name: c for c in inspect_provider_capabilities(self._settings)}
        selected_cap = caps.get(ai_cfg.provider) if ai_cfg else None
        provider_ready = bool(
            selected_cap and selected_cap.configured and selected_cap.adapter_available
        )

        last_test = onboarding.step_payloads.get("test_agent")
        test_passed = bool(isinstance(last_test, dict) and last_test.get("executed") is True)

        live_dependencies = [
            ReadinessCheckItem(
                key="knowledge_indexed",
                label="Knowledge source indexed in vector store",
                category="dependency",
                mandatory_for_setup=False,
                mandatory_for_go_live=bool(
                    ai_cfg and ai_cfg.response_behavior == "strict_grounded"
                ),
                passed=len(indexed_sources) > 0,
                status="ready" if indexed_sources else "pending_dependencies",
                detail=(
                    f"{len(indexed_sources)} indexed knowledge source(s)."
                    if indexed_sources
                    else (
                        f"{len(sources)} source(s) staged; {deps_report.message}"
                        if sources
                        else "No knowledge sources submitted or indexed yet."
                    )
                ),
                action_route="/app/onboarding/knowledge",
            ),
            ReadinessCheckItem(
                key="ai_provider_ready",
                label="Selected AI provider configured and reachable",
                category="dependency",
                mandatory_for_setup=False,
                mandatory_for_go_live=True,
                passed=provider_ready,
                status="ready" if provider_ready else "unavailable",
                detail=(
                    selected_cap.detail
                    if selected_cap
                    else "Save an AI provider selection before verifying connectivity."
                ),
                action_route="/app/onboarding/ai-setup",
            ),
            ReadinessCheckItem(
                key="test_agent_passed",
                label="Live test execution succeeded",
                category="dependency",
                mandatory_for_setup=False,
                mandatory_for_go_live=True,
                passed=test_passed,
                status="ready" if test_passed else "pending_test",
                detail=(
                    "Latest agent test executed against backend service."
                    if test_passed
                    else (
                        "Run a live test query on the Test AI Agent step once provider "
                        "credentials are active."
                    )
                ),
                action_route="/app/onboarding/test-agent",
            ),
            ReadinessCheckItem(
                key="widget_runtime_available",
                label="Public widget delivery runtime deployed",
                category="dependency",
                mandatory_for_setup=False,
                mandatory_for_go_live=True,
                passed=False,
                status="pending_implementation",
                detail=(
                    "Public widget script runtime is not yet implemented in this release phase."
                ),
                action_route="/app/onboarding/install",
            ),
        ]

        production_ready = can_complete_setup and all(
            item.passed for item in live_dependencies if item.mandatory_for_go_live
        )

        if production_ready:
            deployment_state = "production_ready"
        elif onboarding.status == "completed":
            deployment_state = "setup_completed_dependencies_pending"
        elif can_complete_setup:
            deployment_state = "ready_for_setup_completion"
        else:
            deployment_state = "configuration_incomplete"

        state = await self._build_state_response(
            org=org,
            onboarding=onboarding,
            can_complete_setup=can_complete_setup,
            production_ready=production_ready,
        )
        await self._session.commit()

        return ReadinessEvaluationResponse(
            can_complete_setup=can_complete_setup,
            production_ready=production_ready,
            deployment_state=deployment_state,
            setup_checks=setup_checks,
            live_dependencies=live_dependencies,
            onboarding=state,
        )

    async def complete_onboarding(
        self,
        *,
        tenant: TenantContext,
        payload: CompleteOnboardingRequest,
        request_id: str | None = None,
    ) -> ReadinessEvaluationResponse:
        if not self._authz.has_permission(tenant.permissions, "organization.settings.manage"):
            raise AuthorizationError("Missing required permission organization.settings.manage.")

        readiness = await self.evaluate_readiness(tenant=tenant)
        if not readiness.can_complete_setup:
            missing = [item.key for item in readiness.setup_checks if not item.passed]
            raise ConflictError(
                "Cannot complete onboarding until mandatory steps are finished: "
                f"{', '.join(missing)}.",
                code="onboarding_requirements_incomplete",
            )

        if payload.require_production_ready and not readiness.production_ready:
            raise ConflictError(
                "Organization cannot be marked production-ready while AI provider, "
                "indexed knowledge, or public widget runtime dependencies are pending.",
                code="production_dependencies_not_ready",
            )

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        onboarding.status = "completed"
        onboarding.current_step = "go_live_review"
        now = datetime.now(UTC)
        onboarding.completed_at = now
        onboarding.completed_by_user_id = tenant.actor_id
        self._repo.assert_and_bump_version(
            onboarding,
            expected_version=payload.expected_version,
            actor_user_id=tenant.actor_id,
        )
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="onboarding.completed",
            target_type="organization_onboarding",
            target_id=onboarding.id,
            request_id=request_id,
            event_metadata={
                "production_ready": readiness.production_ready,
                "deployment_state": readiness.deployment_state,
            },
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="onboarding.completed",
            category="onboarding",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="organization_onboarding",
            subject_id=onboarding.id,
            summary="Completed mandatory workspace onboarding configuration.",
            event_metadata={"production_ready": readiness.production_ready},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return await self.evaluate_readiness(tenant=tenant)
