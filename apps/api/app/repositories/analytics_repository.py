"""Tenant-scoped SQLAlchemy queries for Enterprise Analytics & Operational Intelligence."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dashboard_events import AIExecutionEvent
from app.models.inbox import (
    Conversation,
    ConversationAIDraft,
    ConversationAssignmentHistory,
    ConversationMessage,
    ConversationTag,
    ConversationTagLink,
    Customer,
)
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeRetrievalLog,
    KnowledgeSource,
)
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.role import Role
from app.models.tickets import (
    EscalationExecution,
    SlaExecutionRecord,
    SlaPolicy,
    Ticket,
    TicketAssignmentHistory,
)
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.models.workspace import Workspace


def _conv_filters(
    *,
    organization_id: UUID,
    channel: str | None = None,
    priority: str | None = None,
    status: str | None = None,
    agent_user_id: UUID | None = None,
    tag_id: UUID | None = None,
) -> list[Any]:
    conds: list[Any] = [Conversation.organization_id == organization_id]
    if channel:
        conds.append(Conversation.channel == channel)
    if priority:
        conds.append(Conversation.priority == priority)
    if status:
        conds.append(Conversation.status == status)
    if agent_user_id is not None:
        conds.append(Conversation.assigned_user_id == agent_user_id)
    if tag_id is not None:
        tag_subq = select(ConversationTagLink.conversation_id).where(
            ConversationTagLink.organization_id == organization_id,
            ConversationTagLink.tag_id == tag_id,
        )
        conds.append(Conversation.id.in_(tag_subq))
    return conds


def _ticket_filters(
    *,
    organization_id: UUID,
    priority: str | None = None,
    status: str | None = None,
    category: str | None = None,
    agent_user_id: UUID | None = None,
) -> list[Any]:
    conds: list[Any] = [
        Ticket.organization_id == organization_id,
        Ticket.archived_at.is_(None),
    ]
    if priority:
        conds.append(Ticket.priority == priority)
    if status:
        conds.append(Ticket.status == status)
    if category:
        conds.append(Ticket.category == category)
    if agent_user_id is not None:
        conds.append(Ticket.assigned_user_id == agent_user_id)
    return conds


class AnalyticsRepository:
    """Efficient tenant-scoped aggregations across operational tables."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _scalar_count(self, stmt: Select[Any]) -> int:
        val = await self.session.scalar(stmt)
        return int(val) if val is not None else 0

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

    async def list_org_members(self, organization_id: UUID) -> dict[UUID, dict[str, Any]]:
        stmt = (
            select(
                User.id,
                User.full_name,
                User.email,
                Role.name,
            )
            .select_from(OrganizationMembership)
            .join(User, User.id == OrganizationMembership.user_id)
            .outerjoin(
                UserRoleAssignment,
                UserRoleAssignment.membership_id == OrganizationMembership.id,
            )
            .outerjoin(Role, Role.id == UserRoleAssignment.role_id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
            )
            .order_by(User.full_name.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        members: dict[UUID, dict[str, Any]] = {}
        for uid, full_name, email, role_name in rows:
            entry = members.setdefault(
                uid,
                {
                    "user_id": uid,
                    "full_name": full_name,
                    "email": email,
                    "role_names": [],
                },
            )
            if role_name and role_name not in entry["role_names"]:
                entry["role_names"].append(role_name)
        return members

    async def list_filter_options(
        self,
        organization_id: UUID,
        *,
        accessible_collection_ids: set[UUID] | None = None,
        include_knowledge: bool = False,
        include_sla: bool = False,
    ) -> dict[str, Any]:
        channels_rows = (
            await self.session.scalars(
                select(Conversation.channel)
                .where(Conversation.organization_id == organization_id)
                .distinct()
                .order_by(Conversation.channel.asc())
            )
        ).all()
        categories_rows = (
            await self.session.scalars(
                select(Ticket.category)
                .where(
                    Ticket.organization_id == organization_id,
                    Ticket.archived_at.is_(None),
                )
                .distinct()
                .order_by(Ticket.category.asc())
            )
        ).all()
        tags = list(
            (
                await self.session.execute(
                    select(ConversationTag.id, ConversationTag.name, ConversationTag.color)
                    .where(ConversationTag.organization_id == organization_id)
                    .order_by(ConversationTag.name.asc())
                )
            ).all()
        )
        sla_policies: list[tuple[UUID, str, bool]] = []
        if include_sla:
            sla_policies = list(
                (
                    await self.session.execute(
                        select(SlaPolicy.id, SlaPolicy.name, SlaPolicy.is_active)
                        .where(SlaPolicy.organization_id == organization_id)
                        .order_by(SlaPolicy.name.asc())
                    )
                ).all()
            )
        collections: list[tuple[UUID, str, str]] = []
        if include_knowledge:
            cols = (
                await self.session.execute(
                    select(
                        KnowledgeCollection.id,
                        KnowledgeCollection.name,
                        KnowledgeCollection.visibility,
                    )
                    .where(
                        KnowledgeCollection.organization_id == organization_id,
                        KnowledgeCollection.is_archived.is_(False),
                    )
                    .order_by(KnowledgeCollection.name.asc())
                )
            ).all()
            for cid, cname, vis in cols:
                if accessible_collection_ids is None or cid in accessible_collection_ids:
                    collections.append((cid, cname, vis))

        return {
            "channels": [str(ch) for ch in channels_rows if ch],
            "ticket_categories": [str(cat) for cat in categories_rows if cat],
            "tags": tags,
            "sla_policies": sla_policies,
            "collections": collections,
        }

    # ------------------------------------------------------------------
    # Conversations & Performance
    # ------------------------------------------------------------------

    async def get_conversation_period_summary(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
    ) -> dict[str, Any]:
        base = _conv_filters(
            organization_id=organization_id,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        lifetime_total = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                Conversation.organization_id == organization_id
            )
        )
        created_in_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.created_at >= start_at,
                Conversation.created_at < end_at,
            )
        )
        resolved_in_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at < end_at,
            )
        )
        closed_in_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.closed_at.is_not(None),
                Conversation.closed_at >= start_at,
                Conversation.closed_at < end_at,
            )
        )
        ai_resolved = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at < end_at,
                Conversation.resolution_type == "ai_verified",
                Conversation.human_participated.is_(False),
            )
        )
        human_resolved = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.resolved_at.is_not(None),
                Conversation.resolved_at >= start_at,
                Conversation.resolved_at < end_at,
                or_(
                    Conversation.human_participated.is_(True),
                    Conversation.resolution_type != "ai_verified",
                ),
            )
        )
        escalated_in_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.is_escalated.is_(True),
                Conversation.escalated_at.is_not(None),
                Conversation.escalated_at >= start_at,
                Conversation.escalated_at < end_at,
            )
        )
        reopened_in_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.reopened_at.is_not(None),
                Conversation.reopened_at >= start_at,
                Conversation.reopened_at < end_at,
            )
        )
        reopen_events_total = await self._scalar_count(
            select(func.coalesce(func.sum(Conversation.reopen_count), 0)).where(
                *base,
                Conversation.reopened_at.is_not(None),
                Conversation.reopened_at >= start_at,
                Conversation.reopened_at < end_at,
            )
        )
        reopened_without_counter = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.reopened_at.is_not(None),
                Conversation.reopened_at >= start_at,
                Conversation.reopened_at < end_at,
                Conversation.reopen_count == 0,
            )
        )

        open_current = await self._scalar_count(
            select(func.count(Conversation.id)).where(*base, Conversation.status == "open")
        )
        pending_current = await self._scalar_count(
            select(func.count(Conversation.id)).where(*base, Conversation.status == "pending")
        )
        unassigned_active = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.status.in_(("open", "pending")),
                Conversation.assigned_user_id.is_(None),
            )
        )
        ai_participated_created = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.created_at >= start_at,
                Conversation.created_at < end_at,
                Conversation.ai_participated.is_(True),
            )
        )
        human_participated_created = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                *base,
                Conversation.created_at >= start_at,
                Conversation.created_at < end_at,
                Conversation.human_participated.is_(True),
            )
        )

        # Groupings within created period
        ch_rows = (
            await self.session.execute(
                select(Conversation.channel, func.count(Conversation.id))
                .where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at < end_at,
                )
                .group_by(Conversation.channel)
            )
        ).all()
        st_rows = (
            await self.session.execute(
                select(Conversation.status, func.count(Conversation.id))
                .where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at < end_at,
                )
                .group_by(Conversation.status)
            )
        ).all()
        pr_rows = (
            await self.session.execute(
                select(Conversation.priority, func.count(Conversation.id))
                .where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at < end_at,
                )
                .group_by(Conversation.priority)
            )
        ).all()
        tag_rows = (
            await self.session.execute(
                select(ConversationTag.name, func.count(func.distinct(Conversation.id)))
                .select_from(ConversationTagLink)
                .join(
                    ConversationTag,
                    ConversationTag.id == ConversationTagLink.tag_id,
                )
                .join(
                    Conversation,
                    Conversation.id == ConversationTagLink.conversation_id,
                )
                .where(
                    *base,
                    Conversation.created_at >= start_at,
                    Conversation.created_at < end_at,
                )
                .group_by(ConversationTag.name)
                .order_by(func.count(func.distinct(Conversation.id)).desc())
                .limit(12)
            )
        ).all()

        return {
            "lifetime_total": lifetime_total,
            "created_in_period": created_in_period,
            "resolved_in_period": resolved_in_period,
            "closed_in_period": closed_in_period,
            "ai_resolved": ai_resolved,
            "human_resolved": human_resolved,
            "escalated_in_period": escalated_in_period,
            "reopened_in_period": reopened_in_period,
            "reopen_events_total": reopen_events_total,
            "reopened_without_counter": reopened_without_counter,
            "open_current": open_current,
            "pending_current": pending_current,
            "unassigned_active": unassigned_active,
            "ai_participated_created": ai_participated_created,
            "human_participated_created": human_participated_created,
            "by_channel": {str(k): int(v) for k, v in ch_rows},
            "by_status": {str(k): int(v) for k, v in st_rows},
            "by_priority": {str(k): int(v) for k, v in pr_rows},
            "by_tag": [(str(k), int(v)) for k, v in tag_rows],
        }

    async def list_conversation_timestamps_for_series(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
    ) -> dict[str, list[datetime]]:
        base = _conv_filters(
            organization_id=organization_id,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        created = list(
            (
                await self.session.scalars(
                    select(Conversation.created_at).where(
                        *base,
                        Conversation.created_at >= start_at,
                        Conversation.created_at < end_at,
                    )
                )
            ).all()
        )
        resolved = [
            dt
            for dt in (
                await self.session.scalars(
                    select(Conversation.resolved_at).where(
                        *base,
                        Conversation.resolved_at.is_not(None),
                        Conversation.resolved_at >= start_at,
                        Conversation.resolved_at < end_at,
                    )
                )
            ).all()
            if dt is not None
        ]
        reopened = [
            dt
            for dt in (
                await self.session.scalars(
                    select(Conversation.reopened_at).where(
                        *base,
                        Conversation.reopened_at.is_not(None),
                        Conversation.reopened_at >= start_at,
                        Conversation.reopened_at < end_at,
                    )
                )
            ).all()
            if dt is not None
        ]
        escalated = [
            dt
            for dt in (
                await self.session.scalars(
                    select(Conversation.escalated_at).where(
                        *base,
                        Conversation.is_escalated.is_(True),
                        Conversation.escalated_at.is_not(None),
                        Conversation.escalated_at >= start_at,
                        Conversation.escalated_at < end_at,
                    )
                )
            ).all()
            if dt is not None
        ]
        return {
            "created": created,
            "resolved": resolved,
            "reopened": reopened,
            "escalated": escalated,
        }

    async def get_conversation_latency_samples(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
    ) -> dict[str, Any]:
        base = _conv_filters(
            organization_id=organization_id,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        human_resp_rows = list(
            (
                await self.session.execute(
                    select(
                        Conversation.first_customer_message_at,
                        Conversation.first_human_response_at,
                    ).where(
                        *base,
                        Conversation.first_customer_message_at.is_not(None),
                        Conversation.first_human_response_at.is_not(None),
                        Conversation.first_human_response_at >= start_at,
                        Conversation.first_human_response_at < end_at,
                    )
                )
            ).all()
        )
        ai_first_subq = (
            select(
                ConversationMessage.conversation_id.label("conv_id"),
                func.min(ConversationMessage.created_at).label("first_ai_at"),
            )
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.sender_type == "ai",
                ConversationMessage.visibility == "public",
            )
            .group_by(ConversationMessage.conversation_id)
            .subquery()
        )
        ai_resp_rows = list(
            (
                await self.session.execute(
                    select(
                        Conversation.first_customer_message_at,
                        ai_first_subq.c.first_ai_at,
                    )
                    .join(
                        ai_first_subq,
                        ai_first_subq.c.conv_id == Conversation.id,
                    )
                    .where(
                        *base,
                        Conversation.first_customer_message_at.is_not(None),
                        ai_first_subq.c.first_ai_at >= start_at,
                        ai_first_subq.c.first_ai_at < end_at,
                    )
                )
            ).all()
        )
        resolution_rows = list(
            (
                await self.session.execute(
                    select(
                        Conversation.created_at,
                        Conversation.resolved_at,
                    ).where(
                        *base,
                        Conversation.resolved_at.is_not(None),
                        Conversation.resolved_at >= start_at,
                        Conversation.resolved_at < end_at,
                    )
                )
            ).all()
        )
        backlog_created_rows = list(
            (
                await self.session.scalars(
                    select(Conversation.created_at).where(
                        *base,
                        Conversation.status.in_(("open", "pending")),
                    )
                )
            ).all()
        )
        return {
            "human_response_pairs": human_resp_rows,
            "ai_response_pairs": ai_resp_rows,
            "resolution_pairs": resolution_rows,
            "backlog_created_ats": backlog_created_rows,
        }

    # ------------------------------------------------------------------
    # SLA & Escalations
    # ------------------------------------------------------------------

    async def get_sla_period_data(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        priority: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        sla_policy_id: UUID | None = None,
    ) -> dict[str, Any]:
        t_conds = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
            category=category,
            agent_user_id=None,
        )
        s_conds: list[Any] = [SlaExecutionRecord.organization_id == organization_id]
        if sla_policy_id is not None:
            s_conds.append(SlaExecutionRecord.policy_id == sla_policy_id)

        lifetime_clocks = await self._scalar_count(
            select(func.count(SlaExecutionRecord.id)).where(
                SlaExecutionRecord.organization_id == organization_id
            )
        )

        # Clocks whose evaluation settled or breached within window, or active warning now
        stmt = (
            select(
                SlaExecutionRecord.id,
                SlaExecutionRecord.clock_type,
                SlaExecutionRecord.policy_id,
                SlaExecutionRecord.policy_name,
                SlaExecutionRecord.state,
                SlaExecutionRecord.started_at,
                SlaExecutionRecord.completed_at,
                SlaExecutionRecord.breached_at,
                SlaExecutionRecord.warning_triggered_at,
                Ticket.priority,
                Ticket.assigned_user_id,
                Ticket.id,
            )
            .select_from(SlaExecutionRecord)
            .join(Ticket, Ticket.id == SlaExecutionRecord.ticket_id)
            .where(*t_conds, *s_conds)
        )
        rows = (await self.session.execute(stmt)).all()

        ticket_history_rows = list(
            (
                await self.session.execute(
                    select(
                        TicketAssignmentHistory.ticket_id,
                        TicketAssignmentHistory.created_at,
                        TicketAssignmentHistory.previous_assigned_user_id,
                        TicketAssignmentHistory.new_assigned_user_id,
                    )
                    .where(TicketAssignmentHistory.organization_id == organization_id)
                    .order_by(TicketAssignmentHistory.created_at.asc())
                )
            ).all()
        )

        esc_t_conds = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
            category=category,
            agent_user_id=agent_user_id,
        )
        esc_stmt = (
            select(
                EscalationExecution.id,
                EscalationExecution.status,
                EscalationExecution.executed_at,
                EscalationExecution.created_at,
            )
            .select_from(EscalationExecution)
            .join(Ticket, Ticket.id == EscalationExecution.ticket_id)
            .join(
                SlaExecutionRecord,
                SlaExecutionRecord.id == EscalationExecution.sla_execution_id,
            )
            .where(
                *esc_t_conds,
                EscalationExecution.organization_id == organization_id,
                EscalationExecution.created_at >= start_at,
                EscalationExecution.created_at < end_at,
                *(
                    [SlaExecutionRecord.policy_id == sla_policy_id]
                    if sla_policy_id is not None
                    else []
                ),
            )
        )
        esc_rows = (await self.session.execute(esc_stmt)).all()

        return {
            "lifetime_clocks": lifetime_clocks,
            "clock_rows": rows,
            "ticket_history_rows": ticket_history_rows,
            "escalation_rows": esc_rows,
        }

    # ------------------------------------------------------------------
    # Agents Performance
    # ------------------------------------------------------------------

    async def get_agent_performance_raw(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        channel: str | None = None,
        priority: str | None = None,
    ) -> dict[str, Any]:
        c_conds = _conv_filters(
            organization_id=organization_id,
            channel=channel,
            priority=priority,
        )
        t_conds = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
        )
        conv_rows = (
            await self.session.execute(
                select(
                    Conversation.id,
                    Conversation.assigned_user_id,
                    Conversation.resolved_by_user_id,
                    Conversation.status,
                    Conversation.created_at,
                    Conversation.resolved_at,
                    Conversation.first_customer_message_at,
                    Conversation.first_human_response_at,
                    Conversation.last_message_at,
                ).where(*c_conds)
            )
        ).all()

        conv_history_rows = list(
            (
                await self.session.execute(
                    select(
                        ConversationAssignmentHistory.conversation_id,
                        ConversationAssignmentHistory.created_at,
                        ConversationAssignmentHistory.previous_assigned_user_id,
                        ConversationAssignmentHistory.new_assigned_user_id,
                    )
                    .where(ConversationAssignmentHistory.organization_id == organization_id)
                    .order_by(ConversationAssignmentHistory.created_at.asc())
                )
            ).all()
        )

        agent_public_msgs = list(
            (
                await self.session.execute(
                    select(
                        ConversationMessage.conversation_id,
                        ConversationMessage.sender_user_id,
                        ConversationMessage.created_at,
                    )
                    .where(
                        ConversationMessage.organization_id == organization_id,
                        ConversationMessage.sender_type == "agent",
                        ConversationMessage.visibility == "public",
                        ConversationMessage.sender_user_id.is_not(None),
                    )
                    .order_by(ConversationMessage.created_at.asc())
                )
            ).all()
        )

        ticket_rows = (
            await self.session.execute(
                select(
                    Ticket.id,
                    Ticket.assigned_user_id,
                    Ticket.resolved_by_user_id,
                    Ticket.status,
                    Ticket.created_at,
                    Ticket.resolved_at,
                ).where(*t_conds)
            )
        ).all()

        ticket_history_rows = list(
            (
                await self.session.execute(
                    select(
                        TicketAssignmentHistory.ticket_id,
                        TicketAssignmentHistory.created_at,
                        TicketAssignmentHistory.previous_assigned_user_id,
                        TicketAssignmentHistory.new_assigned_user_id,
                    )
                    .where(TicketAssignmentHistory.organization_id == organization_id)
                    .order_by(TicketAssignmentHistory.created_at.asc())
                )
            ).all()
        )

        sla_rows = (
            await self.session.execute(
                select(
                    Ticket.id,
                    Ticket.assigned_user_id,
                    SlaExecutionRecord.state,
                    SlaExecutionRecord.completed_at,
                    SlaExecutionRecord.breached_at,
                )
                .select_from(SlaExecutionRecord)
                .join(Ticket, Ticket.id == SlaExecutionRecord.ticket_id)
                .where(*t_conds, SlaExecutionRecord.organization_id == organization_id)
            )
        ).all()

        return {
            "conv_rows": conv_rows,
            "conv_history_rows": conv_history_rows,
            "agent_public_msgs": agent_public_msgs,
            "ticket_rows": ticket_rows,
            "ticket_history_rows": ticket_history_rows,
            "sla_rows": sla_rows,
        }

    # ------------------------------------------------------------------
    # Tickets
    # ------------------------------------------------------------------

    async def get_ticket_period_data(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        priority: str | None = None,
        status: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
    ) -> dict[str, Any]:
        base = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
            status=status,
            category=category,
            agent_user_id=agent_user_id,
        )
        lifetime_total = await self._scalar_count(
            select(func.count(Ticket.id)).where(
                Ticket.organization_id == organization_id,
                Ticket.archived_at.is_(None),
            )
        )
        rows = (
            await self.session.execute(
                select(
                    Ticket.id,
                    Ticket.status,
                    Ticket.priority,
                    Ticket.category,
                    Ticket.source,
                    Ticket.assigned_user_id,
                    Ticket.created_at,
                    Ticket.resolved_at,
                    Ticket.closed_at,
                    Ticket.reopened_at,
                ).where(*base)
            )
        ).all()

        breached_ticket_ids = set(
            (
                await self.session.scalars(
                    select(SlaExecutionRecord.ticket_id)
                    .join(Ticket, Ticket.id == SlaExecutionRecord.ticket_id)
                    .where(
                        *base,
                        SlaExecutionRecord.organization_id == organization_id,
                        SlaExecutionRecord.breached_at.is_not(None),
                        SlaExecutionRecord.breached_at >= start_at,
                        SlaExecutionRecord.breached_at < end_at,
                    )
                )
            ).all()
        )
        return {
            "lifetime_total": lifetime_total,
            "ticket_rows": rows,
            "breached_ticket_ids": breached_ticket_ids,
        }

    # ------------------------------------------------------------------
    # AI Performance & Adoption
    # ------------------------------------------------------------------

    async def get_ai_period_data(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        ai_context: str | None = None,
    ) -> dict[str, Any]:
        lifetime_events = await self._scalar_count(
            select(func.count(AIExecutionEvent.id)).where(
                AIExecutionEvent.organization_id == organization_id
            )
        )
        event_conds: list[Any] = [
            AIExecutionEvent.organization_id == organization_id,
            AIExecutionEvent.created_at >= start_at,
            AIExecutionEvent.created_at < end_at,
        ]
        if ai_context:
            event_conds.append(AIExecutionEvent.source_context == ai_context)

        event_rows = (
            await self.session.execute(
                select(
                    AIExecutionEvent.source_context,
                    AIExecutionEvent.status,
                    AIExecutionEvent.retrieval_status,
                    AIExecutionEvent.latency_ms,
                    AIExecutionEvent.escalated,
                    AIExecutionEvent.refused_due_to_insufficient_evidence,
                    AIExecutionEvent.error_code,
                    AIExecutionEvent.created_at,
                ).where(*event_conds)
            )
        ).all()

        draft_conds: list[Any] = [
            ConversationAIDraft.organization_id == organization_id,
            ConversationAIDraft.created_at >= start_at,
            ConversationAIDraft.created_at < end_at,
        ]
        if ai_context and ai_context != "inbox_ai_suggest":
            draft_rows: list[Any] = []
        else:
            draft_rows = list(
                (
                    await self.session.execute(
                        select(
                            ConversationAIDraft.status,
                            ConversationAIDraft.edited_before_send,
                            ConversationAIDraft.feedback,
                            ConversationAIDraft.latency_ms,
                            ConversationAIDraft.error_code,
                            ConversationAIDraft.inserted_at,
                            ConversationAIDraft.sent_at,
                            ConversationAIDraft.created_at,
                        ).where(*draft_conds)
                    )
                ).all()
            )
        return {
            "lifetime_events": lifetime_events,
            "event_rows": event_rows,
            "draft_rows": draft_rows,
        }

    # ------------------------------------------------------------------
    # Knowledge Base & Retrieval Health (ACL Filtered)
    # ------------------------------------------------------------------

    async def get_knowledge_analytics_data(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        accessible_collection_ids: set[UUID] | None,
        all_collection_rows: list[KnowledgeCollection],
        filter_collection_id: UUID | None = None,
    ) -> dict[str, Any]:
        inaccessible_col_ids = (
            {col.id for col in all_collection_rows if col.id not in accessible_collection_ids}
            if accessible_collection_ids is not None
            else set()
        )
        permitted_cols = [
            col
            for col in all_collection_rows
            if not col.is_archived
            and (accessible_collection_ids is None or col.id in accessible_collection_ids)
            and (filter_collection_id is None or col.id == filter_collection_id)
        ]

        def _scope_collection(col_attr: Any) -> list[Any]:
            conds: list[Any] = []
            if filter_collection_id is not None:
                conds.append(col_attr == filter_collection_id)
            elif inaccessible_col_ids:
                conds.append(or_(col_attr.is_(None), col_attr.notin_(inaccessible_col_ids)))
            return conds

        src_conds = [
            KnowledgeSource.organization_id == organization_id,
            KnowledgeSource.archived_at.is_(None),
            *_scope_collection(KnowledgeSource.collection_id),
        ]
        source_rows = (
            await self.session.execute(
                select(
                    KnowledgeSource.id,
                    KnowledgeSource.collection_id,
                    KnowledgeSource.source_type,
                    KnowledgeSource.status,
                ).where(*src_conds)
            )
        ).all()

        doc_conds = [
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeDocument.is_current.is_(True),
            KnowledgeDocument.deleted_at.is_(None),
            KnowledgeDocument.archived_at.is_(None),
            *_scope_collection(KnowledgeDocument.collection_id),
        ]
        doc_rows = (
            await self.session.execute(
                select(
                    KnowledgeDocument.id,
                    KnowledgeDocument.collection_id,
                    KnowledgeDocument.processing_state,
                    KnowledgeDocument.indexing_state,
                    KnowledgeDocument.chunk_count,
                ).where(*doc_conds)
            )
        ).all()

        chunk_conds = [
            KnowledgeChunk.organization_id == organization_id,
            KnowledgeChunk.is_active.is_(True),
            KnowledgeChunk.indexing_state == "indexed",
            *_scope_collection(KnowledgeChunk.collection_id),
        ]
        indexed_chunks_count = await self._scalar_count(
            select(func.count(KnowledgeChunk.id)).where(*chunk_conds)
        )

        permitted_src_ids = {r[0] for r in source_rows}
        job_conds: list[Any] = [
            KnowledgeIngestionJob.organization_id == organization_id,
            KnowledgeIngestionJob.created_at >= start_at,
            KnowledgeIngestionJob.created_at < end_at,
        ]
        if filter_collection_id is not None or inaccessible_col_ids:
            if not permitted_src_ids:
                job_failed_count = 0
                job_total_count = 0
            else:
                job_conds.append(KnowledgeIngestionJob.source_id.in_(permitted_src_ids))
                job_total_count = await self._scalar_count(
                    select(func.count(KnowledgeIngestionJob.id)).where(*job_conds)
                )
                job_failed_count = await self._scalar_count(
                    select(func.count(KnowledgeIngestionJob.id)).where(
                        *job_conds,
                        KnowledgeIngestionJob.status == "failed",
                    )
                )
        else:
            job_total_count = await self._scalar_count(
                select(func.count(KnowledgeIngestionJob.id)).where(*job_conds)
            )
            job_failed_count = await self._scalar_count(
                select(func.count(KnowledgeIngestionJob.id)).where(
                    *job_conds,
                    KnowledgeIngestionJob.status == "failed",
                )
            )

        log_conds: list[Any] = [
            KnowledgeRetrievalLog.organization_id == organization_id,
            KnowledgeRetrievalLog.created_at >= start_at,
            KnowledgeRetrievalLog.created_at < end_at,
        ]
        if filter_collection_id is not None:
            log_conds.append(KnowledgeRetrievalLog.collection_id == filter_collection_id)
        elif inaccessible_col_ids:
            restricted_srcs = select(KnowledgeSource.id).where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.collection_id.in_(inaccessible_col_ids),
            )
            restricted_docs = select(KnowledgeDocument.id).where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.collection_id.in_(inaccessible_col_ids),
            )
            log_conds.append(
                or_(
                    KnowledgeRetrievalLog.collection_id.is_(None),
                    KnowledgeRetrievalLog.collection_id.notin_(inaccessible_col_ids),
                )
            )
            log_conds.append(
                or_(
                    KnowledgeRetrievalLog.source_id.is_(None),
                    KnowledgeRetrievalLog.source_id.notin_(restricted_srcs),
                )
            )
            log_conds.append(
                or_(
                    KnowledgeRetrievalLog.document_id.is_(None),
                    KnowledgeRetrievalLog.document_id.notin_(restricted_docs),
                )
            )

        retrieval_rows = (
            await self.session.execute(
                select(
                    KnowledgeRetrievalLog.query_text,
                    KnowledgeRetrievalLog.collection_id,
                    KnowledgeRetrievalLog.insufficient_evidence,
                    KnowledgeRetrievalLog.retrieval_status,
                    KnowledgeRetrievalLog.result_count,
                    KnowledgeRetrievalLog.latency_ms,
                    KnowledgeRetrievalLog.created_at,
                )
                .where(*log_conds)
                .order_by(KnowledgeRetrievalLog.created_at.desc())
            )
        ).all()

        return {
            "permitted_collections": permitted_cols,
            "restricted_excluded_count": len(inaccessible_col_ids),
            "source_rows": source_rows,
            "doc_rows": doc_rows,
            "indexed_chunks_count": indexed_chunks_count,
            "job_total_count": job_total_count,
            "job_failed_count": job_failed_count,
            "retrieval_rows": retrieval_rows,
        }

    # ------------------------------------------------------------------
    # CSV Export Queries (Bounded, Metadata Only, No Private Notes/Secrets)
    # ------------------------------------------------------------------

    async def list_export_conversations(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
        limit: int = 5000,
    ) -> list[tuple[Any, ...]]:
        base = _conv_filters(
            organization_id=organization_id,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        stmt = (
            select(
                Conversation.reference_code,
                Conversation.channel,
                Conversation.status,
                Conversation.priority,
                Conversation.assigned_user_id,
                Customer.display_name,
                Conversation.ai_participated,
                Conversation.human_participated,
                Conversation.is_escalated,
                Conversation.resolution_type,
                Conversation.reopen_count,
                Conversation.first_customer_message_at,
                Conversation.first_human_response_at,
                Conversation.resolved_at,
                Conversation.created_at,
            )
            .select_from(Conversation)
            .outerjoin(Customer, Customer.id == Conversation.customer_id)
            .where(
                *base,
                Conversation.created_at >= start_at,
                Conversation.created_at < end_at,
            )
            .order_by(Conversation.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).all())

    async def list_export_tickets(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        priority: str | None = None,
        status: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        limit: int = 5000,
    ) -> list[tuple[Any, ...]]:
        base = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
            status=status,
            category=category,
            agent_user_id=agent_user_id,
        )
        stmt = (
            select(
                Ticket.reference_code,
                Ticket.subject,
                Ticket.status,
                Ticket.priority,
                Ticket.category,
                Ticket.source,
                Ticket.assigned_user_id,
                Ticket.reopen_count,
                Ticket.first_response_at,
                Ticket.resolved_at,
                Ticket.closed_at,
                Ticket.created_at,
            )
            .where(
                *base,
                Ticket.created_at >= start_at,
                Ticket.created_at < end_at,
            )
            .order_by(Ticket.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).all())

    async def list_export_sla(
        self,
        organization_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        priority: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        sla_policy_id: UUID | None = None,
        limit: int = 5000,
    ) -> list[tuple[Any, ...]]:
        t_conds = _ticket_filters(
            organization_id=organization_id,
            priority=priority,
            category=category,
            agent_user_id=agent_user_id,
        )
        s_conds: list[Any] = [
            SlaExecutionRecord.organization_id == organization_id,
            SlaExecutionRecord.started_at >= start_at,
            SlaExecutionRecord.started_at < end_at,
        ]
        if sla_policy_id is not None:
            s_conds.append(SlaExecutionRecord.policy_id == sla_policy_id)

        stmt = (
            select(
                Ticket.reference_code,
                Ticket.priority,
                Ticket.assigned_user_id,
                SlaExecutionRecord.policy_name,
                SlaExecutionRecord.clock_type,
                SlaExecutionRecord.cycle_number,
                SlaExecutionRecord.state,
                SlaExecutionRecord.target_minutes,
                SlaExecutionRecord.started_at,
                SlaExecutionRecord.calculated_due_at,
                SlaExecutionRecord.completed_at,
                SlaExecutionRecord.breached_at,
            )
            .select_from(SlaExecutionRecord)
            .join(Ticket, Ticket.id == SlaExecutionRecord.ticket_id)
            .where(*t_conds, *s_conds)
            .order_by(SlaExecutionRecord.started_at.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).all())

    # ------------------------------------------------------------------
    # Isolated Cross-Tenant Platform Telemetry
    # ------------------------------------------------------------------

    async def get_platform_aggregates(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
    ) -> dict[str, int]:
        total_orgs = await self._scalar_count(select(func.count(Organization.id)))
        active_orgs = await self._scalar_count(
            select(func.count(Organization.id)).where(Organization.status == "active")
        )
        convs_period = await self._scalar_count(
            select(func.count(Conversation.id)).where(
                Conversation.created_at >= start_at,
                Conversation.created_at < end_at,
            )
        )
        tickets_period = await self._scalar_count(
            select(func.count(Ticket.id)).where(
                Ticket.archived_at.is_(None),
                Ticket.created_at >= start_at,
                Ticket.created_at < end_at,
            )
        )
        sla_breaches_period = await self._scalar_count(
            select(func.count(SlaExecutionRecord.id)).where(
                SlaExecutionRecord.breached_at.is_not(None),
                SlaExecutionRecord.breached_at >= start_at,
                SlaExecutionRecord.breached_at < end_at,
            )
        )
        ai_exec_period = await self._scalar_count(
            select(func.count(AIExecutionEvent.id)).where(
                AIExecutionEvent.created_at >= start_at,
                AIExecutionEvent.created_at < end_at,
            )
        )
        ai_failed_period = await self._scalar_count(
            select(func.count(AIExecutionEvent.id)).where(
                AIExecutionEvent.created_at >= start_at,
                AIExecutionEvent.created_at < end_at,
                AIExecutionEvent.status == "failed",
            )
        )
        docs_total = await self._scalar_count(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.is_current.is_(True),
                KnowledgeDocument.deleted_at.is_(None),
            )
        )
        ingestion_failed = await self._scalar_count(
            select(func.count(KnowledgeIngestionJob.id)).where(
                KnowledgeIngestionJob.created_at >= start_at,
                KnowledgeIngestionJob.created_at < end_at,
                KnowledgeIngestionJob.status == "failed",
            )
        )
        return {
            "total_organizations": total_orgs,
            "active_organizations": active_orgs,
            "total_conversations_in_period": convs_period,
            "total_tickets_in_period": tickets_period,
            "total_sla_breaches_in_period": sla_breaches_period,
            "total_ai_executions_in_period": ai_exec_period,
            "ai_failed_in_period": ai_failed_period,
            "knowledge_documents_total": docs_total,
            "knowledge_ingestion_failed_in_period": ingestion_failed,
        }
