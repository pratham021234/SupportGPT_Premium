"""Tenant-isolated SQLAlchemy repository for Tickets, Comments, SLAs, Calendars & Escalations."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.inbox import Conversation, Customer, CustomerActivityEvent
from app.models.role import Role
from app.models.tickets import (
    BusinessHoursCalendar,
    CalendarHoliday,
    EscalationExecution,
    EscalationRule,
    SlaExecutionRecord,
    SlaPolicy,
    Ticket,
    TicketAssignmentHistory,
    TicketComment,
    TicketConversationLink,
    TicketEvent,
    TicketSequence,
)
from app.models.user import User


class TicketRepository:
    """Single-tenant repository eliminating N+1 queries across Ticket & SLA operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Atomic Sequence Allocation & Actor Resolution
    # ------------------------------------------------------------------

    async def next_ticket_sequence(self, organization_id: UUID) -> tuple[int, str]:
        """Atomically allocate tenant-specific `TKT-000001` counters safely under concurrency."""
        stmt = (
            update(TicketSequence)
            .where(TicketSequence.organization_id == organization_id)
            .values(next_number=TicketSequence.next_number + 1)
            .returning(TicketSequence.next_number)
        )
        new_next = await self.session.scalar(stmt)
        if new_next is None:
            try:
                async with self.session.begin_nested():
                    self.session.add(TicketSequence(organization_id=organization_id, next_number=1))
                    await self.session.flush()
            except IntegrityError:
                pass
            new_next = await self.session.scalar(stmt)
            if new_next is None:  # pragma: no cover
                raise RuntimeError("Failed to initialize organization ticket sequence counter.")

        num = new_next - 1
        return num, f"TKT-{num:06d}"

    async def next_comment_sequence(self, ticket_id: UUID) -> int:
        max_seq = await self.session.scalar(
            select(func.coalesce(func.max(TicketComment.comment_sequence), 0)).where(
                TicketComment.ticket_id == ticket_id
            )
        )
        return int(max_seq or 0) + 1

    async def resolve_users_map(self, user_ids: set[UUID]) -> dict[UUID, User]:
        if not user_ids:
            return {}
        rows = list(
            (await self.session.scalars(select(User).where(User.id.in_(list(user_ids))))).all()
        )
        return {u.id: u for u in rows}

    async def resolve_roles_map(self, role_ids: set[UUID]) -> dict[UUID, Role]:
        if not role_ids:
            return {}
        rows = list(
            (await self.session.scalars(select(Role).where(Role.id.in_(list(role_ids))))).all()
        )
        return {r.id: r for r in rows}

    async def resolve_customers_map(
        self, organization_id: UUID, customer_ids: set[UUID]
    ) -> dict[UUID, Customer]:
        if not customer_ids:
            return {}
        rows = list(
            (
                await self.session.scalars(
                    select(Customer).where(
                        Customer.organization_id == organization_id,
                        Customer.id.in_(list(customer_ids)),
                    )
                )
            ).all()
        )
        return {c.id: c for c in rows}

    # ------------------------------------------------------------------
    # Business Hours Calendars & Holidays
    # ------------------------------------------------------------------

    async def list_calendars(self, organization_id: UUID) -> list[BusinessHoursCalendar]:
        stmt = (
            select(BusinessHoursCalendar)
            .where(BusinessHoursCalendar.organization_id == organization_id)
            .options(selectinload(BusinessHoursCalendar.holidays))
            .order_by(BusinessHoursCalendar.is_default.desc(), BusinessHoursCalendar.name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_calendar_for_org(
        self, organization_id: UUID, calendar_id: UUID
    ) -> BusinessHoursCalendar | None:
        return await self.session.scalar(
            select(BusinessHoursCalendar)
            .where(
                BusinessHoursCalendar.organization_id == organization_id,
                BusinessHoursCalendar.id == calendar_id,
            )
            .options(selectinload(BusinessHoursCalendar.holidays))
            .limit(1)
        )

    async def get_default_calendar(self, organization_id: UUID) -> BusinessHoursCalendar | None:
        return await self.session.scalar(
            select(BusinessHoursCalendar)
            .where(
                BusinessHoursCalendar.organization_id == organization_id,
                BusinessHoursCalendar.is_active.is_(True),
            )
            .options(selectinload(BusinessHoursCalendar.holidays))
            .order_by(
                BusinessHoursCalendar.is_default.desc(), BusinessHoursCalendar.created_at.asc()
            )
            .limit(1)
        )

    async def clear_default_calendars(
        self, organization_id: UUID, *, exclude_id: UUID | None = None
    ) -> None:
        stmt = select(BusinessHoursCalendar).where(
            BusinessHoursCalendar.organization_id == organization_id,
            BusinessHoursCalendar.is_default.is_(True),
        )
        if exclude_id is not None:
            stmt = stmt.where(BusinessHoursCalendar.id != exclude_id)
        for cal in (await self.session.scalars(stmt)).all():
            cal.is_default = False

    async def get_holiday_for_org(
        self, organization_id: UUID, calendar_id: UUID, holiday_id: UUID
    ) -> CalendarHoliday | None:
        return await self.session.scalar(
            select(CalendarHoliday)
            .where(
                CalendarHoliday.organization_id == organization_id,
                CalendarHoliday.calendar_id == calendar_id,
                CalendarHoliday.id == holiday_id,
            )
            .limit(1)
        )

    # ------------------------------------------------------------------
    # SLA Policies & Execution Records
    # ------------------------------------------------------------------

    async def list_sla_policies(
        self, organization_id: UUID, *, active_only: bool = False
    ) -> list[SlaPolicy]:
        stmt = (
            select(SlaPolicy)
            .where(SlaPolicy.organization_id == organization_id)
            .options(selectinload(SlaPolicy.calendar).selectinload(BusinessHoursCalendar.holidays))
            .order_by(SlaPolicy.is_active.desc(), SlaPolicy.name.asc())
        )
        if active_only:
            stmt = stmt.where(SlaPolicy.is_active.is_(True))
        return list((await self.session.scalars(stmt)).all())

    async def get_sla_policy_for_org(
        self, organization_id: UUID, policy_id: UUID
    ) -> SlaPolicy | None:
        return await self.session.scalar(
            select(SlaPolicy)
            .where(SlaPolicy.organization_id == organization_id, SlaPolicy.id == policy_id)
            .options(selectinload(SlaPolicy.calendar).selectinload(BusinessHoursCalendar.holidays))
            .limit(1)
        )

    async def list_sla_executions(
        self,
        organization_id: UUID,
        *,
        ticket_id: UUID | None = None,
        state: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[SlaExecutionRecord], int]:
        filters = [SlaExecutionRecord.organization_id == organization_id]
        if ticket_id is not None:
            filters.append(SlaExecutionRecord.ticket_id == ticket_id)
        if state:
            filters.append(SlaExecutionRecord.state == state)

        total = int(
            (await self.session.scalar(select(func.count(SlaExecutionRecord.id)).where(*filters)))
            or 0
        )
        stmt = (
            select(SlaExecutionRecord)
            .where(*filters)
            .order_by(SlaExecutionRecord.calculated_due_at.asc())
            .offset(offset)
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all()), total

    async def get_ticket_sla_clocks(
        self, organization_id: UUID, ticket_ids: list[UUID]
    ) -> dict[UUID, list[SlaExecutionRecord]]:
        if not ticket_ids:
            return {}
        rows = list(
            (
                await self.session.scalars(
                    select(SlaExecutionRecord)
                    .where(
                        SlaExecutionRecord.organization_id == organization_id,
                        SlaExecutionRecord.ticket_id.in_(ticket_ids),
                    )
                    .order_by(
                        SlaExecutionRecord.cycle_number.desc(), SlaExecutionRecord.clock_type.asc()
                    )
                )
            ).all()
        )
        grouped: dict[UUID, list[SlaExecutionRecord]] = {tid: [] for tid in ticket_ids}
        for row in rows:
            grouped.setdefault(row.ticket_id, []).append(row)
        return grouped

    # ------------------------------------------------------------------
    # Tickets, Links, Comments, History & Events
    # ------------------------------------------------------------------

    async def find_ticket_by_idempotency(
        self, organization_id: UUID, idempotency_key: str
    ) -> Ticket | None:
        return await self.session.scalar(
            select(Ticket)
            .where(
                Ticket.organization_id == organization_id,
                Ticket.idempotency_key == idempotency_key,
                Ticket.archived_at.is_(None),
            )
            .limit(1)
        )

    async def get_ticket_for_org(self, organization_id: UUID, ticket_id: UUID) -> Ticket | None:
        return await self.session.scalar(
            select(Ticket)
            .where(
                Ticket.organization_id == organization_id,
                Ticket.id == ticket_id,
                Ticket.archived_at.is_(None),
            )
            .options(
                selectinload(Ticket.conversation_links),
                selectinload(Ticket.sla_executions),
            )
            .limit(1)
        )

    async def _build_ticket_filters(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        can_read_all: bool,
        queue: str,
        status_filter: str | None,
        priority_filter: str | None,
        category_filter: str | None,
        assignee_filter: str | None,
        customer_id_filter: UUID | None,
        source_filter: str | None,
        sla_state_filter: str | None,
        search: str | None,
    ) -> list[Any]:
        filters: list[Any] = [
            Ticket.organization_id == organization_id,
            Ticket.archived_at.is_(None),
        ]
        if not can_read_all:
            filters.append(Ticket.assigned_user_id == actor_user_id)

        if queue == "my_tickets":
            filters.append(Ticket.assigned_user_id == actor_user_id)
        elif queue == "unassigned":
            filters.append(Ticket.assigned_user_id.is_(None))
            filters.append(Ticket.status.notin_(("resolved", "closed")))
        elif queue == "open":
            filters.append(Ticket.status.in_(("new", "open")))
        elif queue == "pending":
            filters.append(Ticket.status.in_(("pending", "on_hold")))
        elif queue == "high_priority":
            filters.append(Ticket.priority.in_(("high", "urgent")))
            filters.append(Ticket.status.notin_(("resolved", "closed")))
        elif queue == "sla_at_risk":
            filters.append(
                exists(
                    select(SlaExecutionRecord.id).where(
                        SlaExecutionRecord.ticket_id == Ticket.id,
                        SlaExecutionRecord.state == "warning",
                    )
                )
            )
        elif queue == "sla_breached":
            filters.append(
                exists(
                    select(SlaExecutionRecord.id).where(
                        SlaExecutionRecord.ticket_id == Ticket.id,
                        SlaExecutionRecord.state == "breached",
                    )
                )
            )

        if status_filter:
            filters.append(Ticket.status == status_filter)
        if priority_filter:
            filters.append(Ticket.priority == priority_filter)
        if category_filter:
            filters.append(Ticket.category == category_filter)
        if source_filter:
            filters.append(Ticket.source == source_filter)
        if customer_id_filter is not None:
            filters.append(Ticket.customer_id == customer_id_filter)
        if assignee_filter == "unassigned":
            filters.append(Ticket.assigned_user_id.is_(None))
        elif assignee_filter:
            filters.append(Ticket.assigned_user_id == UUID(assignee_filter))

        if sla_state_filter:
            filters.append(
                exists(
                    select(SlaExecutionRecord.id).where(
                        SlaExecutionRecord.ticket_id == Ticket.id,
                        SlaExecutionRecord.state == sla_state_filter,
                    )
                )
            )

        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    Ticket.reference_code.ilike(pat),
                    Ticket.subject.ilike(pat),
                    Ticket.description.ilike(pat),
                    exists(
                        select(Customer.id).where(
                            Customer.id == Ticket.customer_id,
                            or_(Customer.display_name.ilike(pat), Customer.email.ilike(pat)),
                        )
                    ),
                )
            )
        return filters

    async def list_tickets(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        can_read_all: bool,
        queue: str = "all",
        status_filter: str | None = None,
        priority_filter: str | None = None,
        category_filter: str | None = None,
        assignee_filter: str | None = None,
        customer_id_filter: UUID | None = None,
        source_filter: str | None = None,
        sla_state_filter: str | None = None,
        search: str | None = None,
        sort_by: str = "updated_desc",
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[Ticket], int]:
        filters = await self._build_ticket_filters(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            can_read_all=can_read_all,
            queue=queue,
            status_filter=status_filter,
            priority_filter=priority_filter,
            category_filter=category_filter,
            assignee_filter=assignee_filter,
            customer_id_filter=customer_id_filter,
            source_filter=source_filter,
            sla_state_filter=sla_state_filter,
            search=search,
        )
        total = int((await self.session.scalar(select(func.count(Ticket.id)).where(*filters))) or 0)

        stmt = select(Ticket).where(*filters)
        if sort_by == "created_desc":
            stmt = stmt.order_by(Ticket.created_at.desc())
        elif sort_by == "created_asc":
            stmt = stmt.order_by(Ticket.created_at.asc())
        elif sort_by == "priority_desc":
            stmt = stmt.order_by(Ticket.updated_at.desc())
        else:
            stmt = stmt.order_by(Ticket.updated_at.desc(), Ticket.created_at.desc())

        rows = list((await self.session.scalars(stmt.offset(offset).limit(limit))).all())
        return rows, total

    async def get_ticket_queue_counts(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        can_read_all: bool,
    ) -> dict[str, int]:
        queues = (
            "all",
            "my_tickets",
            "unassigned",
            "open",
            "pending",
            "high_priority",
            "sla_at_risk",
            "sla_breached",
        )
        counts: dict[str, int] = {}
        for q in queues:
            if q == "unassigned" and not can_read_all:
                continue
            filters = await self._build_ticket_filters(
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                can_read_all=can_read_all,
                queue=q,
                status_filter=None,
                priority_filter=None,
                category_filter=None,
                assignee_filter=None,
                customer_id_filter=None,
                source_filter=None,
                sla_state_filter=None,
                search=None,
            )
            counts[q] = int(
                (await self.session.scalar(select(func.count(Ticket.id)).where(*filters))) or 0
            )
        return counts

    async def list_distinct_categories(self, organization_id: UUID) -> list[str]:
        stmt = (
            select(Ticket.category)
            .where(
                Ticket.organization_id == organization_id,
                Ticket.category.is_not(None),
                Ticket.archived_at.is_(None),
            )
            .distinct()
            .order_by(Ticket.category.asc())
        )
        return [c for c in (await self.session.scalars(stmt)).all() if c]

    async def list_linked_conversations(
        self, organization_id: UUID, ticket_id: UUID
    ) -> list[tuple[TicketConversationLink, Conversation]]:
        stmt = (
            select(TicketConversationLink, Conversation)
            .join(Conversation, Conversation.id == TicketConversationLink.conversation_id)
            .where(
                TicketConversationLink.organization_id == organization_id,
                TicketConversationLink.ticket_id == ticket_id,
            )
            .order_by(TicketConversationLink.created_at.asc())
        )
        return [(row[0], row[1]) for row in (await self.session.execute(stmt)).all()]

    async def list_tickets_for_conversation(
        self,
        organization_id: UUID,
        conversation_id: UUID,
        *,
        actor_user_id: UUID,
        can_read_all: bool,
    ) -> list[Ticket]:
        filters: list[Any] = [
            TicketConversationLink.organization_id == organization_id,
            TicketConversationLink.conversation_id == conversation_id,
            Ticket.archived_at.is_(None),
        ]
        if not can_read_all:
            filters.append(Ticket.assigned_user_id == actor_user_id)
        stmt = (
            select(Ticket)
            .join(TicketConversationLink, TicketConversationLink.ticket_id == Ticket.id)
            .where(*filters)
            .options(selectinload(Ticket.sla_executions))
            .order_by(Ticket.created_at.desc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def find_comment_by_idempotency(
        self, organization_id: UUID, ticket_id: UUID, idempotency_key: str
    ) -> TicketComment | None:
        return await self.session.scalar(
            select(TicketComment)
            .where(
                TicketComment.organization_id == organization_id,
                TicketComment.ticket_id == ticket_id,
                TicketComment.idempotency_key == idempotency_key,
            )
            .limit(1)
        )

    async def list_comments(
        self,
        organization_id: UUID,
        ticket_id: UUID,
        *,
        include_internal: bool,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TicketComment], int]:
        filters: list[Any] = [
            TicketComment.organization_id == organization_id,
            TicketComment.ticket_id == ticket_id,
        ]
        if not include_internal:
            filters.append(TicketComment.visibility == "public")

        total = int(
            (await self.session.scalar(select(func.count(TicketComment.id)).where(*filters))) or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(TicketComment)
                    .where(*filters)
                    .order_by(TicketComment.comment_sequence.asc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
        )
        return rows, total

    async def list_assignment_history(
        self, organization_id: UUID, ticket_id: UUID
    ) -> list[TicketAssignmentHistory]:
        return list(
            (
                await self.session.scalars(
                    select(TicketAssignmentHistory)
                    .where(
                        TicketAssignmentHistory.organization_id == organization_id,
                        TicketAssignmentHistory.ticket_id == ticket_id,
                    )
                    .order_by(TicketAssignmentHistory.created_at.desc())
                )
            ).all()
        )

    async def list_ticket_events(
        self, organization_id: UUID, ticket_id: UUID, *, limit: int = 100
    ) -> list[TicketEvent]:
        return list(
            (
                await self.session.scalars(
                    select(TicketEvent)
                    .where(
                        TicketEvent.organization_id == organization_id,
                        TicketEvent.ticket_id == ticket_id,
                    )
                    .order_by(TicketEvent.created_at.desc())
                    .limit(limit)
                )
            ).all()
        )

    def add_ticket_event(
        self,
        *,
        organization_id: UUID,
        ticket_id: UUID,
        event_type: str,
        actor_type: str,
        actor_user_id: UUID | None,
        summary: str,
        event_metadata: dict[str, Any] | None = None,
    ) -> TicketEvent:
        evt = TicketEvent(
            organization_id=organization_id,
            ticket_id=ticket_id,
            event_type=event_type,
            actor_type=actor_type,
            actor_user_id=actor_user_id,
            summary=summary[:500],
            event_metadata=event_metadata or {},
        )
        self.session.add(evt)
        return evt

    def add_customer_activity(
        self,
        *,
        organization_id: UUID,
        customer_id: UUID,
        conversation_id: UUID | None,
        event_type: str,
        summary: str,
        actor_user_id: UUID | None,
        event_metadata: dict[str, Any] | None = None,
    ) -> CustomerActivityEvent:
        evt = CustomerActivityEvent(
            organization_id=organization_id,
            customer_id=customer_id,
            conversation_id=conversation_id,
            event_type=event_type,
            summary=summary[:320],
            actor_user_id=actor_user_id,
            event_metadata=event_metadata or {},
        )
        self.session.add(evt)
        return evt

    # ------------------------------------------------------------------
    # Escalation Rules & Execution Queries
    # ------------------------------------------------------------------

    async def list_escalation_rules(self, organization_id: UUID) -> list[EscalationRule]:
        return list(
            (
                await self.session.scalars(
                    select(EscalationRule)
                    .where(EscalationRule.organization_id == organization_id)
                    .order_by(EscalationRule.is_active.desc(), EscalationRule.name.asc())
                )
            ).all()
        )

    async def get_escalation_rule_for_org(
        self, organization_id: UUID, rule_id: UUID
    ) -> EscalationRule | None:
        return await self.session.scalar(
            select(EscalationRule)
            .where(
                EscalationRule.organization_id == organization_id,
                EscalationRule.id == rule_id,
            )
            .limit(1)
        )

    async def list_escalation_executions(
        self,
        organization_id: UUID,
        *,
        ticket_id: UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EscalationExecution], int]:
        filters: list[Any] = [EscalationExecution.organization_id == organization_id]
        if ticket_id is not None:
            filters.append(EscalationExecution.ticket_id == ticket_id)
        if status_filter:
            filters.append(EscalationExecution.status == status_filter)
        total = int(
            (await self.session.scalar(select(func.count(EscalationExecution.id)).where(*filters)))
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(EscalationExecution)
                    .where(*filters)
                    .order_by(EscalationExecution.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
        )
        return rows, total

    async def list_clocks_due_for_warning(
        self, now: datetime, *, organization_id: UUID | None = None, limit: int = 50
    ) -> list[SlaExecutionRecord]:
        filters: list[Any] = [
            SlaExecutionRecord.state == "active",
            SlaExecutionRecord.warning_at <= now,
            SlaExecutionRecord.calculated_due_at > now,
        ]
        if organization_id is not None:
            filters.append(SlaExecutionRecord.organization_id == organization_id)
        stmt = (
            select(SlaExecutionRecord)
            .where(*filters)
            .order_by(SlaExecutionRecord.warning_at.asc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def list_clocks_due_for_breach(
        self, now: datetime, *, organization_id: UUID | None = None, limit: int = 50
    ) -> list[SlaExecutionRecord]:
        filters: list[Any] = [
            SlaExecutionRecord.state.in_(("active", "warning")),
            SlaExecutionRecord.calculated_due_at <= now,
        ]
        if organization_id is not None:
            filters.append(SlaExecutionRecord.organization_id == organization_id)
        stmt = (
            select(SlaExecutionRecord)
            .where(*filters)
            .order_by(SlaExecutionRecord.calculated_due_at.asc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())
