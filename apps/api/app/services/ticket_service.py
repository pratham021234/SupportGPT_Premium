"""Tenant-isolated core service governing Enterprise Tickets, Comments, Links & Lifecycle."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError, NotFoundError
from app.core.security import TenantContext
from app.integrations.channels import get_operational_adapter
from app.models.inbox import Conversation, ConversationMessage, Customer
from app.models.tickets import (
    SlaExecutionRecord,
    Ticket,
    TicketAssignmentHistory,
    TicketComment,
    TicketConversationLink,
)
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.rbac_repository import RbacRepository
from app.repositories.ticket_repository import TicketRepository
from app.schemas.inbox import ActorBrief, ConversationCustomerBrief, RoleBrief
from app.schemas.tickets import (
    LinkedConversationBrief,
    LinkedTicketBrief,
    SlaExecutionSummary,
    TicketAssignmentHistoryItem,
    TicketAssignRequest,
    TicketCloseRequest,
    TicketCommentCreateRequest,
    TicketCommentItem,
    TicketCommentsListResponse,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketEventItem,
    TicketFiltersMetadataResponse,
    TicketFromConversationRequest,
    TicketLinkConversationRequest,
    TicketQueueCount,
    TicketQueueKey,
    TicketQueuesResponse,
    TicketReopenRequest,
    TicketResolveRequest,
    TicketsListResponse,
    TicketSummary,
    TicketTransitionRequest,
    TicketUpdateRequest,
)
from app.services.authorization_service import AuthorizationService, ResourceContext
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.realtime_broker import RealtimeEvent, inbox_realtime_broker
from app.services.sla_engine import ensure_utc
from app.services.sla_service import SlaService

_ALLOWED_TICKET_SORTS = frozenset({"updated_desc", "created_desc", "created_asc", "priority_desc"})

_ALLOWED_GENERAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "new": frozenset({"open", "pending", "on_hold"}),
    "open": frozenset({"pending", "on_hold"}),
    "pending": frozenset({"open", "on_hold"}),
    "on_hold": frozenset({"open", "pending"}),
    "resolved": frozenset(),
    "closed": frozenset(),
}

_QUEUE_LABELS: list[tuple[TicketQueueKey, str]] = [
    ("all", "All Tickets"),
    ("my_tickets", "My Tickets"),
    ("unassigned", "Unassigned"),
    ("open", "Open & New"),
    ("pending", "Pending & On Hold"),
    ("high_priority", "High & Urgent"),
    ("sla_at_risk", "SLA Warning"),
    ("sla_breached", "SLA Breached"),
]


def _csv_safe(val: Any) -> str:
    """Neutralize spreadsheet formula injection characters in CSV exports."""
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{s}"
    return s


def _bump_ticket_version(ticket: Ticket, expected_version: int | None) -> None:
    if expected_version is not None and ticket.version != expected_version:
        raise ConflictError(
            "Ticket was modified by another action. Refresh and retry.",
            code="ticket_version_conflict",
        )
    ticket.version += 1


def summarize_ticket_sla(
    clocks: list[SlaExecutionRecord],
) -> tuple[str, datetime | None]:
    """Compute overall ticket SLA status and next active due timestamp from latest cycles."""
    if not clocks:
        return ("no_policy", None)

    latest_by_type: dict[str, SlaExecutionRecord] = {}
    for rec in clocks:
        prev = latest_by_type.get(rec.clock_type)
        if prev is None or rec.cycle_number > prev.cycle_number:
            latest_by_type[rec.clock_type] = rec

    latest = list(latest_by_type.values())
    active_dues = [
        ensure_utc(c.calculated_due_at)
        for c in latest
        if c.state in {"active", "warning", "breached"} and c.completed_at is None
    ]
    next_due = min(active_dues) if active_dues else None

    if any(c.state == "breached" for c in latest):
        return ("breached", next_due)
    if any(c.state == "warning" for c in latest):
        return ("warning", next_due)
    if any(c.state == "active" for c in latest):
        return ("active", next_due)
    if any(c.state == "paused" for c in latest):
        paused_dues = [ensure_utc(c.calculated_due_at) for c in latest if c.state == "paused"]
        return ("paused", min(paused_dues) if paused_dues else None)
    if all(c.state == "met" for c in latest):
        return ("met", None)
    return ("cancelled", None)


class TicketService:
    """Tenant-isolated core service for support tickets, SLA lifecycle hooks, comments & links."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = TicketRepository(session)
        self._inbox_repo = InboxRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)
        self._sla = SlaService(session, settings)

    # ------------------------------------------------------------------
    # Authorization Helpers
    # ------------------------------------------------------------------

    def _can_read_tickets(self, tenant: TenantContext) -> bool:
        return self._authz.has_any_permission(
            tenant.permissions,
            ("tickets.read", "tickets.read_all", "tickets.read_assigned"),
        )

    def _can_read_all(self, tenant: TenantContext) -> bool:
        return self._authz.has_permission(tenant.permissions, "tickets.read_all")

    def _can_read_internal(self, tenant: TenantContext) -> bool:
        return self._authz.has_permission(tenant.permissions, "tickets.internal_note")

    async def _require_ticket_access(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        action: str,
    ) -> Ticket:
        ticket = await self._repo.get_ticket_for_org(tenant.organization_id, ticket_id)
        if ticket is None:
            raise NotFoundError("Ticket not found.", code="ticket_not_found")

        membership = await RbacRepository(self._session).get_membership_for_user_in_organization(
            user_id=tenant.actor_id,
            organization_id=tenant.organization_id,
        )
        assigned_ids: frozenset[UUID] = (
            frozenset({ticket.assigned_user_id}) if ticket.assigned_user_id else frozenset()
        )
        decision = await self._authz.evaluate_resource_access(
            actor_user_id=tenant.actor_id,
            actor_membership=membership,
            tenant=tenant,
            resource=ResourceContext(
                organization_id=tenant.organization_id,
                resource_type="tickets",
                action=action,
                resource_id=ticket.id,
                assigned_user_ids=assigned_ids,
            ),
        )
        if not decision.allowed:
            if not self._can_read_all(tenant) and ticket.assigned_user_id != tenant.actor_id:
                raise NotFoundError("Ticket not found.", code="ticket_not_found")
            raise AuthorizationError(decision.reason)
        return ticket

    async def _require_conversation_visible(
        self, *, tenant: TenantContext, conversation_id: UUID
    ) -> Conversation:
        conv = await self._inbox_repo.get_conversation_for_org(
            tenant.organization_id, conversation_id
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        can_all_conv = self._authz.has_any_permission(
            tenant.permissions, ("conversations.read_all", "tickets.read_all")
        )
        if not can_all_conv and conv.assigned_user_id != tenant.actor_id:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        return conv

    # ------------------------------------------------------------------
    # Serialization Helpers
    # ------------------------------------------------------------------

    async def _hydrate_ticket_summaries(self, tickets: list[Ticket]) -> list[TicketSummary]:
        if not tickets:
            return []
        user_ids: set[UUID] = set()
        role_ids: set[UUID] = set()
        customer_ids: set[UUID] = set()
        for t in tickets:
            if t.assigned_user_id:
                user_ids.add(t.assigned_user_id)
            if t.created_by_user_id:
                user_ids.add(t.created_by_user_id)
            if t.assigned_role_id:
                role_ids.add(t.assigned_role_id)
            customer_ids.add(t.customer_id)

        users_map = await self._repo.resolve_users_map(user_ids)
        roles_map = await self._repo.resolve_roles_map(role_ids)
        customers_map = await self._repo.resolve_customers_map(
            tickets[0].organization_id, customer_ids
        )
        clocks_map = await self._repo.get_ticket_sla_clocks(
            tickets[0].organization_id, [t.id for t in tickets]
        )

        summaries: list[TicketSummary] = []
        for t in tickets:
            cust = customers_map.get(t.customer_id)
            if cust is None:
                continue
            sla_state, next_due = summarize_ticket_sla(clocks_map.get(t.id, []))
            summaries.append(
                TicketSummary(
                    id=t.id,
                    organization_id=t.organization_id,
                    reference_code=t.reference_code,
                    sequence_number=t.sequence_number,
                    subject=t.subject,
                    description=t.description,
                    status=t.status,  # type: ignore[arg-type]
                    priority=t.priority,  # type: ignore[arg-type]
                    category=t.category,
                    subcategory=t.subcategory,
                    source=t.source,  # type: ignore[arg-type]
                    customer=ConversationCustomerBrief(
                        id=cust.id,
                        display_name=cust.display_name,
                        email=cust.email,
                        phone=cust.phone,
                        company_name=cust.company_name,
                        status=cust.status,  # type: ignore[arg-type]
                        is_anonymous=cust.is_anonymous,
                    ),
                    primary_conversation_id=t.primary_conversation_id,
                    assigned_user=(
                        ActorBrief(
                            id=users_map[t.assigned_user_id].id,
                            full_name=users_map[t.assigned_user_id].full_name,
                            email=users_map[t.assigned_user_id].email,
                        )
                        if t.assigned_user_id and t.assigned_user_id in users_map
                        else None
                    ),
                    assigned_role=(
                        RoleBrief(
                            id=roles_map[t.assigned_role_id].id,
                            name=roles_map[t.assigned_role_id].name,
                            slug=roles_map[t.assigned_role_id].slug,
                        )
                        if t.assigned_role_id and t.assigned_role_id in roles_map
                        else None
                    ),
                    created_by_user=(
                        ActorBrief(
                            id=users_map[t.created_by_user_id].id,
                            full_name=users_map[t.created_by_user_id].full_name,
                            email=users_map[t.created_by_user_id].email,
                        )
                        if t.created_by_user_id and t.created_by_user_id in users_map
                        else None
                    ),
                    resolution_summary=t.resolution_summary,
                    resolution_code=t.resolution_code,
                    first_response_at=t.first_response_at,
                    resolved_at=t.resolved_at,
                    closed_at=t.closed_at,
                    reopened_at=t.reopened_at,
                    reopen_count=t.reopen_count,
                    sla_summary_state=sla_state,
                    next_sla_due_at=next_due,
                    version=t.version,
                    created_at=t.created_at,
                    updated_at=t.updated_at,
                )
            )
        return summaries

    async def _hydrate_comments(
        self,
        comments: list[TicketComment],
        *,
        organization_id: UUID,
    ) -> list[TicketCommentItem]:
        if not comments:
            return []
        u_ids = {c.author_user_id for c in comments if c.author_user_id}
        c_ids = {c.author_customer_id for c in comments if c.author_customer_id}
        users_map = await self._repo.resolve_users_map(u_ids)
        custs_map = await self._repo.resolve_customers_map(organization_id, c_ids)
        items: list[TicketCommentItem] = []
        for c in comments:
            u = users_map.get(c.author_user_id) if c.author_user_id else None
            cust = custs_map.get(c.author_customer_id) if c.author_customer_id else None
            items.append(
                TicketCommentItem(
                    id=c.id,
                    ticket_id=c.ticket_id,
                    comment_sequence=c.comment_sequence,
                    author_type=c.author_type,  # type: ignore[arg-type]
                    author_user=(
                        ActorBrief(id=u.id, full_name=u.full_name, email=u.email)
                        if u is not None
                        else None
                    ),
                    author_customer_id=c.author_customer_id,
                    author_customer_name=cust.display_name if cust else None,
                    body=c.body,
                    visibility=c.visibility,  # type: ignore[arg-type]
                    delivery_status=c.delivery_status,
                    delivery_detail=c.delivery_detail,
                    counts_for_first_response=c.counts_for_first_response,
                    linked_conversation_id=c.linked_conversation_id,
                    idempotency_key=c.idempotency_key,
                    created_at=c.created_at,
                )
            )
        return items

    async def _validate_assignment_targets(
        self,
        *,
        organization_id: UUID,
        assigned_user_id: UUID | None,
        assigned_role_id: UUID | None,
    ) -> None:
        if assigned_user_id is not None:
            member_user = await self._inbox_repo.get_active_org_member_user(
                organization_id, assigned_user_id
            )
            if member_user is None:
                raise NotFoundError(
                    "Target agent is not an active member of this organization.",
                    code="ticket_assignee_not_found",
                )
        if assigned_role_id is not None:
            role = await self._inbox_repo.get_role_for_org(organization_id, assigned_role_id)
            if role is None:
                raise NotFoundError(
                    "Target role was not found in this organization.",
                    code="ticket_role_not_found",
                )

    async def _finalize_open_first_response_on_close_or_resolve(
        self, *, ticket: Ticket, at_time: datetime
    ) -> None:
        """Never mark first_response met without reply; mark breached or cancelled."""
        clocks = await self._repo.get_ticket_sla_clocks(ticket.organization_id, [ticket.id])
        for rec in clocks.get(ticket.id, []):
            if rec.clock_type != "first_response" or rec.state in {"met", "cancelled", "breached"}:
                continue
            due_utc = ensure_utc(rec.calculated_due_at)
            rec.completed_at = at_time
            if rec.paused_at is not None:
                rec.total_paused_seconds += max(
                    0, int((at_time - ensure_utc(rec.paused_at)).total_seconds())
                )
                rec.paused_at = None
            if at_time > due_utc:
                rec.breached_at = due_utc
                rec.state = "breached"
            else:
                rec.state = "cancelled"
            rec.version += 1

    async def _append_linked_conversation_updates(
        self,
        *,
        organization_id: UUID,
        ticket: Ticket,
        actor_user_id: UUID | None,
        conversation_ids: list[UUID],
        body: str,
        event_metadata: dict[str, Any],
        realtime_event_type: str,
        realtime_payload: dict[str, Any],
    ) -> list[RealtimeEvent]:
        """Record system timeline notices & prepare SSE events on linked conversations."""
        unique_ids = list(dict.fromkeys(conversation_ids))
        if not unique_ids:
            return []
        convs = list(
            (
                await self._session.scalars(
                    select(Conversation).where(
                        Conversation.organization_id == organization_id,
                        Conversation.id.in_(unique_ids),
                    )
                )
            ).all()
        )
        events: list[RealtimeEvent] = []
        for conv in convs:
            seq = await self._inbox_repo.next_message_sequence(conv.id)
            self._session.add(
                ConversationMessage(
                    organization_id=organization_id,
                    conversation_id=conv.id,
                    message_sequence=seq,
                    sender_type="system",
                    sender_user_id=actor_user_id,
                    body=body,
                    content_format="system_event",
                    visibility="public",
                    delivery_status="delivered",
                    message_metadata=dict(event_metadata),
                )
            )
            conv.version += 1
            events.append(
                inbox_realtime_broker.build_event(
                    event_type=realtime_event_type,
                    organization_id=organization_id,
                    conversation_id=conv.id,
                    customer_id=conv.customer_id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={
                        "ticket_id": str(ticket.id),
                        "reference_code": ticket.reference_code,
                        "status": ticket.status,
                        **realtime_payload,
                    },
                )
            )
        return events

    async def _list_linked_conversation_ids(
        self, *, organization_id: UUID, ticket_id: UUID
    ) -> list[UUID]:
        rows = (
            await self._session.scalars(
                select(TicketConversationLink.conversation_id).where(
                    TicketConversationLink.organization_id == organization_id,
                    TicketConversationLink.ticket_id == ticket_id,
                )
            )
        ).all()
        return list(rows)

    async def _publish_ticket_event(
        self,
        *,
        event_type: str,
        ticket: Ticket,
        payload: dict[str, Any],
        extra_events: list[RealtimeEvent] | None = None,
    ) -> None:
        await invalidate_org_dashboard_cache(ticket.organization_id, self._settings)
        await inbox_realtime_broker.publish(
            inbox_realtime_broker.build_event(
                event_type=event_type,
                organization_id=ticket.organization_id,
                conversation_id=ticket.primary_conversation_id,
                customer_id=ticket.customer_id,
                payload={
                    "ticket_id": str(ticket.id),
                    "reference_code": ticket.reference_code,
                    **payload,
                },
            ),
            self._settings,
        )
        for ev in extra_events or []:
            await inbox_realtime_broker.publish(ev, self._settings)

    # ------------------------------------------------------------------
    # Queues, Listing & Filters
    # ------------------------------------------------------------------

    async def get_queues(self, *, tenant: TenantContext) -> TicketQueuesResponse:
        if not self._can_read_tickets(tenant):
            raise AuthorizationError("Missing permission to read tickets.")
        can_all = self._can_read_all(tenant)
        counts = await self._repo.get_ticket_queue_counts(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_all,
        )
        items = [
            TicketQueueCount(key=key, label=label, count=counts.get(key, 0))
            for key, label in _QUEUE_LABELS
            if key in counts
        ]
        return TicketQueuesResponse(queues=items)

    async def get_filters_metadata(self, *, tenant: TenantContext) -> TicketFiltersMetadataResponse:
        if not self._can_read_tickets(tenant):
            raise AuthorizationError("Missing permission to read tickets.")
        agents = await self._inbox_repo.list_active_org_agents(tenant.organization_id)
        roles = await self._inbox_repo.list_assignable_org_roles(tenant.organization_id)
        categories = await self._repo.list_distinct_categories(tenant.organization_id)
        return TicketFiltersMetadataResponse(
            statuses=["new", "open", "pending", "on_hold", "resolved", "closed"],
            priorities=["low", "medium", "high", "urgent"],
            sla_states=["active", "warning", "breached", "paused", "met"],
            sources=["workspace", "conversation", "api", "manual"],
            categories=categories,
            assignable_agents=[
                ActorBrief(id=u.id, full_name=u.full_name, email=u.email) for u in agents
            ],
            assignable_roles=[RoleBrief(id=r.id, name=r.name, slug=r.slug) for r in roles],
        )

    async def list_tickets(
        self,
        *,
        tenant: TenantContext,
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
    ) -> TicketsListResponse:
        if not self._can_read_tickets(tenant):
            raise AuthorizationError("Missing permission to view tickets.")
        can_all = self._can_read_all(tenant)
        if queue == "unassigned" and not can_all:
            raise AuthorizationError("Viewing unassigned ticket queue requires tickets.read_all.")
        safe_sort = sort_by if sort_by in _ALLOWED_TICKET_SORTS else "updated_desc"
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        rows, total = await self._repo.list_tickets(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_all,
            queue=queue,
            status_filter=status_filter,
            priority_filter=priority_filter,
            category_filter=category_filter,
            assignee_filter=assignee_filter,
            customer_id_filter=customer_id_filter,
            source_filter=source_filter,
            sla_state_filter=sla_state_filter,
            search=search,
            sort_by=safe_sort,
            limit=safe_limit,
            offset=safe_offset,
        )
        items = await self._hydrate_ticket_summaries(rows)
        return TicketsListResponse(
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    async def export_tickets_csv(
        self,
        *,
        tenant: TenantContext,
        queue: str = "all",
        status_filter: str | None = None,
        priority_filter: str | None = None,
        sla_state_filter: str | None = None,
    ) -> str:
        """Permissioned CSV export strictly requiring tickets.export & neutralizing formulas."""
        if not self._authz.has_permission(tenant.permissions, "tickets.export"):
            raise AuthorizationError("Missing required permission tickets.export.")

        can_all = self._can_read_all(tenant)
        rows, _ = await self._repo.list_tickets(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_all,
            queue=queue if (queue != "unassigned" or can_all) else "all",
            status_filter=status_filter,
            priority_filter=priority_filter,
            sla_state_filter=sla_state_filter,
            limit=1000,
            offset=0,
        )
        summaries = await self._hydrate_ticket_summaries(rows)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "reference_code",
                "subject",
                "status",
                "priority",
                "category",
                "source",
                "customer_name",
                "customer_email",
                "assigned_agent",
                "sla_state",
                "next_sla_due_at",
                "first_response_at",
                "resolved_at",
                "closed_at",
                "created_at",
            ]
        )
        for item in summaries:
            writer.writerow(
                [
                    _csv_safe(item.reference_code),
                    _csv_safe(item.subject),
                    item.status,
                    item.priority,
                    _csv_safe(item.category),
                    item.source,
                    _csv_safe(item.customer.display_name),
                    _csv_safe(item.customer.email),
                    _csv_safe(item.assigned_user.full_name if item.assigned_user else ""),
                    item.sla_summary_state,
                    item.next_sla_due_at.isoformat() if item.next_sla_due_at else "",
                    item.first_response_at.isoformat() if item.first_response_at else "",
                    item.resolved_at.isoformat() if item.resolved_at else "",
                    item.closed_at.isoformat() if item.closed_at else "",
                    item.created_at.isoformat(),
                ]
            )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ticket.exported",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="organization",
            subject_id=tenant.organization_id,
            summary=f"Exported {len(summaries)} ticket(s) to CSV.",
            event_metadata={"exported_count": len(summaries)},
        )
        await self._session.commit()
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Creation & Conversation-to-Ticket Conversion
    # ------------------------------------------------------------------

    async def _create_ticket_core(
        self,
        *,
        tenant: TenantContext,
        subject: str,
        description: str,
        customer: Customer,
        primary_conversation: Conversation | None,
        priority: str,
        category: str | None,
        subcategory: str | None,
        source: str,
        assigned_user_id: UUID | None,
        assigned_role_id: UUID | None,
        idempotency_key: str | None,
        custom_metadata: dict[str, Any],
    ) -> TicketDetailResponse:
        now = datetime.now(UTC)
        if assigned_user_id or assigned_role_id:
            await self._validate_assignment_targets(
                organization_id=tenant.organization_id,
                assigned_user_id=assigned_user_id,
                assigned_role_id=assigned_role_id,
            )

        seq_num, ref_code = await self._repo.next_ticket_sequence(tenant.organization_id)
        ticket = Ticket(
            organization_id=tenant.organization_id,
            customer_id=customer.id,
            primary_conversation_id=primary_conversation.id if primary_conversation else None,
            sequence_number=seq_num,
            reference_code=ref_code,
            subject=subject,
            description=description,
            status="new",
            priority=priority,
            category=category,
            subcategory=subcategory,
            source=source,
            assigned_user_id=assigned_user_id,
            assigned_role_id=assigned_role_id,
            created_by_user_id=tenant.actor_id,
            idempotency_key=idempotency_key,
            custom_metadata=dict(custom_metadata or {}),
            version=1,
        )
        self._session.add(ticket)
        await self._session.flush()

        if primary_conversation is not None:
            self._session.add(
                TicketConversationLink(
                    organization_id=tenant.organization_id,
                    ticket_id=ticket.id,
                    conversation_id=primary_conversation.id,
                    link_type="primary",
                    linked_by_user_id=tenant.actor_id,
                )
            )

        if assigned_user_id is not None or assigned_role_id is not None:
            self._session.add(
                TicketAssignmentHistory(
                    organization_id=tenant.organization_id,
                    ticket_id=ticket.id,
                    action="initial_assign",
                    previous_assigned_user_id=None,
                    new_assigned_user_id=assigned_user_id,
                    previous_assigned_role_id=None,
                    new_assigned_role_id=assigned_role_id,
                    assigned_by_user_id=tenant.actor_id,
                    reason="Initial assignment during ticket creation.",
                )
            )

        clocks = await self._sla.initialize_ticket_clocks(ticket, now)

        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.created",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Created ticket {ticket.reference_code} ({ticket.priority} priority).",
            event_metadata={
                "source": source,
                "priority": priority,
                "category": category,
                "primary_conversation_id": (
                    str(primary_conversation.id) if primary_conversation else None
                ),
                "sla_policy": clocks[0].policy_name if clocks else None,
            },
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=customer.id,
            conversation_id=primary_conversation.id if primary_conversation else None,
            event_type="ticket.created",
            summary=f"Created support ticket {ticket.reference_code}: {ticket.subject}",
            actor_user_id=tenant.actor_id,
            event_metadata={"ticket_id": str(ticket.id), "reference_code": ticket.reference_code},
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ticket.created",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"Created ticket {ticket.reference_code}.",
            event_metadata={
                "priority": priority,
                "sla_clocks_initialized": len(clocks),
            },
        )
        conv_events: list[RealtimeEvent] = []
        if primary_conversation is not None:
            conv_events = await self._append_linked_conversation_updates(
                organization_id=tenant.organization_id,
                ticket=ticket,
                actor_user_id=tenant.actor_id,
                conversation_ids=[primary_conversation.id],
                body=f"Created linked ticket {ticket.reference_code}: {ticket.subject}.",
                event_metadata={
                    "ticket_id": str(ticket.id),
                    "reference_code": ticket.reference_code,
                    "action": "created",
                },
                realtime_event_type="conversation.ticket_linked",
                realtime_payload={"action": "created"},
            )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.created",
            ticket=ticket,
            payload={"status": ticket.status, "priority": ticket.priority},
            extra_events=conv_events,
        )
        return await self.get_ticket_detail(tenant=tenant, ticket_id=ticket.id)

    async def create_ticket(
        self,
        *,
        tenant: TenantContext,
        payload: TicketCreateRequest,
        header_idempotency_key: str | None = None,
    ) -> TicketDetailResponse:
        if not self._authz.has_permission(tenant.permissions, "tickets.create"):
            raise AuthorizationError("Missing required permission tickets.create.")

        idem = payload.idempotency_key or (
            header_idempotency_key.strip() if header_idempotency_key else None
        )
        if idem:
            existing = await self._repo.find_ticket_by_idempotency(tenant.organization_id, idem)
            if existing is not None:
                return await self.get_ticket_detail(tenant=tenant, ticket_id=existing.id)

        conv: Conversation | None = None
        if payload.conversation_id is not None:
            conv = await self._require_conversation_visible(
                tenant=tenant, conversation_id=payload.conversation_id
            )

        customer: Customer | None = None
        if payload.customer_id is not None:
            customer = await self._inbox_repo.get_customer_for_org(
                tenant.organization_id, payload.customer_id
            )
            if customer is None:
                raise NotFoundError("Customer not found.", code="customer_not_found")
        elif conv is not None:
            customer = await self._inbox_repo.get_customer_for_org(
                tenant.organization_id, conv.customer_id
            )
        elif payload.customer is not None:
            customer, _ = await self._inbox_repo.resolve_or_create_customer(
                organization_id=tenant.organization_id,
                now=datetime.now(UTC),
                display_name=payload.customer.display_name,
                email=str(payload.customer.email) if payload.customer.email else None,
                phone=payload.customer.phone,
                external_id=payload.customer.external_id,
                avatar_url=payload.customer.avatar_url,
                preferred_language=payload.customer.preferred_language,
                company_name=payload.customer.company_name,
                is_anonymous=payload.customer.is_anonymous,
                custom_attributes=payload.customer.custom_attributes,
            )

        if customer is None:
            raise AppError(
                "A customer_id, customer payload, or conversation_id is required.",
                code="ticket_customer_required",
                status_code=400,
            )
        if conv is not None and conv.customer_id != customer.id:
            raise ConflictError(
                "Linked conversation belongs to a different customer.",
                code="ticket_conversation_customer_mismatch",
            )

        effective_source = (
            "conversation" if conv is not None and payload.source == "workspace" else payload.source
        )
        return await self._create_ticket_core(
            tenant=tenant,
            subject=payload.subject,
            description=payload.description,
            customer=customer,
            primary_conversation=conv,
            priority=payload.priority,
            category=payload.category.strip()
            if payload.category and payload.category.strip()
            else None,
            subcategory=(
                payload.subcategory.strip()
                if payload.subcategory and payload.subcategory.strip()
                else None
            ),
            source=effective_source,
            assigned_user_id=payload.assigned_user_id,
            assigned_role_id=payload.assigned_role_id,
            idempotency_key=idem,
            custom_metadata=payload.custom_metadata,
        )

    async def create_ticket_from_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: TicketFromConversationRequest,
        header_idempotency_key: str | None = None,
    ) -> TicketDetailResponse:
        if not self._authz.has_permission(tenant.permissions, "tickets.create"):
            raise AuthorizationError("Missing required permission tickets.create.")

        idem = payload.idempotency_key or (
            header_idempotency_key.strip() if header_idempotency_key else None
        )
        if idem:
            existing = await self._repo.find_ticket_by_idempotency(tenant.organization_id, idem)
            if existing is not None:
                return await self.get_ticket_detail(tenant=tenant, ticket_id=existing.id)

        conv = await self._require_conversation_visible(
            tenant=tenant, conversation_id=conversation_id
        )
        customer = await self._inbox_repo.get_customer_for_org(
            tenant.organization_id, conv.customer_id
        )
        if customer is None:
            raise NotFoundError("Conversation customer not found.", code="customer_not_found")

        subject = (
            payload.subject.strip()
            if payload.subject and payload.subject.strip()
            else (conv.subject or f"Escalation from {conv.reference_code}")
        )
        desc = (
            payload.description.strip()
            if payload.description and payload.description.strip()
            else (conv.last_message_preview or f"Created from conversation {conv.reference_code}.")
        )
        return await self._create_ticket_core(
            tenant=tenant,
            subject=subject[:280],
            description=desc,
            customer=customer,
            primary_conversation=conv,
            priority=payload.priority,
            category=payload.category.strip()
            if payload.category and payload.category.strip()
            else None,
            subcategory=(
                payload.subcategory.strip()
                if payload.subcategory and payload.subcategory.strip()
                else None
            ),
            source="conversation",
            assigned_user_id=payload.assigned_user_id or conv.assigned_user_id,
            assigned_role_id=payload.assigned_role_id or conv.assigned_role_id,
            idempotency_key=idem,
            custom_metadata={"source_conversation_ref": conv.reference_code},
        )

    async def list_linked_tickets_for_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
    ) -> list[LinkedTicketBrief]:
        conv = await self._inbox_repo.get_conversation_for_org(
            tenant.organization_id, conversation_id
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        can_conv_all = self._authz.has_permission(tenant.permissions, "conversations.read_all")
        if not can_conv_all and conv.assigned_user_id != tenant.actor_id:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        if not self._can_read_tickets(tenant):
            raise AuthorizationError("Missing permission to view linked tickets.")

        can_ticket_all = self._can_read_all(tenant)
        visible_tickets = await self._repo.list_tickets_for_conversation(
            tenant.organization_id,
            conversation_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_ticket_all,
        )
        clocks_map = await self._repo.get_ticket_sla_clocks(
            tenant.organization_id, [t.id for t in visible_tickets]
        )
        results: list[LinkedTicketBrief] = []
        for t in visible_tickets:
            sla_state, _ = summarize_ticket_sla(clocks_map.get(t.id, []))
            results.append(
                LinkedTicketBrief(
                    id=t.id,
                    reference_code=t.reference_code,
                    subject=t.subject,
                    status=t.status,  # type: ignore[arg-type]
                    priority=t.priority,  # type: ignore[arg-type]
                    sla_overall_state=sla_state,
                    created_at=t.created_at,
                )
            )
        return results

    # ------------------------------------------------------------------
    # Detail, Comments, Events, Assignment & Lifecycle Transitions
    # ------------------------------------------------------------------

    async def get_ticket_detail(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        comments_limit: int = 50,
    ) -> TicketDetailResponse:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="read"
        )
        summary = (await self._hydrate_ticket_summaries([ticket]))[0]
        clocks_map = await self._repo.get_ticket_sla_clocks(tenant.organization_id, [ticket.id])
        sla_items = [
            SlaExecutionSummary.model_validate(rec) for rec in clocks_map.get(ticket.id, [])
        ]

        linked_convs_raw = await self._repo.list_linked_conversations(
            tenant.organization_id, ticket.id
        )
        can_conv_all = self._authz.has_permission(tenant.permissions, "conversations.read_all")
        linked_convs = [
            LinkedConversationBrief(
                id=conv.id,
                reference_code=conv.reference_code,
                subject=conv.subject,
                channel=conv.channel,
                status=conv.status,
                link_type=link.link_type,
                last_message_at=conv.last_message_at,
            )
            for link, conv in linked_convs_raw
            if can_conv_all or conv.assigned_user_id == tenant.actor_id
        ]

        include_internal = self._can_read_internal(tenant)
        comments_rows, comments_total = await self._repo.list_comments(
            tenant.organization_id,
            ticket.id,
            include_internal=include_internal,
            limit=comments_limit,
            offset=0,
        )
        comments_items = await self._hydrate_comments(
            comments_rows, organization_id=tenant.organization_id
        )

        hist_rows = await self._repo.list_assignment_history(tenant.organization_id, ticket.id)
        event_rows = await self._repo.list_ticket_events(tenant.organization_id, ticket.id)

        u_ids: set[UUID] = set()
        r_ids: set[UUID] = set()
        for h in hist_rows:
            for uid in (h.previous_assigned_user_id, h.new_assigned_user_id, h.assigned_by_user_id):
                if uid:
                    u_ids.add(uid)
            for rid in (h.previous_assigned_role_id, h.new_assigned_role_id):
                if rid:
                    r_ids.add(rid)
        for ev in event_rows:
            if ev.actor_user_id:
                u_ids.add(ev.actor_user_id)
        users_map = await self._repo.resolve_users_map(u_ids)
        roles_map = await self._repo.resolve_roles_map(r_ids)

        hist_items = [
            TicketAssignmentHistoryItem(
                id=h.id,
                ticket_id=h.ticket_id,
                action=h.action,
                previous_assigned_user=(
                    ActorBrief(
                        id=users_map[h.previous_assigned_user_id].id,
                        full_name=users_map[h.previous_assigned_user_id].full_name,
                        email=users_map[h.previous_assigned_user_id].email,
                    )
                    if h.previous_assigned_user_id and h.previous_assigned_user_id in users_map
                    else None
                ),
                new_assigned_user=(
                    ActorBrief(
                        id=users_map[h.new_assigned_user_id].id,
                        full_name=users_map[h.new_assigned_user_id].full_name,
                        email=users_map[h.new_assigned_user_id].email,
                    )
                    if h.new_assigned_user_id and h.new_assigned_user_id in users_map
                    else None
                ),
                previous_assigned_role=(
                    RoleBrief(
                        id=roles_map[h.previous_assigned_role_id].id,
                        name=roles_map[h.previous_assigned_role_id].name,
                        slug=roles_map[h.previous_assigned_role_id].slug,
                    )
                    if h.previous_assigned_role_id and h.previous_assigned_role_id in roles_map
                    else None
                ),
                new_assigned_role=(
                    RoleBrief(
                        id=roles_map[h.new_assigned_role_id].id,
                        name=roles_map[h.new_assigned_role_id].name,
                        slug=roles_map[h.new_assigned_role_id].slug,
                    )
                    if h.new_assigned_role_id and h.new_assigned_role_id in roles_map
                    else None
                ),
                assigned_by_user=(
                    ActorBrief(
                        id=users_map[h.assigned_by_user_id].id,
                        full_name=users_map[h.assigned_by_user_id].full_name,
                        email=users_map[h.assigned_by_user_id].email,
                    )
                    if h.assigned_by_user_id and h.assigned_by_user_id in users_map
                    else None
                ),
                reason=h.reason,
                created_at=h.created_at,
            )
            for h in hist_rows
        ]

        event_items = [
            TicketEventItem(
                id=ev.id,
                ticket_id=ev.ticket_id,
                event_type=ev.event_type,
                actor_type=ev.actor_type,
                actor_user=(
                    ActorBrief(
                        id=users_map[ev.actor_user_id].id,
                        full_name=users_map[ev.actor_user_id].full_name,
                        email=users_map[ev.actor_user_id].email,
                    )
                    if ev.actor_user_id and ev.actor_user_id in users_map
                    else None
                ),
                summary=ev.summary,
                event_metadata=dict(ev.event_metadata or {}),
                created_at=ev.created_at,
            )
            for ev in event_rows
        ]

        perm_map = {
            "can_update": self._authz.has_permission(tenant.permissions, "tickets.update"),
            "can_assign": self._authz.has_permission(tenant.permissions, "tickets.assign"),
            "can_reply": self._authz.has_permission(tenant.permissions, "tickets.reply"),
            "can_internal_note": include_internal,
            "can_resolve": self._authz.has_permission(tenant.permissions, "tickets.resolve"),
            "can_close": self._authz.has_permission(tenant.permissions, "tickets.close"),
            "can_reopen": self._authz.has_permission(tenant.permissions, "tickets.reopen"),
            "can_export": self._authz.has_permission(tenant.permissions, "tickets.export"),
        }

        return TicketDetailResponse(
            ticket=summary,
            sla_executions=sla_items,
            linked_conversations=linked_convs,
            comments=comments_items,
            comments_total=comments_total,
            comments_has_more=len(comments_items) < comments_total,
            assignment_history=hist_items,
            events=event_items,
            permissions=perm_map,
        )

    async def list_comments(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> TicketCommentsListResponse:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="read"
        )
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        include_internal = self._can_read_internal(tenant)
        rows, total = await self._repo.list_comments(
            tenant.organization_id,
            ticket.id,
            include_internal=include_internal,
            limit=safe_limit,
            offset=safe_offset,
        )
        items = await self._hydrate_comments(rows, organization_id=tenant.organization_id)
        return TicketCommentsListResponse(
            ticket_id=ticket.id,
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    async def add_comment(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketCommentCreateRequest,
        visibility: Literal["public", "internal"],
        header_idempotency_key: str | None = None,
    ) -> TicketCommentItem:
        action = "internal_note" if visibility == "internal" else "reply"
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action=action
        )

        idem = payload.idempotency_key or (
            header_idempotency_key.strip() if header_idempotency_key else None
        )
        if idem:
            existing = await self._repo.find_comment_by_idempotency(
                tenant.organization_id, ticket.id, idem
            )
            if existing is not None:
                return (
                    await self._hydrate_comments([existing], organization_id=tenant.organization_id)
                )[0]

        now = datetime.now(UTC)
        seq = await self._repo.next_comment_sequence(ticket.id)

        delivery_status = "internal_only"
        delivery_detail: str | None = "Internal agent note; never sent externally."
        linked_conv_id: UUID | None = None
        counts_for_frt = False

        comment = TicketComment(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            comment_sequence=seq,
            author_type="agent",
            author_user_id=tenant.actor_id,
            body=payload.body,
            visibility=visibility,
            delivery_status=delivery_status,
            delivery_detail=delivery_detail,
            counts_for_first_response=False,
            linked_conversation_id=None,
            idempotency_key=idem,
            comment_metadata={},
        )
        self._session.add(comment)
        await self._session.flush()

        if visibility == "public":
            target_conv_id = payload.deliver_via_conversation_id or ticket.primary_conversation_id
            target_conv: Conversation | None = None
            if payload.deliver_via_conversation_id is not None:
                link_exists = await self._session.scalar(
                    select(TicketConversationLink.id).where(
                        TicketConversationLink.organization_id == tenant.organization_id,
                        TicketConversationLink.ticket_id == ticket.id,
                        TicketConversationLink.conversation_id
                        == payload.deliver_via_conversation_id,
                    )
                )
                if link_exists is None:
                    raise ConflictError(
                        "Specified conversation is not linked to this ticket.",
                        code="conversation_not_linked_to_ticket",
                    )
                target_conv = await self._inbox_repo.get_conversation_for_org(
                    tenant.organization_id, payload.deliver_via_conversation_id
                )
            elif target_conv_id is not None:
                target_conv = await self._inbox_repo.get_conversation_for_org(
                    tenant.organization_id, target_conv_id
                )

            if target_conv is not None:
                linked_conv_id = target_conv.id
                adapter = get_operational_adapter(target_conv.channel)
                if adapter is not None:
                    result = await adapter.deliver_outbound_reply(
                        organization_id=tenant.organization_id,
                        conversation_id=target_conv.id,
                        message_id=comment.id,
                        visibility="public",
                        body=payload.body,
                        external_thread_id=target_conv.external_thread_id,
                    )
                    delivery_status = result.delivery_status
                    delivery_detail = result.detail
                else:
                    delivery_status = "unavailable_no_channel"
                    delivery_detail = (
                        f"Linked conversation channel '{target_conv.channel}' does not have "
                        "an operational outbound delivery integration."
                    )
            else:
                delivery_status = "unavailable_no_channel"
                delivery_detail = (
                    "No operational outbound conversation channel is linked to this ticket."
                )

            comment.delivery_status = delivery_status
            comment.delivery_detail = delivery_detail
            comment.linked_conversation_id = linked_conv_id

            if ticket.first_response_at is None:
                ticket.first_response_at = now
                counts_for_frt = True
                comment.counts_for_first_response = True
                await self._sla.complete_clock(
                    ticket=ticket, clock_type="first_response", completed_at=now
                )

            if ticket.status == "new":
                ticket.status = "open"
                await self._sla.sync_clocks_for_status_change(
                    ticket=ticket, new_status="open", now=now
                )

            self._repo.add_ticket_event(
                organization_id=tenant.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.reply_posted",
                actor_type="user",
                actor_user_id=tenant.actor_id,
                summary=f"Agent posted public reply ({delivery_status}).",
                event_metadata={
                    "comment_id": str(comment.id),
                    "delivery_status": delivery_status,
                    "counts_for_first_response": counts_for_frt,
                },
            )
            self._repo.add_customer_activity(
                organization_id=tenant.organization_id,
                customer_id=ticket.customer_id,
                conversation_id=linked_conv_id,
                event_type="ticket.reply_posted",
                summary=f"Agent replied on ticket {ticket.reference_code} ({delivery_status}).",
                actor_user_id=tenant.actor_id,
                event_metadata={"ticket_id": str(ticket.id), "delivery_status": delivery_status},
            )
        else:
            self._repo.add_ticket_event(
                organization_id=tenant.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.internal_note_added",
                actor_type="user",
                actor_user_id=tenant.actor_id,
                summary="Agent added an internal note.",
                event_metadata={"comment_id": str(comment.id)},
            )

        ticket.version += 1
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.comment_added",
            ticket=ticket,
            payload={"visibility": visibility, "delivery_status": delivery_status},
        )
        return (await self._hydrate_comments([comment], organization_id=tenant.organization_id))[0]

    async def update_ticket(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketUpdateRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="update"
        )
        _bump_ticket_version(ticket, payload.expected_version)

        now = datetime.now(UTC)
        fields_set = payload.model_fields_set
        changed: list[str] = []

        if "subject" in fields_set and payload.subject is not None:
            clean = payload.subject.strip()
            if clean and clean != ticket.subject:
                ticket.subject = clean
                changed.append("subject")
        if "description" in fields_set and payload.description is not None:
            clean = payload.description.strip()
            if clean and clean != ticket.description:
                ticket.description = clean
                changed.append("description")
        if (
            "priority" in fields_set
            and payload.priority is not None
            and payload.priority != ticket.priority
        ):
            ticket.priority = payload.priority
            changed.append("priority")
        if "category" in fields_set:
            cat = (
                payload.category.strip() if payload.category and payload.category.strip() else None
            )
            if cat != ticket.category:
                ticket.category = cat
                changed.append("category")
        if "subcategory" in fields_set:
            sub = (
                payload.subcategory.strip()
                if payload.subcategory and payload.subcategory.strip()
                else None
            )
            if sub != ticket.subcategory:
                ticket.subcategory = sub
                changed.append("subcategory")
        if (
            "status" in fields_set
            and payload.status is not None
            and payload.status != ticket.status
        ):
            if ticket.status in {"resolved", "closed"}:
                raise ConflictError(
                    "Resolved or closed tickets must be reopened via the reopen workflow.",
                    code="invalid_ticket_transition",
                )
            if payload.status not in _ALLOWED_GENERAL_TRANSITIONS.get(ticket.status, frozenset()):
                raise ConflictError(
                    f"Cannot transition ticket from '{ticket.status}' to '{payload.status}'.",
                    code="invalid_ticket_transition",
                )
            old_status = ticket.status
            ticket.status = payload.status
            changed.append("status")
            await self._sla.sync_clocks_for_status_change(
                ticket=ticket, new_status=payload.status, now=now
            )
            self._repo.add_ticket_event(
                organization_id=tenant.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.status_changed",
                actor_type="user",
                actor_user_id=tenant.actor_id,
                summary=f"Transitioned ticket from {old_status} to {payload.status}.",
                event_metadata={
                    "from_status": old_status,
                    "to_status": payload.status,
                    "reason": payload.reason,
                },
            )

        if changed and "status" not in changed:
            self._repo.add_ticket_event(
                organization_id=tenant.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.updated",
                actor_type="user",
                actor_user_id=tenant.actor_id,
                summary=f"Updated ticket field(s): {', '.join(changed)}.",
                event_metadata={"changed_fields": changed},
            )

        conv_events: list[RealtimeEvent] = []
        if "status" in changed:
            linked_ids = await self._list_linked_conversation_ids(
                organization_id=tenant.organization_id, ticket_id=ticket.id
            )
            conv_events = await self._append_linked_conversation_updates(
                organization_id=tenant.organization_id,
                ticket=ticket,
                actor_user_id=tenant.actor_id,
                conversation_ids=linked_ids,
                body=f"Linked ticket {ticket.reference_code} status changed to {ticket.status}.",
                event_metadata={
                    "ticket_id": str(ticket.id),
                    "reference_code": ticket.reference_code,
                    "status": ticket.status,
                },
                realtime_event_type="conversation.ticket_updated",
                realtime_payload={"action": "status_changed"},
            )

        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.updated",
            ticket=ticket,
            payload={"changed": changed},
            extra_events=conv_events,
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    async def transition_status(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketTransitionRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="update"
        )
        if payload.target_status == ticket.status:
            return (await self._hydrate_ticket_summaries([ticket]))[0]

        if ticket.status in {
            "resolved",
            "closed",
        } or payload.target_status not in _ALLOWED_GENERAL_TRANSITIONS.get(
            ticket.status, frozenset()
        ):
            raise ConflictError(
                f"Invalid ticket transition from '{ticket.status}' to '{payload.target_status}'.",
                code="invalid_ticket_transition",
            )

        _bump_ticket_version(ticket, payload.expected_version)
        now = datetime.now(UTC)
        old_status = ticket.status
        ticket.status = payload.target_status
        await self._sla.sync_clocks_for_status_change(
            ticket=ticket, new_status=payload.target_status, now=now
        )
        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.status_changed",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Transitioned ticket status from {old_status} to {payload.target_status}.",
            event_metadata={
                "from_status": old_status,
                "to_status": payload.target_status,
                "reason": payload.reason,
            },
        )
        linked_ids = await self._list_linked_conversation_ids(
            organization_id=tenant.organization_id, ticket_id=ticket.id
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=linked_ids,
            body=f"Linked ticket {ticket.reference_code} transitioned to {payload.target_status}.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "status": payload.target_status,
            },
            realtime_event_type="conversation.ticket_updated",
            realtime_payload={"action": "status_changed"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.status_changed",
            ticket=ticket,
            payload={"status": ticket.status},
            extra_events=conv_events,
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    async def assign_ticket(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketAssignRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="assign"
        )
        _bump_ticket_version(ticket, payload.expected_version)
        if payload.assigned_user_id is not None or payload.assigned_role_id is not None:
            await self._validate_assignment_targets(
                organization_id=tenant.organization_id,
                assigned_user_id=payload.assigned_user_id,
                assigned_role_id=payload.assigned_role_id,
            )

        prev_user = ticket.assigned_user_id
        prev_role = ticket.assigned_role_id
        ticket.assigned_user_id = payload.assigned_user_id
        ticket.assigned_role_id = payload.assigned_role_id

        action_name = (
            "unassign"
            if payload.assigned_user_id is None and payload.assigned_role_id is None
            else ("assign" if prev_user is None and prev_role is None else "reassign")
        )
        self._session.add(
            TicketAssignmentHistory(
                organization_id=tenant.organization_id,
                ticket_id=ticket.id,
                action=action_name,
                previous_assigned_user_id=prev_user,
                new_assigned_user_id=payload.assigned_user_id,
                previous_assigned_role_id=prev_role,
                new_assigned_role_id=payload.assigned_role_id,
                assigned_by_user_id=tenant.actor_id,
                reason=payload.reason,
            )
        )
        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type=f"ticket.{action_name}",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Ticket {action_name}ed.",
            event_metadata={
                "new_assigned_user_id": (
                    str(payload.assigned_user_id) if payload.assigned_user_id else None
                ),
                "new_assigned_role_id": (
                    str(payload.assigned_role_id) if payload.assigned_role_id else None
                ),
                "reason": payload.reason,
            },
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type=f"ticket.{action_name}",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"{ticket.reference_code} {action_name}ed.",
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.assigned",
            ticket=ticket,
            payload={"action": action_name},
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    async def resolve_ticket(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketResolveRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="resolve"
        )
        if ticket.status in {"resolved", "closed"}:
            raise ConflictError(
                f"Ticket in status '{ticket.status}' cannot be resolved directly.",
                code="invalid_ticket_transition",
            )
        _bump_ticket_version(ticket, payload.expected_version)
        now = datetime.now(UTC)
        ticket.status = "resolved"
        ticket.resolution_summary = payload.resolution_summary.strip()
        ticket.resolution_code = (
            payload.resolution_code.strip()
            if payload.resolution_code and payload.resolution_code.strip()
            else None
        )
        ticket.resolved_by_user_id = tenant.actor_id
        ticket.resolved_at = now

        await self._sla.complete_clock(ticket=ticket, clock_type="resolution", completed_at=now)
        if ticket.first_response_at is None:
            await self._finalize_open_first_response_on_close_or_resolve(ticket=ticket, at_time=now)

        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.resolved",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Resolved ticket {ticket.reference_code}.",
            event_metadata={
                "resolution_code": ticket.resolution_code,
                "resolution_summary": ticket.resolution_summary,
            },
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=ticket.customer_id,
            conversation_id=ticket.primary_conversation_id,
            event_type="ticket.resolved",
            summary=f"Resolved ticket {ticket.reference_code}.",
            actor_user_id=tenant.actor_id,
            event_metadata={"ticket_id": str(ticket.id)},
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ticket.resolved",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"Resolved ticket {ticket.reference_code}.",
        )
        linked_ids = await self._list_linked_conversation_ids(
            organization_id=tenant.organization_id, ticket_id=ticket.id
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=linked_ids,
            body=f"Linked ticket {ticket.reference_code} was resolved.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "status": "resolved",
            },
            realtime_event_type="conversation.ticket_updated",
            realtime_payload={"action": "resolved"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.resolved",
            ticket=ticket,
            payload={"status": "resolved"},
            extra_events=conv_events,
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    async def close_ticket(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketCloseRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="close"
        )
        if ticket.status == "closed":
            raise ConflictError("Ticket is already closed.", code="ticket_already_closed")
        _bump_ticket_version(ticket, payload.expected_version)
        now = datetime.now(UTC)
        was_resolved = ticket.status == "resolved"
        ticket.status = "closed"
        ticket.closed_at = now
        if not was_resolved:
            if ticket.resolved_at is None:
                ticket.resolved_at = now
                ticket.resolved_by_user_id = tenant.actor_id
            await self._sla.complete_clock(ticket=ticket, clock_type="resolution", completed_at=now)
            if ticket.first_response_at is None:
                await self._finalize_open_first_response_on_close_or_resolve(
                    ticket=ticket, at_time=now
                )

        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.closed",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Closed ticket {ticket.reference_code}.",
            event_metadata={"close_note": payload.close_note},
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ticket.closed",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"Closed ticket {ticket.reference_code}.",
        )
        linked_ids = await self._list_linked_conversation_ids(
            organization_id=tenant.organization_id, ticket_id=ticket.id
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=linked_ids,
            body=f"Linked ticket {ticket.reference_code} was closed.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "status": "closed",
            },
            realtime_event_type="conversation.ticket_updated",
            realtime_payload={"action": "closed"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.closed",
            ticket=ticket,
            payload={"status": "closed"},
            extra_events=conv_events,
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    async def reopen_ticket(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketReopenRequest,
    ) -> TicketSummary:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="reopen"
        )
        if ticket.status not in {"resolved", "closed"}:
            raise ConflictError(
                "Only resolved or closed tickets can be reopened.",
                code="ticket_not_reopenable",
            )
        _bump_ticket_version(ticket, payload.expected_version)
        now = datetime.now(UTC)
        prev_status = ticket.status
        ticket.status = "open"
        ticket.reopened_at = now
        ticket.reopen_count += 1
        # Resolution timestamps and summaries are intentionally preserved as historical audit truth.

        await self._sla.handle_ticket_reopen(ticket=ticket, reopened_at=now)
        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.reopened",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Reopened ticket {ticket.reference_code} from {prev_status}.",
            event_metadata={
                "previous_status": prev_status,
                "reason": payload.reason.strip(),
                "reopen_count": ticket.reopen_count,
                "prior_resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            },
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=ticket.customer_id,
            conversation_id=ticket.primary_conversation_id,
            event_type="ticket.reopened",
            summary=f"Reopened ticket {ticket.reference_code}: {payload.reason.strip()}",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="ticket.reopened",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"Reopened ticket {ticket.reference_code}.",
        )
        linked_ids = await self._list_linked_conversation_ids(
            organization_id=tenant.organization_id, ticket_id=ticket.id
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=linked_ids,
            body=f"Linked ticket {ticket.reference_code} was reopened.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "status": "open",
            },
            realtime_event_type="conversation.ticket_updated",
            realtime_payload={"action": "reopened"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.reopened",
            ticket=ticket,
            payload={"status": "open"},
            extra_events=conv_events,
        )
        return (await self._hydrate_ticket_summaries([ticket]))[0]

    # ------------------------------------------------------------------
    # Multi-Conversation Linking
    # ------------------------------------------------------------------

    async def link_conversation(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        payload: TicketLinkConversationRequest,
    ) -> list[LinkedConversationBrief]:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="update"
        )
        conv = await self._require_conversation_visible(
            tenant=tenant, conversation_id=payload.conversation_id
        )
        if conv.customer_id != ticket.customer_id:
            raise ConflictError(
                "Conversation belongs to a different customer than the ticket.",
                code="ticket_conversation_customer_mismatch",
            )
        _bump_ticket_version(ticket, payload.expected_version)

        try:
            async with self._session.begin_nested():
                self._session.add(
                    TicketConversationLink(
                        organization_id=tenant.organization_id,
                        ticket_id=ticket.id,
                        conversation_id=conv.id,
                        link_type=payload.link_type,
                        linked_by_user_id=tenant.actor_id,
                    )
                )
                await self._session.flush()
        except IntegrityError:
            # Already linked idempotently; proceed without error.
            pass

        if payload.link_type == "primary" or ticket.primary_conversation_id is None:
            ticket.primary_conversation_id = conv.id

        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.conversation_linked",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary=f"Linked conversation {conv.reference_code} ({payload.link_type}).",
            event_metadata={"conversation_id": str(conv.id), "link_type": payload.link_type},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=ticket.customer_id,
            conversation_id=conv.id,
            event_type="ticket.conversation_linked",
            summary=(
                f"Linked existing ticket {ticket.reference_code} "
                f"to conversation {conv.reference_code}."
            ),
            actor_user_id=tenant.actor_id,
            event_metadata={"ticket_id": str(ticket.id), "conversation_id": str(conv.id)},
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=[conv.id],
            body=f"Linked existing ticket {ticket.reference_code}: {ticket.subject}.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "link_type": payload.link_type,
                "action": "linked",
            },
            realtime_event_type="conversation.ticket_linked",
            realtime_payload={"action": "linked"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.updated",
            ticket=ticket,
            payload={"action": "conversation_linked"},
            extra_events=conv_events,
        )
        raw = await self._repo.list_linked_conversations(tenant.organization_id, ticket.id)
        return [
            LinkedConversationBrief(
                id=c.id,
                reference_code=c.reference_code,
                subject=c.subject,
                channel=c.channel,
                status=c.status,
                link_type=link.link_type,
                last_message_at=c.last_message_at,
            )
            for link, c in raw
        ]

    async def unlink_conversation(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID,
        conversation_id: UUID,
    ) -> None:
        ticket = await self._require_ticket_access(
            tenant=tenant, ticket_id=ticket_id, action="update"
        )
        link = await self._session.scalar(
            select(TicketConversationLink).where(
                TicketConversationLink.organization_id == tenant.organization_id,
                TicketConversationLink.ticket_id == ticket.id,
                TicketConversationLink.conversation_id == conversation_id,
            )
        )
        if link is None:
            raise NotFoundError("Conversation link not found.", code="ticket_link_not_found")
        await self._session.delete(link)
        if ticket.primary_conversation_id == conversation_id:
            ticket.primary_conversation_id = None
        ticket.version += 1
        self._repo.add_ticket_event(
            organization_id=tenant.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.conversation_unlinked",
            actor_type="user",
            actor_user_id=tenant.actor_id,
            summary="Unlinked conversation from ticket.",
            event_metadata={"conversation_id": str(conversation_id)},
        )
        conv_events = await self._append_linked_conversation_updates(
            organization_id=tenant.organization_id,
            ticket=ticket,
            actor_user_id=tenant.actor_id,
            conversation_ids=[conversation_id],
            body=f"Unlinked ticket {ticket.reference_code}.",
            event_metadata={
                "ticket_id": str(ticket.id),
                "reference_code": ticket.reference_code,
                "action": "unlinked",
            },
            realtime_event_type="conversation.ticket_updated",
            realtime_payload={"action": "unlinked"},
        )
        await self._session.commit()
        await self._publish_ticket_event(
            event_type="ticket.updated",
            ticket=ticket,
            payload={"action": "conversation_unlinked"},
            extra_events=conv_events,
        )
