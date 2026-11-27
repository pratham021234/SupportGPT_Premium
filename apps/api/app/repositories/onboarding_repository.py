"""Tenant-scoped SQLAlchemy repository for onboarding, workspaces, invites, and setup configs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.dashboard_events import AIExecutionEvent, OperationalEvent
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.onboarding import OrganizationOnboarding
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig, WidgetConfig
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.rbac_audit_event import RbacAuditEvent
from app.models.team_invitation import TeamInvitation
from app.models.user import User
from app.models.workspace import Workspace


class OnboardingRepository:
    """Data access for tenant-scoped onboarding state, workspaces, invites, and setup configs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_organization(self, organization_id: UUID) -> Organization | None:
        return await self.session.scalar(
            select(Organization).where(Organization.id == organization_id).limit(1)
        )

    async def get_onboarding(self, organization_id: UUID) -> OrganizationOnboarding | None:
        return await self.session.scalar(
            select(OrganizationOnboarding)
            .where(OrganizationOnboarding.organization_id == organization_id)
            .limit(1)
        )

    async def get_or_create_onboarding(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None = None,
    ) -> OrganizationOnboarding:
        existing = await self.get_onboarding(organization_id)
        if existing is not None:
            return existing
        onboarding = OrganizationOnboarding(
            organization_id=organization_id,
            status="not_started",
            current_step="welcome",
            completed_steps=[],
            step_payloads={},
            version=1,
            started_by_user_id=actor_user_id,
            last_updated_by_user_id=actor_user_id,
        )
        self.session.add(onboarding)
        await self.session.flush()
        return onboarding

    @staticmethod
    def assert_and_bump_version(
        onboarding: OrganizationOnboarding,
        *,
        expected_version: int | None,
        actor_user_id: UUID,
    ) -> None:
        if expected_version is not None and onboarding.version != expected_version:
            raise ConflictError(
                "Onboarding configuration was updated elsewhere. Refresh and retry.",
                code="onboarding_version_conflict",
            )
        now = datetime.now(UTC)
        if onboarding.started_at is None:
            onboarding.started_at = now
        if onboarding.started_by_user_id is None:
            onboarding.started_by_user_id = actor_user_id
        onboarding.last_updated_by_user_id = actor_user_id
        onboarding.last_activity_at = now
        onboarding.version += 1

    async def get_default_workspace(self, organization_id: UUID) -> Workspace | None:
        stmt = (
            select(Workspace)
            .where(Workspace.organization_id == organization_id)
            .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def list_invitations(self, organization_id: UUID) -> list[TeamInvitation]:
        stmt = (
            select(TeamInvitation)
            .where(TeamInvitation.organization_id == organization_id)
            .order_by(TeamInvitation.created_at.desc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_invitation_for_org(
        self,
        invitation_id: UUID,
        organization_id: UUID,
    ) -> TeamInvitation | None:
        stmt = (
            select(TeamInvitation)
            .where(
                TeamInvitation.id == invitation_id,
                TeamInvitation.organization_id == organization_id,
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_invitation_by_token_hash(self, token_hash: str) -> TeamInvitation | None:
        stmt = select(TeamInvitation).where(TeamInvitation.token_hash == token_hash).limit(1)
        return await self.session.scalar(stmt)

    async def get_pending_invitation_for_email(
        self,
        organization_id: UUID,
        email: str,
    ) -> TeamInvitation | None:
        stmt = (
            select(TeamInvitation)
            .where(
                TeamInvitation.organization_id == organization_id,
                TeamInvitation.email == email.lower(),
                TeamInvitation.status == "pending",
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def count_pending_invitations(self, organization_id: UUID) -> int:
        stmt = select(func.count(TeamInvitation.id)).where(
            TeamInvitation.organization_id == organization_id,
            TeamInvitation.status == "pending",
        )
        return (await self.session.scalar(stmt)) or 0

    async def get_membership_by_email(
        self,
        organization_id: UUID,
        email: str,
    ) -> OrganizationMembership | None:
        stmt = (
            select(OrganizationMembership)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                User.email == email.lower(),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def list_knowledge_sources(self, organization_id: UUID) -> list[KnowledgeSource]:
        stmt = (
            select(KnowledgeSource)
            .where(KnowledgeSource.organization_id == organization_id)
            .order_by(KnowledgeSource.created_at.desc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_knowledge_source(
        self,
        source_id: UUID,
        organization_id: UUID,
    ) -> KnowledgeSource | None:
        stmt = (
            select(KnowledgeSource)
            .where(
                KnowledgeSource.id == source_id,
                KnowledgeSource.organization_id == organization_id,
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def find_active_knowledge_source_by_hash(
        self,
        organization_id: UUID,
        content_hash: str,
    ) -> KnowledgeSource | None:
        stmt = (
            select(KnowledgeSource)
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.content_hash == content_hash,
                KnowledgeSource.status != "disabled",
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def list_documents_for_org(self, organization_id: UUID) -> list[KnowledgeDocument]:
        stmt = (
            select(KnowledgeDocument)
            .where(KnowledgeDocument.organization_id == organization_id)
            .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.chunk_index.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def delete_documents_for_source(
        self,
        source_id: UUID,
        organization_id: UUID,
    ) -> None:
        """Delete child chunks explicitly so cascade works across PostgreSQL and SQLite."""
        await self.session.execute(
            delete(KnowledgeDocument).where(
                KnowledgeDocument.source_id == source_id,
                KnowledgeDocument.organization_id == organization_id,
            )
        )

    async def get_ai_config(self, organization_id: UUID) -> AIAgentConfig | None:
        return await self.session.scalar(
            select(AIAgentConfig).where(AIAgentConfig.organization_id == organization_id).limit(1)
        )

    async def get_human_support_config(
        self,
        organization_id: UUID,
    ) -> HumanSupportConfig | None:
        return await self.session.scalar(
            select(HumanSupportConfig)
            .where(HumanSupportConfig.organization_id == organization_id)
            .limit(1)
        )

    async def get_widget_config(self, organization_id: UUID) -> WidgetConfig | None:
        return await self.session.scalar(
            select(WidgetConfig).where(WidgetConfig.organization_id == organization_id).limit(1)
        )

    def add_audit_event(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        target_type: str,
        target_id: UUID | None,
        request_id: str | None = None,
        event_metadata: dict[str, Any] | None = None,
    ) -> RbacAuditEvent:
        event = RbacAuditEvent(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            request_id=request_id,
            event_metadata=event_metadata,
        )
        self.session.add(event)
        return event

    def add_operational_event(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID | None = None,
        event_type: str,
        category: str,
        outcome: str = "info",
        actor_user_id: UUID | None = None,
        subject_type: str,
        subject_id: UUID | None = None,
        summary: str,
        event_metadata: dict[str, Any] | None = None,
    ) -> OperationalEvent:
        """Record an append-only operational milestone distinct from security audit logs."""
        event = OperationalEvent(
            organization_id=organization_id,
            workspace_id=workspace_id,
            event_type=event_type,
            category=category,
            outcome=outcome,
            actor_user_id=actor_user_id,
            subject_type=subject_type,
            subject_id=subject_id,
            summary=summary[:320],
            event_metadata=event_metadata or {},
        )
        self.session.add(event)
        return event

    def add_ai_execution_event(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        source_context: str = "onboarding_test",
        provider: str,
        model_name: str,
        status: str,
        retrieval_status: str,
        retrieved_chunks_count: int = 0,
        latency_ms: int | None = None,
        escalated: bool = False,
        refused_due_to_insufficient_evidence: bool = False,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> AIExecutionEvent:
        """Record immutable AI runtime/test execution telemetry."""
        event = AIExecutionEvent(
            organization_id=organization_id,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            source_context=source_context,
            provider=provider,
            model_name=model_name,
            status=status,
            retrieval_status=retrieval_status,
            retrieved_chunks_count=retrieved_chunks_count,
            latency_ms=latency_ms,
            escalated=escalated,
            refused_due_to_insufficient_evidence=refused_due_to_insufficient_evidence,
            error_code=error_code,
            error_message=error_message[:500] if error_message else None,
        )
        self.session.add(event)
        return event
