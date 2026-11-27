"""Tenant-isolated, permission-scoped Server-Sent Events (SSE) and Redis Pub/Sub broker."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import TenantContext
from app.db.redis import get_redis, init_redis
from app.models.inbox import Conversation
from app.repositories.rbac_repository import RbacRepository
from app.services.authorization_service import AuthorizationService, ResourceContext

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RealtimeEvent:
    """Typed tenant-scoped real-time inbox event."""

    event_id: str
    event_type: str
    organization_id: str
    occurred_at: str
    conversation_id: str | None = None
    customer_id: str | None = None
    assigned_user_id: str | None = None
    previous_assigned_user_id: str | None = None
    visibility: str = "public"
    payload: dict[str, Any] | None = None


def _channel_for_org(organization_id: UUID | str) -> str:
    return f"supportgpt:realtime:org:{organization_id}"


class InboxRealtimeBroker:
    """Publishes and filters real-time inbox events via Redis Pub/Sub with in-memory fallback."""

    def __init__(self) -> None:
        self._local_subscribers: dict[str, set[asyncio.Queue[RealtimeEvent]]] = defaultdict(set)

    @staticmethod
    def build_event(
        *,
        event_type: str,
        organization_id: UUID,
        conversation_id: UUID | None = None,
        customer_id: UUID | None = None,
        assigned_user_id: UUID | None = None,
        previous_assigned_user_id: UUID | None = None,
        visibility: str = "public",
        payload: dict[str, Any] | None = None,
    ) -> RealtimeEvent:
        return RealtimeEvent(
            event_id=str(uuid4()),
            event_type=event_type,
            organization_id=str(organization_id),
            occurred_at=datetime.now(UTC).isoformat(),
            conversation_id=str(conversation_id) if conversation_id else None,
            customer_id=str(customer_id) if customer_id else None,
            assigned_user_id=str(assigned_user_id) if assigned_user_id else None,
            previous_assigned_user_id=(
                str(previous_assigned_user_id) if previous_assigned_user_id else None
            ),
            visibility=visibility,
            payload=payload or {},
        )

    async def inspect_transport(self, settings: Settings) -> dict[str, Any]:
        """Inspect actual real-time transport availability without claiming unavailable infra."""
        if not settings.REDIS_URL:
            return {
                "sse_enabled": True,
                "transport": "sse_in_memory",
                "redis_status": "not_configured",
                "fallback_mode": "in_process_pubsub_and_client_polling",
                "detail": "Using single-node SSE event stream; Redis Pub/Sub not configured.",
            }
        client = get_redis() or init_redis(settings)
        if client is None:
            return {
                "sse_enabled": True,
                "transport": "sse_in_memory",
                "redis_status": "unavailable",
                "fallback_mode": "in_process_pubsub_and_client_polling",
                "detail": (
                    "Redis client unavailable; degraded to single-node SSE + polling fallback."
                ),
            }
        try:
            async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
                pong = await client.ping()
            if pong:
                return {
                    "sse_enabled": True,
                    "transport": "sse_redis_pubsub",
                    "redis_status": "healthy",
                    "fallback_mode": "polling_on_disconnect",
                    "detail": "Multi-worker Redis Pub/Sub SSE streaming is operational.",
                }
        except Exception as exc:
            logger.warning("realtime_redis_probe_failed", error=type(exc).__name__)
        return {
            "sse_enabled": True,
            "transport": "sse_in_memory",
            "redis_status": "unavailable",
            "fallback_mode": "in_process_pubsub_and_client_polling",
            "detail": (
                "Redis unreachable; SSE operating via in-process broadcaster + polling fallback."
            ),
        }

    async def publish(self, event: RealtimeEvent, settings: Settings) -> str:
        """Broadcast event to local subscribers and Redis Pub/Sub (if healthy)."""
        org_key = event.organization_id
        for queue in list(self._local_subscribers.get(org_key, ())):
            with suppress(asyncio.QueueFull):
                queue.put_nowait(event)

        if settings.REDIS_URL:
            client = get_redis() or init_redis(settings)
            if client is not None:
                try:
                    async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
                        await client.publish(
                            _channel_for_org(org_key),
                            json.dumps(asdict(event)),
                        )
                    return "redis_pubsub"
                except Exception as exc:
                    logger.warning("realtime_redis_publish_failed", error=type(exc).__name__)
        return "in_memory"

    @staticmethod
    async def is_event_authorized(
        *,
        db: AsyncSession,
        tenant: TenantContext,
        event: RealtimeEvent,
    ) -> bool:
        """Enforce tenant, internal-note visibility, and conversation-level RBAC before delivery."""
        if event.organization_id != str(tenant.organization_id):
            return False

        # Validate active membership is still valid on live DB
        rbac_repo = RbacRepository(db)
        membership = await rbac_repo.get_membership_for_user_in_organization(
            user_id=tenant.actor_id,
            organization_id=tenant.organization_id,
        )
        if membership is None or membership.status != "active":
            return False

        perms = AuthorizationService.resolve_organization_permissions(membership)
        if event.visibility == "internal" and "conversations.internal_note" not in perms:
            return False

        if event.conversation_id is None:
            return "customers.read" in perms or "customers.read_all" in perms

        if not AuthorizationService.has_any_permission(
            perms, ("conversations.read", "conversations.read_all", "conversations.read_assigned")
        ):
            return False

        try:
            conv_uuid = UUID(event.conversation_id)
        except ValueError:
            return False

        conv = await db.get(Conversation, conv_uuid)
        if conv is None or conv.organization_id != tenant.organization_id:
            return False

        assigned_ids: frozenset[UUID] = (
            frozenset({conv.assigned_user_id}) if conv.assigned_user_id else frozenset()
        )
        # Also allow previous assignee to get the unassignment signal cleanly without message leak
        if (
            event.event_type == "conversation.assigned"
            and event.previous_assigned_user_id == str(tenant.actor_id)
            and "conversations.read_assigned" in perms
        ):
            return True

        decision = await AuthorizationService(db).evaluate_resource_access(
            actor_user_id=tenant.actor_id,
            actor_membership=membership,
            tenant=tenant,
            resource=ResourceContext(
                organization_id=tenant.organization_id,
                resource_type="conversations",
                action="read",
                resource_id=conv.id,
                assigned_user_ids=assigned_ids,
            ),
        )
        return decision.allowed

    async def stream_authorized_events(
        self,
        *,
        tenant: TenantContext,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        heartbeat_seconds: float = 15.0,
        max_events: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield SSE-formatted event frames strictly authorized for the caller."""
        org_key = str(tenant.organization_id)
        local_queue: asyncio.Queue[RealtimeEvent] = asyncio.Queue(maxsize=256)
        self._local_subscribers[org_key].add(local_queue)

        redis_pubsub = None
        redis_task: asyncio.Task[None] | None = None

        async def _pump_redis() -> None:
            nonlocal redis_pubsub
            client = get_redis() or init_redis(settings)
            if client is None:
                return
            try:
                redis_pubsub = client.pubsub()
                await redis_pubsub.subscribe(_channel_for_org(org_key))
                async for raw_msg in redis_pubsub.listen():
                    if raw_msg.get("type") != "message":
                        continue
                    data = raw_msg.get("data")
                    if not isinstance(data, str):
                        continue
                    parsed = json.loads(data)
                    ev = RealtimeEvent(**parsed)
                    with suppress(asyncio.QueueFull):
                        local_queue.put_nowait(ev)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("realtime_redis_subscribe_error", error=type(exc).__name__)

        transport_info = await self.inspect_transport(settings)
        if transport_info["transport"] == "sse_redis_pubsub":
            redis_task = asyncio.create_task(_pump_redis())

        seen_event_ids: set[str] = set()
        emitted = 0
        try:
            init_payload = {
                "transport": transport_info["transport"],
                "redis_status": transport_info["redis_status"],
                "organization_id": org_key,
            }
            yield f"event: connected\ndata: {json.dumps(init_payload)}\n\n"

            while max_events is None or emitted < max_events:
                try:
                    event = await asyncio.wait_for(local_queue.get(), timeout=heartbeat_seconds)
                except TimeoutError:
                    yield f": heartbeat {datetime.now(UTC).isoformat()}\n\n"
                    continue

                if event.event_id in seen_event_ids:
                    continue
                seen_event_ids.add(event.event_id)
                if len(seen_event_ids) > 1000:
                    seen_event_ids.clear()

                async with session_factory() as db:
                    allowed = await self.is_event_authorized(db=db, tenant=tenant, event=event)
                if not allowed:
                    continue

                data_str = json.dumps(asdict(event))
                yield f"id: {event.event_id}\nevent: {event.event_type}\ndata: {data_str}\n\n"
                emitted += 1
        finally:
            self._local_subscribers[org_key].discard(local_queue)
            if not self._local_subscribers[org_key]:
                self._local_subscribers.pop(org_key, None)
            if redis_task is not None:
                redis_task.cancel()
                with suppress(asyncio.CancelledError):
                    await redis_task
            if redis_pubsub is not None:
                with suppress(Exception):
                    await redis_pubsub.unsubscribe(_channel_for_org(org_key))
                    await redis_pubsub.aclose()

    async def stream_widget_visitor_events(
        self,
        *,
        organization_id: UUID,
        visitor_session_id: UUID,
        conversation_id: UUID,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        heartbeat_seconds: float = 15.0,
        max_events: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield SSE events strictly isolated to a verified visitor session and public messages."""
        from app.models.widget import WidgetVisitorSession
        from app.repositories.widget_repository import WidgetRepository

        org_key = str(organization_id)
        conv_key = str(conversation_id)
        allowed_event_types = frozenset(
            {
                "message.created",
                "conversation.escalated",
                "conversation.status_changed",
                "conversation.ticket_created",
            }
        )

        local_queue: asyncio.Queue[RealtimeEvent] = asyncio.Queue(maxsize=256)
        self._local_subscribers[org_key].add(local_queue)

        redis_pubsub = None
        redis_task: asyncio.Task[None] | None = None

        async def _pump_redis() -> None:
            nonlocal redis_pubsub
            client = get_redis() or init_redis(settings)
            if client is None:
                return
            try:
                redis_pubsub = client.pubsub()
                await redis_pubsub.subscribe(_channel_for_org(org_key))
                async for raw_msg in redis_pubsub.listen():
                    if raw_msg.get("type") != "message":
                        continue
                    data = raw_msg.get("data")
                    if not isinstance(data, str):
                        continue
                    parsed = json.loads(data)
                    ev = RealtimeEvent(**parsed)
                    with suppress(asyncio.QueueFull):
                        local_queue.put_nowait(ev)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("widget_realtime_redis_subscribe_error", error=type(exc).__name__)

        transport_info = await self.inspect_transport(settings)
        if transport_info["transport"] == "sse_redis_pubsub":
            redis_task = asyncio.create_task(_pump_redis())

        seen_event_ids: set[str] = set()
        emitted = 0
        try:
            init_payload = {
                "transport": transport_info["transport"],
                "redis_status": transport_info["redis_status"],
                "conversation_id": conv_key,
            }
            yield f"event: connected\ndata: {json.dumps(init_payload)}\n\n"

            while max_events is None or emitted < max_events:
                try:
                    event = await asyncio.wait_for(local_queue.get(), timeout=heartbeat_seconds)
                except TimeoutError:
                    yield f": heartbeat {datetime.now(UTC).isoformat()}\n\n"
                    continue

                if event.event_id in seen_event_ids:
                    continue
                seen_event_ids.add(event.event_id)
                if len(seen_event_ids) > 1000:
                    seen_event_ids.clear()

                if (
                    event.organization_id != org_key
                    or event.visibility != "public"
                    or event.conversation_id != conv_key
                    or event.event_type not in allowed_event_types
                ):
                    continue

                frame_payload: dict[str, Any] | None = None
                async with session_factory() as db:
                    w_repo = WidgetRepository(db)
                    v_session = await db.get(WidgetVisitorSession, visitor_session_id)
                    if (
                        v_session is None
                        or v_session.organization_id != organization_id
                        or v_session.status != "active"
                    ):
                        break
                    exp = v_session.expires_at
                    exp_utc = exp.replace(tzinfo=UTC) if exp.tzinfo is None else exp.astimezone(UTC)
                    if exp_utc <= datetime.now(UTC):
                        break
                    conv = await w_repo.get_visitor_conversation(
                        organization_id=organization_id,
                        visitor_session=v_session,
                        conversation_id=conversation_id,
                    )
                    if conv is None:
                        continue

                    if event.event_type == "message.created":
                        raw_msg_id = (event.payload or {}).get("message_id")
                        if not raw_msg_id:
                            continue
                        try:
                            msg_uuid = UUID(str(raw_msg_id))
                        except ValueError:
                            continue
                        msg = await w_repo.get_public_message_for_visitor(
                            organization_id=organization_id,
                            conversation_id=conv.id,
                            message_id=msg_uuid,
                        )
                        if msg is None:
                            continue
                        agent_names = await w_repo.resolve_agent_display_names(
                            {msg.sender_user_id} if msg.sender_user_id else set()
                        )
                        cfg = await w_repo.get_config_by_org(organization_id)
                        assistant_label = cfg.display_name if cfg else "Support Assistant"
                        if msg.sender_type == "agent" and msg.sender_user_id:
                            sender_label = agent_names.get(msg.sender_user_id, "Support Agent")
                        elif msg.sender_type == "ai":
                            sender_label = assistant_label
                        elif msg.sender_type == "customer":
                            sender_label = v_session.visitor_name or "You"
                        else:
                            sender_label = "Support Desk"

                        meta = dict(msg.message_metadata or {})
                        frame_payload = {
                            "event_id": event.event_id,
                            "event_type": event.event_type,
                            "conversation_id": conv_key,
                            "occurred_at": event.occurred_at,
                            "message": {
                                "id": str(msg.id),
                                "conversation_id": conv_key,
                                "message_sequence": msg.message_sequence,
                                "sender_type": msg.sender_type,
                                "sender_label": sender_label,
                                "body": msg.body,
                                "created_at": msg.created_at.isoformat(),
                                "citations": meta.get("citations") or [],
                                "ai_status": meta.get("ai_status"),
                                "can_request_human": bool(meta.get("can_request_human", False)),
                            },
                        }
                    else:
                        frame_payload = {
                            "event_id": event.event_id,
                            "event_type": event.event_type,
                            "conversation_id": conv_key,
                            "occurred_at": event.occurred_at,
                            "status": conv.status,
                            "is_escalated": conv.is_escalated,
                            "human_participated": conv.human_participated,
                        }

                if frame_payload is None:
                    continue

                data_str = json.dumps(frame_payload)
                yield f"id: {event.event_id}\nevent: {event.event_type}\ndata: {data_str}\n\n"
                emitted += 1
        finally:
            self._local_subscribers[org_key].discard(local_queue)
            if not self._local_subscribers[org_key]:
                self._local_subscribers.pop(org_key, None)
            if redis_task is not None:
                redis_task.cancel()
                with suppress(asyncio.CancelledError):
                    await redis_task
            if redis_pubsub is not None:
                with suppress(Exception):
                    await redis_pubsub.unsubscribe(_channel_for_org(org_key))
                    await redis_pubsub.aclose()


inbox_realtime_broker = InboxRealtimeBroker()
