"""Tenant-scoped SQLAlchemy aggregation queries for the SupportGPT Overview Dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dashboard_events import AIExecutionEvent, OperationalEvent
from app.models.inbox import Conversation
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.models.onboarding import OrganizationOnboarding
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig, WidgetConfig
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.rbac_audit_event import RbacAuditEvent
from app.models.role import Role
from app.models.team_invitation import TeamInvitation
from app.models.tickets import SlaExecutionRecord, SlaPolicy, Ticket
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.models.workspace import Workspace


class DashboardRepository:
    """Efficient, single-tenant SQL aggregations avoiding N+1 queries and full-table scans."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _scalar_count(self, stmt: Select[int]) -> int:
        return (await self.session.scalar(stmt)) or 0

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
        return [(r[0], r[1], r[2] or 0) for r in rows]

    async def count_active_pending_invitations(self, organization_id: UUID, now: datetime) -> int:
        stmt = select(func.count(TeamInvitation.id)).where(
            TeamInvitation.organization_id == organization_id,
            TeamInvitation.status == "pending",
            TeamInvitation.expires_at > now,
        )
        return await self._scalar_count(stmt)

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
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.archived_at.is_(None),
            )
            .group_by(KnowledgeSource.status)
        )
        rows = (await self.session.execute(grouped_stmt)).all()
        status_counts: dict[str, int] = {}
        total_chunks = 0
        for st, cnt, chunks in rows:
            status_counts[st] = cnt or 0
            total_chunks += chunks or 0

        recent_stmt = (
            select(KnowledgeSource)
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.archived_at.is_(None),
            )
            .order_by(KnowledgeSource.updated_at.desc(), KnowledgeSource.created_at.desc())
            .limit(6)
        )
        recent = list((await self.session.scalars(recent_stmt)).all())
        return (status_counts, total_chunks, recent)

    async def get_knowledge_document_health_aggregates(
        self, organization_id: UUID
    ) -> tuple[dict[str, int], int]:
        """Aggregate current document indexing states and active indexed chunk count."""
        doc_stmt = (
            select(KnowledgeDocument.indexing_state, func.count(KnowledgeDocument.id))
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.is_current.is_(True),
                KnowledgeDocument.deleted_at.is_(None),
                KnowledgeDocument.archived_at.is_(None),
            )
            .group_by(KnowledgeDocument.indexing_state)
        )
        doc_rows = (await self.session.execute(doc_stmt)).all()
        doc_counts: dict[str, int] = {st: cnt or 0 for st, cnt in doc_rows}

        chunk_stmt = select(func.count(KnowledgeChunk.id)).where(
            KnowledgeChunk.organization_id == organization_id,
            KnowledgeChunk.is_active.is_(True),
            KnowledgeChunk.indexing_state == "indexed",
        )
        indexed_chunks = (await self.session.scalar(chunk_stmt)) or 0
        return (doc_counts, indexed_chunks)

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
            count = cnt or 0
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
            (row[0], row[1], row[2], row[3]) for row in (await self.session.execute(ai_stmt)).all()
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
        return await self._scalar_count(stmt)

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
        return await self._scalar_count(stmt)

    async def resolve_user_names(self, user_ids: set[UUID]) -> dict[UUID, str]:
        """Batch-resolve actor full names for feed attribution without N+1 queries."""
        if not user_ids:
            return {}
        stmt = select(User.id, User.full_name).where(User.id.in_(list(user_ids)))
        rows = (await self.session.execute(stmt)).all()
        return {row[0]: row[1] for row in rows}

    # ------------------------------------------------------------------
    # Prompt 6 Live Conversation & Support Aggregations
    # ------------------------------------------------------------------

    async def count_total_org_conversations(
        self,
        organization_id: UUID,
        *,
        scoped_to_user_id: UUID | None = None,
    ) -> int:
        filters = [Conversation.organization_id == organization_id]
        if scoped_to_user_id is not None:
            filters.append(Conversation.assigned_user_id == scoped_to_user_id)
        return await self._scalar_count(select(func.count(Conversation.id)).where(*filters))

    async def get_conversation_kpi_aggregates(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        scoped_to_user_id: UUID | None = None,
    ) -> dict[str, int | float | None]:
        """Compute verified tenant-isolated support KPIs cleanly without SQLite/PG drift."""
        base = [Conversation.organization_id == organization_id]
        if scoped_to_user_id is not None:
            base.append(Conversation.assigned_user_id == scoped_to_user_id)

        total_created = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.created_at >= start_at,
                Conversation.created_at <= end_at,
            )
        )

        open_current = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.status.in_(("open", "pending")),
            )
        )

        ai_resolved = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.status == "resolved",
                Conversation.resolution_type == "ai_verified",
                Conversation.human_participated.is_(False),
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at <= end_at,
            )
        )

        human_resolved = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.status == "resolved",
                Conversation.resolution_type == "human_resolved",
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at <= end_at,
            )
        )

        resolved_total_window = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.status == "resolved",
                Conversation.resolution_type.in_(("human_resolved", "ai_verified")),
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at <= end_at,
            )
        )

        escalated_window = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.is_escalated.is_(True),
                Conversation.escalated_at.is_not(None),
                Conversation.escalated_at >= start_at,
                Conversation.escalated_at <= end_at,
            )
        )

        eligible_denominator = await self._scalar_count(
            select(func.count(func.distinct(Conversation.id))).where(
                *base,
                or_(
                    and_(
                        Conversation.created_at >= start_at,
                        Conversation.created_at <= end_at,
                    ),
                    and_(
                        Conversation.resolved_at.is_not(None),
                        Conversation.resolved_at >= start_at,
                        Conversation.resolved_at <= end_at,
                    ),
                ),
            )
        )

        resp_rows = (
            await self.session.execute(
                select(
                    Conversation.first_customer_message_at,
                    Conversation.first_human_response_at,
                ).where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at <= end_at,
                    Conversation.first_customer_message_at.is_not(None),
                    Conversation.first_human_response_at.is_not(None),
                )
            )
        ).all()
        elapsed_secs: list[float] = []
        for cust_at, hum_at in resp_rows:
            if cust_at is not None and hum_at is not None:
                diff = (hum_at - cust_at).total_seconds()
                if diff >= 0:
                    elapsed_secs.append(diff)
        avg_first_human_sec: float | None = (
            round(sum(elapsed_secs) / len(elapsed_secs), 1) if elapsed_secs else None
        )

        resolution_rate: float | None = (
            round(min(100.0, (resolved_total_window / eligible_denominator) * 100.0), 1)
            if eligible_denominator > 0
            else None
        )

        return {
            "total_conversations": total_created,
            "open_conversations": open_current,
            "ai_resolved_conversations": ai_resolved,
            "human_resolved_conversations": human_resolved,
            "human_escalated_conversations": escalated_window,
            "avg_first_response_seconds": avg_first_human_sec,
            "resolution_rate": resolution_rate,
            "resolution_eligible_count": eligible_denominator,
        }

    async def list_conversation_trends_and_channels(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        scoped_to_user_id: UUID | None = None,
    ) -> tuple[list[datetime], list[datetime], dict[str, int]]:
        base = [Conversation.organization_id == organization_id]
        if scoped_to_user_id is not None:
            base.append(Conversation.assigned_user_id == scoped_to_user_id)

        created_dates = list(
            (
                await self.session.scalars(
                    select(Conversation.created_at).where(
                        *base,
                        Conversation.created_at >= start_at,
                        Conversation.created_at <= end_at,
                    )
                )
            ).all()
        )
        resolved_dates = [
            dt
            for dt in (
                await self.session.scalars(
                    select(Conversation.resolved_at).where(
                        *base,
                        Conversation.status == "resolved",
                        Conversation.resolved_at.is_not(None),
                        Conversation.resolved_at >= start_at,
                        Conversation.resolved_at <= end_at,
                    )
                )
            ).all()
            if dt is not None
        ]

        chan_rows = (
            await self.session.execute(
                select(Conversation.channel, func.count(Conversation.id))
                .where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at <= end_at,
                )
                .group_by(Conversation.channel)
            )
        ).all()
        channels = {ch: cnt or 0 for ch, cnt in chan_rows}
        return created_dates, resolved_dates, channels

    async def get_open_assignment_counts(
        self,
        organization_id: UUID,
        *,
        actor_user_id: UUID | None = None,
        self_only: bool = False,
    ) -> tuple[int, int | None]:
        """Return `(assigned_open_count, unassigned_open_count_or_none)`."""
        if self_only and actor_user_id is not None:
            mine = await self._scalar_count(
                select(func.count(Conversation.id)).where(
                    Conversation.organization_id == organization_id,
                    Conversation.status.in_(("open", "pending")),
                    Conversation.assigned_user_id == actor_user_id,
                )
            )
            return (mine, None)

        row = (
            await self.session.execute(
                select(
                    func.coalesce(
                        func.sum(case((Conversation.assigned_user_id.is_not(None), 1), else_=0)),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((Conversation.assigned_user_id.is_(None), 1), else_=0)),
                        0,
                    ),
                ).where(
                    Conversation.organization_id == organization_id,
                    Conversation.status.in_(("open", "pending")),
                )
            )
        ).one()
        return (int(row[0] or 0), int(row[1] or 0))

    async def count_total_org_tickets_and_slas(
        self,
        organization_id: UUID,
        *,
        scoped_to_user_id: UUID | None = None,
    ) -> tuple[int, int, int]:
        """Return `(total_tickets, total_sla_policies, total_sla_clocks)` for KPI gating."""
        ticket_filters: list[Any] = [
            Ticket.organization_id == organization_id,
            Ticket.archived_at.is_(None),
        ]
        if scoped_to_user_id is not None:
            ticket_filters.append(Ticket.assigned_user_id == scoped_to_user_id)

        total_tickets = await self._scalar_count(
            select(func.count(Ticket.id)).where(*ticket_filters)
        )
        total_policies = await self._scalar_count(
            select(func.count(SlaPolicy.id)).where(SlaPolicy.organization_id == organization_id)
        )
        sla_filters: list[Any] = [SlaExecutionRecord.organization_id == organization_id]
        if scoped_to_user_id is not None:
            sla_filters.append(
                SlaExecutionRecord.ticket_id.in_(select(Ticket.id).where(*ticket_filters))
            )
        total_clocks = await self._scalar_count(
            select(func.count(SlaExecutionRecord.id)).where(*sla_filters)
        )
        return (total_tickets, total_policies, total_clocks)

    async def get_ticket_and_sla_kpi_aggregates(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        scoped_to_user_id: UUID | None = None,
    ) -> dict[str, int]:
        """Compute tenant-isolated ticket & SLA KPIs scoped by reporting window and RBAC."""
        ticket_filters: list[Any] = [
            Ticket.organization_id == organization_id,
            Ticket.archived_at.is_(None),
        ]
        if scoped_to_user_id is not None:
            ticket_filters.append(Ticket.assigned_user_id == scoped_to_user_id)

        tickets_created = await self._scalar_count(
            select(func.count(Ticket.id)).where(
                *ticket_filters,
                Ticket.created_at >= start_at,
                Ticket.created_at <= end_at,
            )
        )
        open_tickets = await self._scalar_count(
            select(func.count(Ticket.id)).where(
                *ticket_filters,
                Ticket.status.in_(("new", "open", "pending", "on_hold")),
            )
        )
        resolved_tickets = await self._scalar_count(
            select(func.count(Ticket.id)).where(
                *ticket_filters,
                Ticket.resolved_at.is_not(None),
                Ticket.resolved_at >= start_at,
                Ticket.resolved_at <= end_at,
            )
        )

        accessible_ticket_subquery = select(Ticket.id).where(*ticket_filters)
        sla_at_risk_tickets = await self._scalar_count(
            select(func.count(func.distinct(SlaExecutionRecord.ticket_id))).where(
                SlaExecutionRecord.organization_id == organization_id,
                SlaExecutionRecord.state == "warning",
                SlaExecutionRecord.completed_at.is_(None),
                SlaExecutionRecord.ticket_id.in_(accessible_ticket_subquery),
            )
        )
        sla_breaches = await self._scalar_count(
            select(func.count(SlaExecutionRecord.id)).where(
                SlaExecutionRecord.organization_id == organization_id,
                SlaExecutionRecord.state == "breached",
                SlaExecutionRecord.breached_at.is_not(None),
                SlaExecutionRecord.breached_at >= start_at,
                SlaExecutionRecord.breached_at <= end_at,
                SlaExecutionRecord.ticket_id.in_(accessible_ticket_subquery),
            )
        )

        return {
            "tickets_created": tickets_created,
            "open_tickets": open_tickets,
            "resolved_tickets": resolved_tickets,
            "sla_at_risk_tickets": sla_at_risk_tickets,
            "sla_breaches": sla_breaches,
        }
