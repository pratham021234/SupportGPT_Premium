"""Tenant-scoped SQLAlchemy aggregation queries for the SupportGPT Overview Dashboard."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dashboard_events import AIExecutionEvent, OperationalEvent
from app.models.knowledge import KnowledgeSource
from app.models.onboarding import OrganizationOnboarding
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig, WidgetConfig
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.rbac_audit_event import RbacAuditEvent
from app.models.role import Role
from app.models.team_invitation import TeamInvitation
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.models.workspace import Workspace


class DashboardRepository:
    """Efficient, single-tenant SQL aggregations avoiding N+1 queries and full-table scans."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_organization(self, organization_id: UUID) -> Organization | None:
        return await self.session.scalar(
            select(Organization).where(Organization.id == organization_id).limit(1)
        )

    async def get_default_workspace(self, organization_id: UUID) -> Workspace | None:
        return await self.session.scalar(
            select(Workspace)
            .where(Workspace.organization_id == organization_id)
            .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
            .limit(1)
        )

    async def get_onboarding(self, organization_id: UUID) -> OrganizationOnboarding | None:
        return await self.session.scalar(
            select(OrganizationOnboarding)
            .where(OrganizationOnboarding.organization_id == organization_id)
            .limit(1)
        )

    async def get_ai_config(self, organization_id: UUID) -> AIAgentConfig | None:
        return await self.session.scalar(
            select(AIAgentConfig).where(AIAgentConfig.organization_id == organization_id).limit(1)
        )

    async def get_human_config(self, organization_id: UUID) -> HumanSupportConfig | None:
        return await self.session.scalar(
            select(HumanSupportConfig)
            .where(HumanSupportConfig.organization_id == organization_id)
            .limit(1)
        )

    async def get_widget_config(self, organization_id: UUID) -> WidgetConfig | None:
        return await self.session.scalar(
            select(WidgetConfig).where(WidgetConfig.organization_id == organization_id).limit(1)
        )

    async def get_member_status_counts(self, organization_id: UUID) -> tuple[int, int]:
        """Return `(active_members_count, disabled_members_count)` in a single query."""
        stmt = select(
            func.coalesce(
                func.sum(case((OrganizationMembership.status == "active", 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(case((OrganizationMembership.status != "active", 1), else_=0)), 0
            ),
        ).where(OrganizationMembership.organization_id == organization_id)
        row = (await self.session.execute(stmt)).one()
        return (int(row[0] or 0), int(row[1] or 0))

    async def get_active_role_distribution(
        self, organization_id: UUID
    ) -> list[tuple[str, str, int]]:
        """Return `(role_slug, role_name, active_member_count)` grouped cleanly in SQL."""
        stmt = (
            select(
                Role.slug,
                Role.name,
                func.count(func.distinct(OrganizationMembership.id)),
            )
            .select_from(UserRoleAssignment)
            .join(
                OrganizationMembership,
                UserRoleAssignment.membership_id == OrganizationMembership.id,
            )
            .join(Role, UserRoleAssignment.role_id == Role.id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
            )
            .group_by(Role.slug, Role.name)
            .order_by(func.count(func.distinct(OrganizationMembership.id)).desc(), Role.name.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        return [(str(r[0]), str(r[1]), int(r[2] or 0)) for r in rows]

    async def count_active_pending_invitations(self, organization_id: UUID, now: datetime) -> int:
        stmt = select(func.count(TeamInvitation.id)).where(
            TeamInvitation.organization_id == organization_id,
            TeamInvitation.status == "pending",
            TeamInvitation.expires_at > now,
        )
        return int((await self.session.scalar(stmt)) or 0)

    async def get_knowledge_health_aggregates(
        self, organization_id: UUID
    ) -> tuple[dict[str, int], int, list[KnowledgeSource]]:
        """Aggregate source counts by status and fetch recent 6 sources for health summary."""
        grouped_stmt = (
            select(
                KnowledgeSource.status,
                func.count(KnowledgeSource.id),
                func.coalesce(func.sum(KnowledgeSource.chunk_count), 0),
            )
            .where(KnowledgeSource.organization_id == organization_id)
            .group_by(KnowledgeSource.status)
        )
        rows = (await self.session.execute(grouped_stmt)).all()
        status_counts: dict[str, int] = {}
        total_chunks = 0
        for st, cnt, chunks in rows:
            status_counts[str(st)] = int(cnt or 0)
            total_chunks += int(chunks or 0)

        recent_stmt = (
            select(KnowledgeSource)
            .where(KnowledgeSource.organization_id == organization_id)
            .order_by(KnowledgeSource.updated_at.desc(), KnowledgeSource.created_at.desc())
            .limit(6)
        )
        recent = list((await self.session.scalars(recent_stmt)).all())
        return (status_counts, total_chunks, recent)

    async def get_ai_execution_summary(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
    ) -> tuple[dict[str, int], float | None]:
        """Aggregate real AI execution traces and mean latency inside the reporting window."""
        stmt = (
            select(
                AIExecutionEvent.status,
                func.count(AIExecutionEvent.id),
                func.sum(case((AIExecutionEvent.escalated.is_(True), 1), else_=0)),
                func.sum(
                    case(
                        (AIExecutionEvent.refused_due_to_insufficient_evidence.is_(True), 1),
                        else_=0,
                    )
                ),
            )
            .where(
                AIExecutionEvent.organization_id == organization_id,
                AIExecutionEvent.created_at >= start_at,
                AIExecutionEvent.created_at <= end_at,
            )
            .group_by(AIExecutionEvent.status)
        )
        rows = (await self.session.execute(stmt)).all()
        summary = {
            "total": 0,
            "succeeded": 0,
            "refused": 0,
            "escalated": 0,
            "failed_or_unavailable": 0,
        }
        for st, cnt, esc, ref in rows:
            count = int(cnt or 0)
            summary["total"] += count
            summary["escalated"] += int(esc or 0)
            summary["refused"] += int(ref or 0)
            if st == "succeeded":
                summary["succeeded"] += count
            elif st in {"failed", "provider_unavailable"}:
                summary["failed_or_unavailable"] += count

        latency_stmt = select(func.avg(AIExecutionEvent.latency_ms)).where(
            AIExecutionEvent.organization_id == organization_id,
            AIExecutionEvent.created_at >= start_at,
            AIExecutionEvent.created_at <= end_at,
            AIExecutionEvent.latency_ms.is_not(None),
        )
        avg_lat = await self.session.scalar(latency_stmt)
        avg_latency_ms = round(float(avg_lat), 1) if avg_lat is not None else None
        return (summary, avg_latency_ms)

    async def list_window_timestamps_for_trends(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
    ) -> tuple[
        list[tuple[datetime, str, bool, bool]],
        list[datetime],
        list[datetime],
    ]:
        """Fetch minimal indexed columns needed to compute aligned time-series buckets."""
        ai_stmt = (
            select(
                AIExecutionEvent.created_at,
                AIExecutionEvent.status,
                AIExecutionEvent.escalated,
                AIExecutionEvent.refused_due_to_insufficient_evidence,
            )
            .where(
                AIExecutionEvent.organization_id == organization_id,
                AIExecutionEvent.created_at >= start_at,
                AIExecutionEvent.created_at <= end_at,
            )
            .order_by(AIExecutionEvent.created_at.asc())
        )
        ai_rows = [
            (row[0], str(row[1]), bool(row[2]), bool(row[3]))
            for row in (await self.session.execute(ai_stmt)).all()
        ]

        ks_stmt = (
            select(KnowledgeSource.created_at)
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.created_at >= start_at,
                KnowledgeSource.created_at <= end_at,
            )
            .order_by(KnowledgeSource.created_at.asc())
        )
        ks_rows = list((await self.session.scalars(ks_stmt)).all())

        op_stmt = (
            select(OperationalEvent.created_at)
            .where(
                OperationalEvent.organization_id == organization_id,
                OperationalEvent.created_at >= start_at,
                OperationalEvent.created_at <= end_at,
            )
            .order_by(OperationalEvent.created_at.asc())
        )
        op_rows = list((await self.session.scalars(op_stmt)).all())

        return (ai_rows, ks_rows, op_rows)

    async def list_permitted_operational_events(
        self,
        organization_id: UUID,
        *,
        allowed_categories: tuple[str, ...],
        limit: int,
    ) -> list[OperationalEvent]:
        if not allowed_categories:
            return []
        stmt = (
            select(OperationalEvent)
            .where(
                OperationalEvent.organization_id == organization_id,
                OperationalEvent.category.in_(allowed_categories),
            )
            .order_by(OperationalEvent.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def count_permitted_operational_events(
        self,
        organization_id: UUID,
        *,
        allowed_categories: tuple[str, ...],
    ) -> int:
        if not allowed_categories:
            return 0
        stmt = select(func.count(OperationalEvent.id)).where(
            OperationalEvent.organization_id == organization_id,
            OperationalEvent.category.in_(allowed_categories),
        )
        return int((await self.session.scalar(stmt)) or 0)

    async def list_recent_audit_events(
        self,
        organization_id: UUID,
        *,
        limit: int,
    ) -> list[RbacAuditEvent]:
        stmt = (
            select(RbacAuditEvent)
            .where(RbacAuditEvent.organization_id == organization_id)
            .order_by(RbacAuditEvent.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def count_audit_events(self, organization_id: UUID) -> int:
        stmt = select(func.count(RbacAuditEvent.id)).where(
            RbacAuditEvent.organization_id == organization_id
        )
        return int((await self.session.scalar(stmt)) or 0)

    async def resolve_user_names(self, user_ids: set[UUID]) -> dict[UUID, str]:
        """Batch-resolve actor full names for feed attribution without N+1 queries."""
        if not user_ids:
            return {}
        stmt = select(User.id, User.full_name).where(User.id.in_(list(user_ids)))
        rows = (await self.session.execute(stmt)).all()
        return {row[0]: str(row[1]) for row in rows}
