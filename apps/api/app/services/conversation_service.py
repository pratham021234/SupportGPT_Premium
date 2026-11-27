"""Enterprise conversation lifecycle, inbox queues, messages, assignments, tags & channels."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError, NotFoundError
from app.core.security import TenantContext
from app.integrations.channels import (
    get_operational_adapter,
    list_all_channel_descriptors,
)
from app.models.inbox import (
    Conversation,
    ConversationAIDraft,
    ConversationAssignmentHistory,
    ConversationMessage,
    ConversationTag,
    ConversationTagLink,
)
from app.models.role import Role
from app.models.user import User
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.rbac_repository import RbacRepository
from app.schemas.inbox import (
    ActorBrief,
    ChannelFilterOption,
    ChannelInboundMessageRequest,
    ConversationAssignmentHistoryItem,
    ConversationAssignmentHistoryResponse,
    ConversationAssignRequest,
    ConversationCloseRequest,
    ConversationCreateRequest,
    ConversationCustomerBrief,
    ConversationDetailResponse,
    ConversationEscalateRequest,
    ConversationFiltersMetadataResponse,
    ConversationListResponse,
    ConversationMarkReadRequest,
    ConversationMessageItem,
    ConversationMessagesListResponse,
    ConversationQueueCount,
    ConversationQueuesResponse,
    ConversationReopenRequest,
    ConversationResolveRequest,
    ConversationSummary,
    ConversationTagCreateRequest,
    ConversationTagItem,
    ConversationTagsListResponse,
    ConversationUnassignRequest,
    ConversationUpdateRequest,
    MessageCreateRequest,
    RoleBrief,
)
from app.services.authorization_service import AuthorizationService, ResourceContext
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.realtime_broker import RealtimeEvent, inbox_realtime_broker

_ALLOWED_CONV_SORTS = frozenset(
    {"last_activity_desc", "last_activity_asc", "created_desc", "priority_desc"}
)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(value: str) -> str:
    s = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return s or "tag"


def _preview_text(body: str) -> str:
    collapsed = " ".join(body.split())
    return collapsed[:277] + "..." if len(collapsed) > 280 else collapsed


def _bump_version(conv: Conversation, expected_version: int | None) -> None:
    if expected_version is not None and conv.version != expected_version:
        raise ConflictError(
            "Conversation was modified by another action. Refresh and retry.",
            code="conversation_version_conflict",
        )
    conv.version += 1


class ConversationService:
    """Tenant-isolated core service governing the entire customer support conversation engine."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = InboxRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)

    # ------------------------------------------------------------------
    # Authorization Helpers
    # ------------------------------------------------------------------

    def _can_read_inbox(self, tenant: TenantContext) -> bool:
        return self._authz.has_any_permission(
            tenant.permissions,
            ("conversations.read", "conversations.read_all", "conversations.read_assigned"),
        )

    def _can_read_all(self, tenant: TenantContext) -> bool:
        return self._authz.has_permission(tenant.permissions, "conversations.read_all")

    def _can_read_internal(self, tenant: TenantContext) -> bool:
        return self._authz.has_permission(tenant.permissions, "conversations.internal_note")

    async def _require_conversation_access(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        action: str,
        required_permission_override: str | None = None,
    ) -> Conversation:
        conv = await self._repo.get_conversation_for_org(tenant.organization_id, conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")

        membership = await RbacRepository(self._session).get_membership_for_user_in_organization(
            user_id=tenant.actor_id,
            organization_id=tenant.organization_id,
        )
        assigned_ids: frozenset[UUID] = (
            frozenset({conv.assigned_user_id}) if conv.assigned_user_id else frozenset()
        )

        # Backwards-compat support: allow either resolve or close permission when closing/resolving
        check_action = action
        if (
            action == "resolve"
            and "conversations.resolve" not in tenant.permissions
            and "conversations.close" in tenant.permissions
        ):
            check_action = "close"
        elif required_permission_override:
            check_action = required_permission_override.removeprefix("conversations.")

        decision = await self._authz.evaluate_resource_access(
            actor_user_id=tenant.actor_id,
            actor_membership=membership,
            tenant=tenant,
            resource=ResourceContext(
                organization_id=tenant.organization_id,
                resource_type="conversations",
                action=check_action,
                resource_id=conv.id,
                assigned_user_ids=assigned_ids,
            ),
        )
        if not decision.allowed:
            if (
                (action == "read" or not self._can_read_all(tenant))
                and conv.assigned_user_id != tenant.actor_id
                and not self._can_read_all(tenant)
            ):
                raise NotFoundError("Conversation not found.", code="conversation_not_found")
            raise AuthorizationError(decision.reason)
        return conv

    # ------------------------------------------------------------------
    # Serialization Helpers (Batch-Loaded)
    # ------------------------------------------------------------------

    async def _hydrate_conversation_summaries(
        self,
        conversations: list[Conversation],
        *,
        include_internal_preview: bool,
        actor_user_id: UUID | None = None,
    ) -> list[ConversationSummary]:
        if not conversations:
            return []
        user_ids: set[UUID] = set()
        role_ids: set[UUID] = set()
        for conv in conversations:
            if conv.assigned_user_id:
                user_ids.add(conv.assigned_user_id)
            if conv.assigned_role_id:
                role_ids.add(conv.assigned_role_id)
        users_map = await self._repo.resolve_users_map(user_ids)
        roles_map = await self._repo.resolve_roles_map(role_ids)
        unread_map: dict[UUID, tuple[int, int, int | None]] = {}
        if actor_user_id is not None:
            unread_map = await self._repo.get_conversation_unread_map(
                organization_id=conversations[0].organization_id,
                user_id=actor_user_id,
                conversation_ids=[c.id for c in conversations],
                include_internal=include_internal_preview,
            )

        results: list[ConversationSummary] = []
        for conv in conversations:
            cust = conv.customer
            assigned_u = (
                ActorBrief(
                    id=users_map[conv.assigned_user_id].id,
                    full_name=users_map[conv.assigned_user_id].full_name,
                    email=users_map[conv.assigned_user_id].email,
                )
                if conv.assigned_user_id and conv.assigned_user_id in users_map
                else None
            )
            assigned_r = (
                RoleBrief(
                    id=roles_map[conv.assigned_role_id].id,
                    slug=roles_map[conv.assigned_role_id].slug,
                    name=roles_map[conv.assigned_role_id].name,
                )
                if conv.assigned_role_id and conv.assigned_role_id in roles_map
                else None
            )
            tags = [
                ConversationTagItem.model_validate(link.tag)
                for link in (conv.tag_links or [])
                if link.tag is not None
            ]
            preview = (
                conv.last_message_preview
                if include_internal_preview
                else conv.last_public_message_preview
            )
            unread_cnt, latest_seq, last_read_seq = unread_map.get(conv.id, (0, 0, None))
            results.append(
                ConversationSummary(
                    id=conv.id,
                    organization_id=conv.organization_id,
                    reference_code=conv.reference_code,
                    sequence_number=conv.sequence_number,
                    subject=conv.subject,
                    channel=conv.channel,
                    status=conv.status,  # type: ignore[arg-type]
                    priority=conv.priority,  # type: ignore[arg-type]
                    customer=ConversationCustomerBrief(
                        id=cust.id,
                        display_name=cust.display_name,
                        email=cust.email,
                        phone=cust.phone,
                        company_name=cust.company_name,
                        status=cust.status,  # type: ignore[arg-type]
                        is_anonymous=cust.is_anonymous,
                    ),
                    assigned_user=assigned_u,
                    assigned_role=assigned_r,
                    tags=tags,
                    last_message_at=conv.last_message_at,
                    last_message_preview=preview,
                    first_customer_message_at=conv.first_customer_message_at,
                    first_human_response_at=conv.first_human_response_at,
                    resolved_at=conv.resolved_at,
                    closed_at=conv.closed_at,
                    reopened_at=conv.reopened_at,
                    resolution_type=conv.resolution_type,  # type: ignore[arg-type]
                    is_escalated=conv.is_escalated,
                    escalation_reason=conv.escalation_reason,
                    ai_participated=conv.ai_participated,
                    human_participated=conv.human_participated,
                    unread_count=unread_cnt,
                    last_read_sequence=last_read_seq,
                    latest_message_sequence=latest_seq,
                    version=conv.version,
                    created_at=conv.created_at,
                    updated_at=conv.updated_at,
                )
            )
        return results

    def _hydrate_messages(
        self,
        messages: list[ConversationMessage],
        *,
        users_map: dict[UUID, User],
        customer_name: str,
    ) -> list[ConversationMessageItem]:
        out: list[ConversationMessageItem] = []
        for msg in messages:
            sender_u = (
                ActorBrief(
                    id=users_map[msg.sender_user_id].id,
                    full_name=users_map[msg.sender_user_id].full_name,
                    email=users_map[msg.sender_user_id].email,
                )
                if msg.sender_user_id and msg.sender_user_id in users_map
                else None
            )
            out.append(
                ConversationMessageItem(
                    id=msg.id,
                    conversation_id=msg.conversation_id,
                    message_sequence=msg.message_sequence,
                    sender_type=msg.sender_type,  # type: ignore[arg-type]
                    sender_user=sender_u,
                    sender_customer_id=msg.sender_customer_id,
                    sender_customer_name=(customer_name if msg.sender_type == "customer" else None),
                    body=msg.body,
                    content_format=msg.content_format,  # type: ignore[arg-type]
                    visibility=msg.visibility,  # type: ignore[arg-type]
                    delivery_status=msg.delivery_status,
                    external_message_id=msg.external_message_id,
                    idempotency_key=msg.idempotency_key,
                    message_metadata=dict(msg.message_metadata or {}),
                    edited_at=msg.edited_at,
                    deleted_at=msg.deleted_at,
                    created_at=msg.created_at,
                )
            )
        return out

    def _hydrate_assignment_history(
        self,
        history: list[ConversationAssignmentHistory],
        *,
        users_map: dict[UUID, User],
        roles_map: dict[UUID, Role],
    ) -> list[ConversationAssignmentHistoryItem]:
        def _u(uid: UUID | None) -> ActorBrief | None:
            if uid and uid in users_map:
                u = users_map[uid]
                return ActorBrief(id=u.id, full_name=u.full_name, email=u.email)
            return None

        def _r(rid: UUID | None) -> RoleBrief | None:
            if rid and rid in roles_map:
                r = roles_map[rid]
                return RoleBrief(id=r.id, slug=r.slug, name=r.name)
            return None

        return [
            ConversationAssignmentHistoryItem(
                id=h.id,
                conversation_id=h.conversation_id,
                action=h.action,  # type: ignore[arg-type]
                previous_assigned_user=_u(h.previous_assigned_user_id),
                new_assigned_user=_u(h.new_assigned_user_id),
                previous_assigned_role=_r(h.previous_assigned_role_id),
                new_assigned_role=_r(h.new_assigned_role_id),
                assigned_by_user=_u(h.assigned_by_user_id),
                reason=h.reason,
                created_at=h.created_at,
            )
            for h in history
        ]

    async def _add_system_message(
        self,
        *,
        organization_id: UUID,
        conversation: Conversation,
        body: str,
        actor_user_id: UUID | None,
        metadata: dict[str, Any] | None = None,
    ) -> ConversationMessage:
        seq = await self._repo.next_message_sequence(conversation.id)
        msg = ConversationMessage(
            organization_id=organization_id,
            conversation_id=conversation.id,
            message_sequence=seq,
            sender_type="system",
            sender_user_id=actor_user_id,
            body=body,
            content_format="system_event",
            visibility="public",
            delivery_status="delivered",
            message_metadata=metadata or {},
        )
        self._session.add(msg)
        return msg

    async def _publish_after_commit(
        self, events: list[RealtimeEvent], organization_id: UUID
    ) -> None:
        await invalidate_org_dashboard_cache(organization_id, self._settings)
        for ev in events:
            await inbox_realtime_broker.publish(ev, self._settings)

    # ------------------------------------------------------------------
    # Inbox Listing, Queues, Filter Metadata & Detail
    # ------------------------------------------------------------------

    async def list_conversations(
        self,
        *,
        tenant: TenantContext,
        queue: str = "all",
        status_filter: str | None = None,
        priority_filter: str | None = None,
        channel_filter: str | None = None,
        assigned_user_filter: str | None = None,
        tag_id_filter: UUID | None = None,
        customer_id_filter: UUID | None = None,
        search: str | None = None,
        sort_by: str = "last_activity_desc",
        limit: int = 25,
        offset: int = 0,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> ConversationListResponse:
        if not self._can_read_inbox(tenant):
            raise AuthorizationError("Missing permission to access the organization inbox.")

        can_read_all = self._can_read_all(tenant)
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        safe_sort = sort_by if sort_by in _ALLOWED_CONV_SORTS else "last_activity_desc"

        if queue == "unassigned" and not can_read_all:
            return ConversationListResponse(
                items=[], total=0, limit=safe_limit, offset=safe_offset, has_more=False
            )

        rows, total = await self._repo.list_conversations(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_read_all,
            queue=queue,
            status_filter=status_filter,
            priority_filter=priority_filter,
            channel_filter=channel_filter,
            assigned_user_filter=assigned_user_filter,
            tag_id_filter=tag_id_filter,
            customer_id_filter=customer_id_filter,
            search=search,
            sort_by=safe_sort,
            limit=safe_limit,
            offset=safe_offset,
            date_from=date_from,
            date_to=date_to,
        )
        items = await self._hydrate_conversation_summaries(
            rows,
            include_internal_preview=self._can_read_internal(tenant),
            actor_user_id=tenant.actor_id,
        )
        return ConversationListResponse(
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    async def get_queues(self, *, tenant: TenantContext) -> ConversationQueuesResponse:
        if not self._can_read_inbox(tenant):
            raise AuthorizationError("Missing permission to view inbox queues.")
        can_read_all = self._can_read_all(tenant)
        counts = await self._repo.get_queue_counts(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            can_read_all=can_read_all,
        )
        queue_defs: list[tuple[str, str]] = [
            ("all", "All conversations"),
            *([("unassigned", "Unassigned")] if can_read_all else []),
            ("assigned_to_me", "Assigned to me"),
            ("open", "Open"),
            ("pending", "Pending"),
            ("resolved", "Resolved"),
            ("closed", "Closed"),
            ("high_priority", "High priority"),
            ("escalated", "Escalated"),
            ("ai_handled", "AI-handled"),
        ]
        return ConversationQueuesResponse(
            queues=[
                ConversationQueueCount(
                    key=key,  # type: ignore[arg-type]
                    label=label,
                    count=counts.get(key, 0),
                )
                for key, label in queue_defs
            ]
        )

    async def get_filters_metadata(
        self, *, tenant: TenantContext
    ) -> ConversationFiltersMetadataResponse:
        if not self._can_read_inbox(tenant):
            raise AuthorizationError("Missing permission to inspect inbox filter options.")
        tags = await self._repo.list_tags_for_org(tenant.organization_id)
        can_view_members = self._authz.has_any_permission(
            tenant.permissions, ("members.read", "conversations.assign", "conversations.reassign")
        )
        agents = (
            await self._repo.list_active_org_agents(tenant.organization_id)
            if can_view_members
            else []
        )
        roles = (
            await self._repo.list_assignable_org_roles(tenant.organization_id)
            if can_view_members
            else []
        )
        return ConversationFiltersMetadataResponse(
            statuses=["open", "pending", "resolved", "closed"],
            priorities=["urgent", "high", "medium", "low"],
            channels=[
                ChannelFilterOption(
                    key=ch.key,
                    label=ch.label,
                    status=ch.status,
                    operational=ch.operational,
                )
                for ch in list_all_channel_descriptors(include_planned=False)
            ],
            tags=[ConversationTagItem.model_validate(t) for t in tags],
            assignable_agents=[
                ActorBrief(id=u.id, full_name=u.full_name, email=u.email) for u in agents
            ],
            assignable_roles=[RoleBrief(id=r.id, slug=r.slug, name=r.name) for r in roles],
        )

    async def get_conversation_detail(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        mark_read: bool = True,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="read"
        )
        include_internal = self._can_read_internal(tenant)
        if mark_read:
            latest_seq = await self._repo.get_latest_visible_sequence(
                organization_id=tenant.organization_id,
                conversation_id=conv.id,
                include_internal=include_internal,
            )
            if latest_seq > 0:
                changed = await self._repo.upsert_read_state(
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    user_id=tenant.actor_id,
                    last_read_sequence=latest_seq,
                    now=datetime.now(UTC),
                )
                if changed:
                    await self._session.commit()

        messages, msg_total = await self._repo.list_messages(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            include_internal=include_internal,
            limit=50,
            offset=0,
        )
        history = await self._repo.list_assignment_history(tenant.organization_id, conv.id)

        user_ids: set[UUID] = set()
        role_ids: set[UUID] = set()
        for m in messages:
            if m.sender_user_id:
                user_ids.add(m.sender_user_id)
        for h in history:
            for uid in (
                h.previous_assigned_user_id,
                h.new_assigned_user_id,
                h.assigned_by_user_id,
            ):
                if uid:
                    user_ids.add(uid)
            for rid in (h.previous_assigned_role_id, h.new_assigned_role_id):
                if rid:
                    role_ids.add(rid)

        users_map = await self._repo.resolve_users_map(user_ids)
        roles_map = await self._repo.resolve_roles_map(role_ids)

        summary = (
            await self._hydrate_conversation_summaries(
                [conv],
                include_internal_preview=include_internal,
                actor_user_id=tenant.actor_id,
            )
        )[0]
        perms = tenant.permissions
        return ConversationDetailResponse(
            conversation=summary,
            messages=self._hydrate_messages(
                messages, users_map=users_map, customer_name=conv.customer.display_name
            ),
            messages_total=msg_total,
            messages_has_more=len(messages) < msg_total,
            assignment_history=self._hydrate_assignment_history(
                history, users_map=users_map, roles_map=roles_map
            ),
            permissions={
                "can_reply": "conversations.reply" in perms,
                "can_internal_note": "conversations.internal_note" in perms,
                "can_assign": "conversations.assign" in perms,
                "can_reassign": "conversations.reassign" in perms,
                "can_resolve": "conversations.resolve" in perms or "conversations.close" in perms,
                "can_close": "conversations.close" in perms,
                "can_reopen": "conversations.reopen" in perms,
                "can_manage_tags": "conversations.manage_tags" in perms,
                "can_update_customer": "customers.update" in perms,
                "can_ai_suggest": "conversations.ai_suggest" in perms,
                "can_view_ai_citations": (
                    "conversations.ai_citations" in perms or "conversations.ai_suggest" in perms
                ),
                "can_link_ticket": "tickets.update" in perms,
            },
        )

    async def mark_conversation_read(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationMarkReadRequest | None = None,
    ) -> ConversationSummary:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="read"
        )
        include_internal = self._can_read_internal(tenant)
        latest_seq = await self._repo.get_latest_visible_sequence(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            include_internal=include_internal,
        )
        target_seq = (
            min(payload.last_read_sequence, latest_seq)
            if payload is not None and payload.last_read_sequence is not None
            else latest_seq
        )
        changed = await self._repo.upsert_read_state(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            user_id=tenant.actor_id,
            last_read_sequence=target_seq,
            now=datetime.now(UTC),
        )
        if changed:
            await self._session.commit()
            await self._publish_after_commit(
                [
                    inbox_realtime_broker.build_event(
                        event_type="conversation.read",
                        organization_id=tenant.organization_id,
                        conversation_id=conv.id,
                        assigned_user_id=conv.assigned_user_id,
                        payload={
                            "actor_user_id": str(tenant.actor_id),
                            "last_read_sequence": target_seq,
                        },
                    )
                ],
                tenant.organization_id,
            )
        return (
            await self._hydrate_conversation_summaries(
                [conv],
                include_internal_preview=include_internal,
                actor_user_id=tenant.actor_id,
            )
        )[0]

    async def list_messages(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> ConversationMessagesListResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="read"
        )
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        include_internal = self._can_read_internal(tenant)

        rows, total = await self._repo.list_messages(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            include_internal=include_internal,
            limit=safe_limit,
            offset=safe_offset,
        )
        user_ids = {m.sender_user_id for m in rows if m.sender_user_id}
        users_map = await self._repo.resolve_users_map(user_ids)
        items = self._hydrate_messages(
            rows, users_map=users_map, customer_name=conv.customer.display_name
        )
        return ConversationMessagesListResponse(
            conversation_id=conv.id,
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    # ------------------------------------------------------------------
    # Creation & Channel Ingestion
    # ------------------------------------------------------------------

    async def create_conversation(
        self,
        *,
        tenant: TenantContext,
        payload: ConversationCreateRequest,
    ) -> ConversationDetailResponse:
        if not self._authz.has_permission(tenant.permissions, "conversations.create"):
            raise AuthorizationError("Missing required permission conversations.create.")

        adapter = get_operational_adapter(payload.channel)
        if adapter is None:
            raise AppError(
                f"Channel '{payload.channel}' is not connected or operational in this workspace.",
                code="invalid_channel",
                status_code=400,
            )

        now = datetime.now(UTC)

        # Idempotent external thread creation check
        if payload.external_thread_id:
            existing_thread = await self._repo.find_conversation_by_external_thread(
                tenant.organization_id, payload.channel, payload.external_thread_id.strip()
            )
            if existing_thread is not None:
                return await self.get_conversation_detail(
                    tenant=tenant, conversation_id=existing_thread.id
                )

        # Resolve customer safely
        if payload.customer_id is not None:
            customer = await self._repo.get_customer_for_org(
                tenant.organization_id, payload.customer_id
            )
            if customer is None:
                raise NotFoundError("Customer not found.", code="customer_not_found")
            customer.last_seen_at = now
        elif payload.customer is not None:
            customer, cust_created = await self._repo.resolve_or_create_customer(
                organization_id=tenant.organization_id,
                now=now,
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
            if cust_created:
                self._repo.add_customer_activity(
                    organization_id=tenant.organization_id,
                    customer_id=customer.id,
                    conversation_id=None,
                    event_type="customer.created",
                    summary=f"Customer '{customer.display_name}' created via conversation.",
                    actor_user_id=tenant.actor_id,
                )
        else:
            customer, _ = await self._repo.resolve_or_create_customer(
                organization_id=tenant.organization_id,
                now=now,
                display_name="Anonymous Visitor",
                is_anonymous=True,
            )

        # Validate assignment target permissions
        assigned_user_id = payload.assigned_user_id
        assigned_role_id = payload.assigned_role_id
        if assigned_user_id is not None or assigned_role_id is not None:
            if not self._authz.has_permission(tenant.permissions, "conversations.assign"):
                raise AuthorizationError("Missing permission conversations.assign.")
            if assigned_user_id is not None:
                member_u = await self._repo.get_active_org_member_user(
                    tenant.organization_id, assigned_user_id
                )
                if member_u is None:
                    raise AppError(
                        "Target assignee is not an active member of this organization.",
                        code="invalid_assignee",
                        status_code=400,
                    )
            if assigned_role_id is not None:
                target_r = await self._repo.get_role_for_org(
                    tenant.organization_id, assigned_role_id
                )
                if target_r is None:
                    raise AppError(
                        "Target team role does not belong to this organization.",
                        code="invalid_team_role",
                        status_code=400,
                    )
        elif not self._can_read_all(tenant):
            # Scoped agent opening a conversation automatically retains ownership
            assigned_user_id = tenant.actor_id

        seq_num, ref_code = await self._repo.next_conversation_sequence(tenant.organization_id)
        is_customer_start = payload.initial_sender == "customer"
        preview = _preview_text(payload.initial_message)

        conv = Conversation(
            organization_id=tenant.organization_id,
            customer_id=customer.id,
            sequence_number=seq_num,
            reference_code=ref_code,
            subject=payload.subject or preview[:120],
            channel=payload.channel,
            status="open",
            priority=payload.priority,
            assigned_user_id=assigned_user_id,
            assigned_role_id=assigned_role_id,
            last_message_at=now,
            last_message_preview=preview,
            last_public_message_preview=preview,
            first_customer_message_at=now if is_customer_start else None,
            first_human_response_at=None,
            human_participated=(not is_customer_start),
            ai_participated=False,
            external_thread_id=payload.external_thread_id.strip()
            if payload.external_thread_id
            else None,
            custom_metadata=dict(payload.custom_metadata or {}),
            version=1,
        )
        self._session.add(conv)
        await self._session.flush()

        msg = ConversationMessage(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            message_sequence=1,
            sender_type=payload.initial_sender,
            sender_user_id=tenant.actor_id if not is_customer_start else None,
            sender_customer_id=customer.id if is_customer_start else None,
            body=payload.initial_message,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            external_message_id=payload.external_message_id,
            idempotency_key=payload.idempotency_key,
            message_metadata={},
        )
        self._session.add(msg)

        if assigned_user_id is not None or assigned_role_id is not None:
            self._session.add(
                ConversationAssignmentHistory(
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    action="assign",
                    previous_assigned_user_id=None,
                    new_assigned_user_id=assigned_user_id,
                    previous_assigned_role_id=None,
                    new_assigned_role_id=assigned_role_id,
                    assigned_by_user_id=tenant.actor_id,
                    reason="Initial assignment on conversation creation.",
                )
            )

        if payload.tag_ids:
            if not self._authz.has_permission(tenant.permissions, "conversations.manage_tags"):
                raise AuthorizationError("Missing required permission conversations.manage_tags.")
            valid_tags = await self._repo.get_tags_by_ids(tenant.organization_id, payload.tag_ids)
            if len(valid_tags) != len(set(payload.tag_ids)):
                raise NotFoundError("One or more tags do not exist.", code="tag_not_found")
            for tag in valid_tags:
                self._session.add(
                    ConversationTagLink(
                        organization_id=tenant.organization_id,
                        conversation_id=conv.id,
                        tag_id=tag.id,
                        added_by_user_id=tenant.actor_id,
                    )
                )

        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=customer.id,
            conversation_id=conv.id,
            event_type="conversation.created",
            summary=f"Conversation {ref_code} opened via {adapter.descriptor.label}.",
            actor_user_id=tenant.actor_id,
            event_metadata={"channel": payload.channel, "priority": payload.priority},
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.created",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {ref_code} created for {customer.display_name}.",
            event_metadata={"channel": payload.channel, "priority": payload.priority},
        )

        await self._session.commit()

        events = [
            inbox_realtime_broker.build_event(
                event_type="conversation.created",
                organization_id=tenant.organization_id,
                conversation_id=conv.id,
                customer_id=customer.id,
                assigned_user_id=assigned_user_id,
                payload={
                    "reference_code": ref_code,
                    "status": conv.status,
                    "priority": conv.priority,
                },
            )
        ]
        await self._publish_after_commit(events, tenant.organization_id)
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def ingest_channel_inbound(
        self,
        *,
        tenant: TenantContext,
        channel: str,
        payload: ChannelInboundMessageRequest,
    ) -> ConversationDetailResponse:
        """Channel-neutral inbound ingestion supporting idempotent retries and reopening."""
        if not self._authz.has_permission(tenant.permissions, "conversations.create"):
            raise AuthorizationError("Missing permission to ingest inbound messages.")
        adapter = get_operational_adapter(channel)
        if adapter is None:
            raise AppError(
                f"Channel '{channel}' is not connected or operational.",
                code="invalid_channel",
                status_code=400,
            )

        norm = adapter.normalize_inbound(payload.model_dump())
        now = datetime.now(UTC)

        target_conv: Conversation | None = None
        if payload.conversation_id is not None:
            target_conv = await self._repo.get_conversation_for_org(
                tenant.organization_id, payload.conversation_id
            )
            if target_conv is None:
                raise NotFoundError("Conversation not found.", code="conversation_not_found")
        elif norm.external_thread_id:
            target_conv = await self._repo.find_conversation_by_external_thread(
                tenant.organization_id, channel, norm.external_thread_id
            )

        if target_conv is None:
            create_req = ConversationCreateRequest(
                customer_id=payload.customer_id,
                customer=None
                if payload.customer_id
                else {
                    "display_name": norm.customer_name,
                    "email": norm.customer_email,
                    "phone": norm.customer_phone,
                    "external_id": norm.customer_external_id,
                    "company_name": norm.customer_company,
                },  # type: ignore[arg-type]
                subject=norm.subject,
                channel=channel,
                priority=payload.priority,
                initial_message=norm.body,
                initial_sender="customer",
                external_thread_id=norm.external_thread_id,
                external_message_id=norm.external_message_id,
                idempotency_key=norm.idempotency_key,
                custom_metadata=norm.metadata,
            )
            return await self.create_conversation(tenant=tenant, payload=create_req)

        # Existing conversation: enforce idempotency on duplicate inbound retries
        if norm.idempotency_key:
            dup = await self._repo.find_message_by_idempotency(
                tenant.organization_id, target_conv.id, norm.idempotency_key
            )
            if dup is not None:
                return await self.get_conversation_detail(
                    tenant=tenant, conversation_id=target_conv.id
                )
        if norm.external_message_id:
            dup_ext = await self._repo.find_message_by_external_id(
                tenant.organization_id, target_conv.id, norm.external_message_id
            )
            if dup_ext is not None:
                return await self.get_conversation_detail(
                    tenant=tenant, conversation_id=target_conv.id
                )

        seq = await self._repo.next_message_sequence(target_conv.id)
        msg = ConversationMessage(
            organization_id=tenant.organization_id,
            conversation_id=target_conv.id,
            message_sequence=seq,
            sender_type="customer",
            sender_customer_id=target_conv.customer_id,
            body=norm.body,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            external_message_id=norm.external_message_id,
            idempotency_key=norm.idempotency_key,
            message_metadata=norm.metadata,
        )
        self._session.add(msg)

        events: list[RealtimeEvent] = []
        preview = _preview_text(norm.body)
        target_conv.last_message_at = now
        target_conv.last_message_preview = preview
        target_conv.last_public_message_preview = preview
        if target_conv.first_customer_message_at is None:
            target_conv.first_customer_message_at = now
        target_conv.customer.last_seen_at = now

        if target_conv.status in {"resolved", "closed"}:
            target_conv.status = "open"
            target_conv.reopened_at = now
            target_conv.reopen_count = (target_conv.reopen_count or 0) + 1
            target_conv.resolved_at = None
            target_conv.closed_at = None
            target_conv.resolution_type = None
            target_conv.resolved_by_user_id = None
            await self._add_system_message(
                organization_id=tenant.organization_id,
                conversation=target_conv,
                body="Conversation automatically reopened upon customer reply.",
                actor_user_id=None,
                metadata={"trigger": "inbound_customer_reply"},
            )
            events.append(
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=target_conv.id,
                    assigned_user_id=target_conv.assigned_user_id,
                    payload={"status": "open", "trigger": "customer_reply"},
                )
            )
        elif target_conv.status == "pending":
            target_conv.status = "open"

        target_conv.version += 1
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=target_conv.customer_id,
            conversation_id=target_conv.id,
            event_type="message.received",
            summary=f"Inbound message received on {target_conv.reference_code}.",
            actor_user_id=None,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.message_received",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=target_conv.id,
            summary=f"Inbound customer message on {target_conv.reference_code}.",
        )
        await self._session.commit()

        events.append(
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=tenant.organization_id,
                conversation_id=target_conv.id,
                customer_id=target_conv.customer_id,
                assigned_user_id=target_conv.assigned_user_id,
                visibility="public",
                payload={"sender_type": "customer", "message_id": str(msg.id)},
            )
        )
        await self._publish_after_commit(events, tenant.organization_id)
        return await self.get_conversation_detail(tenant=tenant, conversation_id=target_conv.id)

    # ------------------------------------------------------------------
    # Messages & Internal Notes
    # ------------------------------------------------------------------

    async def send_reply(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: MessageCreateRequest,
        header_idempotency_key: str | None = None,
    ) -> ConversationMessageItem:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="reply"
        )
        idem = payload.idempotency_key or (
            header_idempotency_key.strip() if header_idempotency_key else None
        )
        if idem:
            existing = await self._repo.find_message_by_idempotency(
                tenant.organization_id, conv.id, idem
            )
            if existing is not None:
                users_map = await self._repo.resolve_users_map(
                    {existing.sender_user_id} if existing.sender_user_id else set()
                )
                return self._hydrate_messages(
                    [existing], users_map=users_map, customer_name=conv.customer.display_name
                )[0]

        adapter = get_operational_adapter(conv.channel)
        if adapter is None:
            raise AppError(
                f"Channel '{conv.channel}' cannot deliver outbound replies.",
                code="channel_unavailable",
                status_code=400,
            )

        now = datetime.now(UTC)
        seq = await self._repo.next_message_sequence(conv.id)
        msg = ConversationMessage(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            message_sequence=seq,
            sender_type="agent",
            sender_user_id=tenant.actor_id,
            body=payload.body,
            content_format=payload.content_format,
            visibility="public",
            delivery_status="pending",
            idempotency_key=idem,
            message_metadata=dict(payload.metadata or {}),
        )
        self._session.add(msg)
        await self._session.flush()

        delivery = await adapter.deliver_outbound_reply(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            message_id=msg.id,
            visibility="public",
            body=payload.body,
            external_thread_id=conv.external_thread_id,
        )
        msg.delivery_status = delivery.delivery_status
        msg.external_message_id = delivery.external_message_id

        preview = _preview_text(payload.body)
        conv.last_message_at = now
        conv.last_message_preview = preview
        conv.last_public_message_preview = preview
        conv.human_participated = True
        if conv.first_customer_message_at is not None and conv.first_human_response_at is None:
            conv.first_human_response_at = now
        conv.version += 1

        if payload.source_ai_draft_id is not None:
            ai_draft: ConversationAIDraft | None = await self._repo.get_ai_draft_for_org(
                tenant.organization_id, conv.id, payload.source_ai_draft_id
            )
            if ai_draft is not None and ai_draft.status == "generated":
                draft_norm = " ".join((ai_draft.suggested_reply or "").split())
                sent_norm = " ".join(payload.body.split())
                ai_draft.sent_message_id = msg.id
                ai_draft.sent_at = now
                ai_draft.edited_before_send = draft_norm != sent_norm
                msg.message_metadata = {
                    **dict(msg.message_metadata or {}),
                    "source_ai_draft_id": str(ai_draft.id),
                    "edited_from_ai_draft": ai_draft.edited_before_send,
                }
                self._onb_repo.add_operational_event(
                    organization_id=tenant.organization_id,
                    event_type="conversation.ai_draft_sent",
                    category="ai",
                    outcome="success",
                    actor_user_id=tenant.actor_id,
                    subject_type="conversation",
                    subject_id=conv.id,
                    summary=f"Human agent sent AI-assisted reply on {conv.reference_code}.",
                    event_metadata={
                        "draft_id": str(ai_draft.id),
                        "edited_before_send": ai_draft.edited_before_send,
                    },
                )

        # Sending an outbound reply confirms the sending actor read through this message
        await self._repo.upsert_read_state(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            user_id=tenant.actor_id,
            last_read_sequence=seq,
            now=now,
        )

        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="agent.reply_sent",
            summary=f"Agent replied to conversation {conv.reference_code}.",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.reply_sent",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Human agent reply sent on {conv.reference_code}.",
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="message.created",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    customer_id=conv.customer_id,
                    assigned_user_id=conv.assigned_user_id,
                    visibility="public",
                    payload={"sender_type": "agent", "message_id": str(msg.id)},
                )
            ],
            tenant.organization_id,
        )
        users_map = await self._repo.resolve_users_map({tenant.actor_id})
        return self._hydrate_messages(
            [msg], users_map=users_map, customer_name=conv.customer.display_name
        )[0]

    async def add_internal_note(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: MessageCreateRequest,
        header_idempotency_key: str | None = None,
    ) -> ConversationMessageItem:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="internal_note"
        )
        idem = payload.idempotency_key or (
            header_idempotency_key.strip() if header_idempotency_key else None
        )
        if idem:
            existing = await self._repo.find_message_by_idempotency(
                tenant.organization_id, conv.id, idem
            )
            if existing is not None:
                users_map = await self._repo.resolve_users_map(
                    {existing.sender_user_id} if existing.sender_user_id else set()
                )
                return self._hydrate_messages(
                    [existing], users_map=users_map, customer_name=conv.customer.display_name
                )[0]

        now = datetime.now(UTC)
        seq = await self._repo.next_message_sequence(conv.id)
        msg = ConversationMessage(
            organization_id=tenant.organization_id,
            conversation_id=conv.id,
            message_sequence=seq,
            sender_type="agent",
            sender_user_id=tenant.actor_id,
            body=payload.body,
            content_format=payload.content_format,
            visibility="internal",
            delivery_status="delivered",
            idempotency_key=idem,
            message_metadata=dict(payload.metadata or {}),
        )
        self._session.add(msg)

        # NEVER update last_public_message_preview or first_human_response_at for internal notes!
        conv.last_message_at = now
        conv.last_message_preview = f"[Note] {_preview_text(payload.body)}"[:280]
        conv.version += 1

        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.internal_note_added",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Internal note added to {conv.reference_code}.",
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="message.created",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    customer_id=conv.customer_id,
                    assigned_user_id=conv.assigned_user_id,
                    visibility="internal",
                    payload={"sender_type": "agent", "message_id": str(msg.id)},
                )
            ],
            tenant.organization_id,
        )
        users_map = await self._repo.resolve_users_map({tenant.actor_id})
        return self._hydrate_messages(
            [msg], users_map=users_map, customer_name=conv.customer.display_name
        )[0]

    # ------------------------------------------------------------------
    # Assignment, Lifecycle Transitions, Escalation & Tags
    # ------------------------------------------------------------------

    async def assign_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationAssignRequest,
    ) -> ConversationDetailResponse:
        conv = await self._repo.get_conversation_for_org(tenant.organization_id, conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")

        is_reassignment = conv.assigned_user_id is not None or conv.assigned_role_id is not None
        required_action = "reassign" if is_reassignment else "assign"
        await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action=required_action
        )

        if payload.assigned_user_id is None and payload.assigned_role_id is None:
            raise AppError(
                "Provide assigned_user_id or assigned_role_id to assign.",
                code="invalid_assignment_payload",
                status_code=400,
            )

        if payload.assigned_user_id is not None:
            user = await self._repo.get_active_org_member_user(
                tenant.organization_id, payload.assigned_user_id
            )
            if user is None:
                raise AppError(
                    "Target assignee must be an active member of this organization.",
                    code="invalid_assignee",
                    status_code=400,
                )

        if payload.assigned_role_id is not None:
            role = await self._repo.get_role_for_org(
                tenant.organization_id, payload.assigned_role_id
            )
            if role is None:
                raise AppError(
                    "Target team role does not exist in this organization.",
                    code="invalid_team_role",
                    status_code=400,
                )

        _bump_version(conv, payload.expected_version)

        prev_user = conv.assigned_user_id
        prev_role = conv.assigned_role_id
        conv.assigned_user_id = payload.assigned_user_id
        if "assigned_role_id" in payload.model_fields_set:
            conv.assigned_role_id = payload.assigned_role_id

        action_name = "reassign" if is_reassignment else "assign"
        self._session.add(
            ConversationAssignmentHistory(
                organization_id=tenant.organization_id,
                conversation_id=conv.id,
                action=action_name,
                previous_assigned_user_id=prev_user,
                new_assigned_user_id=conv.assigned_user_id,
                previous_assigned_role_id=prev_role,
                new_assigned_role_id=conv.assigned_role_id,
                assigned_by_user_id=tenant.actor_id,
                reason=payload.reason,
            )
        )
        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body=f"Conversation {action_name}ed."
            + (f" Reason: {payload.reason}" if payload.reason else ""),
            actor_user_id=tenant.actor_id,
            metadata={"action": action_name},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.assigned",
            summary=f"Assignment updated on {conv.reference_code} ({action_name}).",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.assigned",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} {action_name}ed.",
            event_metadata={"action": action_name},
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.assigned",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    previous_assigned_user_id=prev_user,
                    payload={"action": action_name},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def unassign_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationUnassignRequest,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="reassign"
        )
        _bump_version(conv, payload.expected_version)

        prev_user = conv.assigned_user_id
        prev_role = conv.assigned_role_id
        if payload.unassign_user:
            conv.assigned_user_id = None
        if payload.unassign_team:
            conv.assigned_role_id = None

        self._session.add(
            ConversationAssignmentHistory(
                organization_id=tenant.organization_id,
                conversation_id=conv.id,
                action="unassign",
                previous_assigned_user_id=prev_user,
                new_assigned_user_id=conv.assigned_user_id,
                previous_assigned_role_id=prev_role,
                new_assigned_role_id=conv.assigned_role_id,
                assigned_by_user_id=tenant.actor_id,
                reason=payload.reason,
            )
        )
        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body="Conversation unassigned."
            + (f" Reason: {payload.reason}" if payload.reason else ""),
            actor_user_id=tenant.actor_id,
            metadata={"action": "unassign"},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.unassigned",
            summary=f"Conversation {conv.reference_code} returned to unassigned queue.",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.unassigned",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} unassigned.",
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.assigned",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=None,
                    previous_assigned_user_id=prev_user,
                    payload={"action": "unassign"},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def get_assignment_history(
        self, *, tenant: TenantContext, conversation_id: UUID
    ) -> ConversationAssignmentHistoryResponse:
        await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="read"
        )
        rows = await self._repo.list_assignment_history(tenant.organization_id, conversation_id)
        user_ids = {
            uid
            for h in rows
            for uid in (h.previous_assigned_user_id, h.new_assigned_user_id, h.assigned_by_user_id)
            if uid is not None
        }
        role_ids = {
            rid
            for h in rows
            for rid in (h.previous_assigned_role_id, h.new_assigned_role_id)
            if rid is not None
        }
        users_map = await self._repo.resolve_users_map(user_ids)
        roles_map = await self._repo.resolve_roles_map(role_ids)
        return ConversationAssignmentHistoryResponse(
            conversation_id=conversation_id,
            items=self._hydrate_assignment_history(rows, users_map=users_map, roles_map=roles_map),
        )

    async def update_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationUpdateRequest,
    ) -> ConversationDetailResponse:
        # Updating status/priority requires reply or resolve permissions on the thread
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="reply"
        )
        _bump_version(conv, payload.expected_version)

        events: list[RealtimeEvent] = []
        fields_set = payload.model_fields_set

        if "subject" in fields_set and payload.subject is not None:
            conv.subject = payload.subject.strip() or conv.subject

        if "status" in fields_set and payload.status is not None and payload.status != conv.status:
            if conv.status in {"resolved", "closed"}:
                raise ConflictError(
                    "Resolved or closed conversations must be explicitly reopened via /reopen.",
                    code="invalid_status_transition",
                )
            old_status = conv.status
            conv.status = payload.status
            await self._add_system_message(
                organization_id=tenant.organization_id,
                conversation=conv,
                body=f"Status changed from {old_status} to {conv.status}.",
                actor_user_id=tenant.actor_id,
                metadata={"from": old_status, "to": conv.status},
            )
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="conversation.status_changed",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="conversation",
                subject_id=conv.id,
                summary=f"{conv.reference_code} status changed to {conv.status}.",
            )
            events.append(
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={"from": old_status, "to": conv.status},
                )
            )

        if (
            "priority" in fields_set
            and payload.priority is not None
            and payload.priority != conv.priority
        ):
            old_prio = conv.priority
            conv.priority = payload.priority
            await self._add_system_message(
                organization_id=tenant.organization_id,
                conversation=conv,
                body=f"Priority changed from {old_prio} to {conv.priority}.",
                actor_user_id=tenant.actor_id,
                metadata={"from": old_prio, "to": conv.priority},
            )
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="conversation.priority_changed",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="conversation",
                subject_id=conv.id,
                summary=f"{conv.reference_code} priority changed to {conv.priority}.",
            )
            events.append(
                inbox_realtime_broker.build_event(
                    event_type="conversation.priority_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={"from": old_prio, "to": conv.priority},
                )
            )

        if "custom_metadata" in fields_set and payload.custom_metadata is not None:
            conv.custom_metadata = dict(payload.custom_metadata)

        await self._session.commit()
        await self._publish_after_commit(events, tenant.organization_id)
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def resolve_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationResolveRequest,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="resolve"
        )
        if conv.status == "resolved":
            raise ConflictError(
                "Conversation is already resolved.",
                code="conversation_already_resolved",
            )
        if payload.resolution_type == "ai_verified" and (
            not conv.ai_participated or conv.human_participated
        ):
            raise ConflictError(
                "Conversation cannot be attributed as ai_verified when human replies occurred "
                "or no verified AI participation occurred.",
                code="invalid_ai_resolution",
            )

        _bump_version(conv, payload.expected_version)
        now = datetime.now(UTC)
        conv.status = "resolved"
        conv.resolved_at = now
        conv.closed_at = now
        conv.resolution_type = payload.resolution_type
        conv.resolved_by_user_id = tenant.actor_id

        note_suffix = f" Note: {payload.resolution_note.strip()}" if payload.resolution_note else ""
        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body=f"Conversation resolved ({payload.resolution_type}).{note_suffix}",
            actor_user_id=tenant.actor_id,
            metadata={"resolution_type": payload.resolution_type},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.resolved",
            summary=f"{conv.reference_code} marked resolved ({payload.resolution_type}).",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.resolved",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} resolved ({payload.resolution_type}).",
            event_metadata={"resolution_type": payload.resolution_type},
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={"status": "resolved", "resolution_type": payload.resolution_type},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def close_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationCloseRequest,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="close"
        )
        if conv.status == "closed":
            raise ConflictError(
                "Conversation is already closed.",
                code="conversation_already_closed",
            )

        _bump_version(conv, payload.expected_version)
        now = datetime.now(UTC)
        conv.status = "closed"
        conv.closed_at = now

        reason_suffix = f" Reason: {payload.reason.strip()}" if payload.reason else ""
        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body=f"Conversation closed.{reason_suffix}",
            actor_user_id=tenant.actor_id,
            metadata={"action": "close", "reason": payload.reason},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.closed",
            summary=f"{conv.reference_code} marked closed.",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.closed",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} closed.",
            event_metadata={"reason": payload.reason},
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={"status": "closed"},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def reopen_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationReopenRequest,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="reopen"
        )
        if conv.status not in {"resolved", "closed"}:
            raise ConflictError(
                "Only resolved or closed conversations can be reopened.",
                code="invalid_status_transition",
            )
        _bump_version(conv, payload.expected_version)

        now = datetime.now(UTC)
        if conv.status in {"resolved", "closed"}:
            conv.status = "open"
            conv.reopened_at = now
            conv.reopen_count = (conv.reopen_count or 0) + 1
            conv.closed_at = None
            conv.resolved_at = None
        conv.resolution_type = None
        conv.resolved_by_user_id = None

        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body="Conversation reopened."
            + (f" Reason: {payload.reason.strip()}" if payload.reason else ""),
            actor_user_id=tenant.actor_id,
            metadata={"reason": payload.reason},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.reopened",
            summary=f"Conversation {conv.reference_code} reopened.",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.reopened",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} reopened.",
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    payload={"status": "open", "reopened": True},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def escalate_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationEscalateRequest,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="reply"
        )
        _bump_version(conv, payload.expected_version)
        now = datetime.now(UTC)
        prev_user = conv.assigned_user_id
        prev_role = conv.assigned_role_id

        if payload.assigned_user_id is not None or payload.assigned_role_id is not None:
            needed = "conversations.reassign" if prev_user or prev_role else "conversations.assign"
            if not self._authz.has_permission(tenant.permissions, needed):
                raise AuthorizationError(
                    f"Missing required permission {needed} for target routing."
                )
            if payload.assigned_user_id is not None:
                u = await self._repo.get_active_org_member_user(
                    tenant.organization_id, payload.assigned_user_id
                )
                if u is None:
                    raise AppError(
                        "Invalid target assignee.", code="invalid_assignee", status_code=400
                    )
                conv.assigned_user_id = payload.assigned_user_id
            if payload.assigned_role_id is not None:
                r = await self._repo.get_role_for_org(
                    tenant.organization_id, payload.assigned_role_id
                )
                if r is None:
                    raise AppError(
                        "Invalid target role.", code="invalid_team_role", status_code=400
                    )
                conv.assigned_role_id = payload.assigned_role_id
            self._session.add(
                ConversationAssignmentHistory(
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    action="reassign" if prev_user or prev_role else "assign",
                    previous_assigned_user_id=prev_user,
                    new_assigned_user_id=conv.assigned_user_id,
                    previous_assigned_role_id=prev_role,
                    new_assigned_role_id=conv.assigned_role_id,
                    assigned_by_user_id=tenant.actor_id,
                    reason=f"Escalated: {payload.reason}",
                )
            )

        conv.is_escalated = True
        conv.escalated_at = now
        conv.escalation_reason = payload.reason
        conv.escalated_by_user_id = tenant.actor_id
        if conv.status == "pending":
            conv.status = "open"
        if payload.priority is not None:
            conv.priority = payload.priority

        await self._add_system_message(
            organization_id=tenant.organization_id,
            conversation=conv,
            body=f"Conversation escalated to human review. Reason: {payload.reason}",
            actor_user_id=tenant.actor_id,
            metadata={"reason": payload.reason},
        )
        self._repo.add_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.escalated",
            summary=f"Conversation {conv.reference_code} escalated.",
            actor_user_id=tenant.actor_id,
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.escalated",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Conversation {conv.reference_code} escalated.",
        )
        await self._session.commit()

        await self._publish_after_commit(
            [
                inbox_realtime_broker.build_event(
                    event_type="conversation.escalated",
                    organization_id=tenant.organization_id,
                    conversation_id=conv.id,
                    assigned_user_id=conv.assigned_user_id,
                    previous_assigned_user_id=prev_user,
                    payload={"is_escalated": True, "priority": conv.priority},
                )
            ],
            tenant.organization_id,
        )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    # ------------------------------------------------------------------
    # Tags Management
    # ------------------------------------------------------------------

    async def list_tags(self, *, tenant: TenantContext) -> ConversationTagsListResponse:
        if not self._can_read_inbox(tenant):
            raise AuthorizationError("Missing permission to view conversation tags.")
        tags = await self._repo.list_tags_for_org(tenant.organization_id)
        return ConversationTagsListResponse(
            tags=[ConversationTagItem.model_validate(t) for t in tags]
        )

    async def create_tag(
        self,
        *,
        tenant: TenantContext,
        payload: ConversationTagCreateRequest,
    ) -> ConversationTagItem:
        if not self._authz.has_permission(tenant.permissions, "conversations.manage_tags"):
            raise AuthorizationError("Missing required permission conversations.manage_tags.")
        slug = _slugify(payload.name)
        existing = await self._session.scalar(
            select(ConversationTag)
            .where(
                ConversationTag.organization_id == tenant.organization_id,
                ConversationTag.slug == slug,
            )
            .limit(1)
        )
        if existing is not None:
            raise ConflictError(
                f"Tag '{payload.name}' already exists in this workspace.",
                code="tag_already_exists",
            )
        tag = ConversationTag(
            organization_id=tenant.organization_id,
            name=payload.name,
            slug=slug,
            color=payload.color,
            description=payload.description,
            created_by_user_id=tenant.actor_id,
        )
        self._session.add(tag)
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.tag_created",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation_tag",
            subject_id=tag.id,
            summary=f"Created tag '{tag.name}'.",
        )
        await self._session.commit()
        await self._session.refresh(tag)
        return ConversationTagItem.model_validate(tag)

    async def add_tags_to_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        tag_ids: list[UUID],
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="manage_tags"
        )
        tags = await self._repo.get_tags_by_ids(tenant.organization_id, tag_ids)
        if len(tags) != len(set(tag_ids)):
            raise NotFoundError("One or more requested tags were not found.", code="tag_not_found")

        existing_tag_ids = {link.tag_id for link in conv.tag_links}
        added_names: list[str] = []
        for tag in tags:
            if tag.id not in existing_tag_ids:
                self._session.add(
                    ConversationTagLink(
                        organization_id=tenant.organization_id,
                        conversation_id=conv.id,
                        tag_id=tag.id,
                        added_by_user_id=tenant.actor_id,
                    )
                )
                added_names.append(tag.name)

        if added_names:
            conv.version += 1
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="conversation.tags_added",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="conversation",
                subject_id=conv.id,
                summary=f"Added tag(s) {', '.join(added_names)} to {conv.reference_code}.",
            )
            await self._session.commit()
            await self._publish_after_commit(
                [
                    inbox_realtime_broker.build_event(
                        event_type="conversation.tags_updated",
                        organization_id=tenant.organization_id,
                        conversation_id=conv.id,
                        assigned_user_id=conv.assigned_user_id,
                        payload={"added": added_names},
                    )
                ],
                tenant.organization_id,
            )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)

    async def remove_tag_from_conversation(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        tag_id: UUID,
    ) -> ConversationDetailResponse:
        conv = await self._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="manage_tags"
        )
        res = await self._session.execute(
            delete(ConversationTagLink).where(
                ConversationTagLink.organization_id == tenant.organization_id,
                ConversationTagLink.conversation_id == conv.id,
                ConversationTagLink.tag_id == tag_id,
            )
        )
        if res.rowcount:  # type: ignore[attr-defined]
            conv.version += 1
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="conversation.tag_removed",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="conversation",
                subject_id=conv.id,
                summary=f"Removed tag from {conv.reference_code}.",
            )
            await self._session.commit()
            await self._publish_after_commit(
                [
                    inbox_realtime_broker.build_event(
                        event_type="conversation.tags_updated",
                        organization_id=tenant.organization_id,
                        conversation_id=conv.id,
                        assigned_user_id=conv.assigned_user_id,
                        payload={"removed_tag_id": str(tag_id)},
                    )
                ],
                tenant.organization_id,
            )
        return await self.get_conversation_detail(tenant=tenant, conversation_id=conv.id)
