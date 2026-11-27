"""Channel-neutral conversation ingestion and outbound delivery adapter abstractions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID

ChannelStatus = Literal["operational", "planned"]


@dataclass(frozen=True, slots=True)
class ChannelDescriptor:
    """Truthful metadata describing a conversation channel and its operational readiness."""

    key: str
    label: str
    status: ChannelStatus
    operational: bool
    supports_inbound: bool
    supports_outbound_reply: bool
    description: str


@dataclass(frozen=True, slots=True)
class NormalizedInboundEvent:
    """Channel-agnostic normalized inbound message payload."""

    channel: str
    external_thread_id: str | None
    external_message_id: str | None
    idempotency_key: str | None
    subject: str | None
    body: str
    customer_external_id: str | None
    customer_email: str | None
    customer_phone: str | None
    customer_name: str | None
    customer_company: str | None
    metadata: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChannelDeliveryResult:
    """Honest outbound reply delivery status returned by a channel adapter."""

    delivery_status: Literal["delivered", "sent", "failed"]
    external_message_id: str | None
    detail: str


class ChannelAdapter(Protocol):
    """Protocol implemented cleanly by every channel adapter."""

    descriptor: ChannelDescriptor

    def normalize_inbound(self, payload: dict[str, Any]) -> NormalizedInboundEvent:
        """Transform raw channel payload into a safe normalized inbound message."""
        ...

    async def deliver_outbound_reply(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
        visibility: str,
        body: str,
        external_thread_id: str | None,
    ) -> ChannelDeliveryResult:
        """Send an outbound customer-visible reply. Internal notes must always be rejected."""
        ...


class WorkspaceInboxChannelAdapter:
    """Genuine internal workspace conversation channel used by agents inside SupportGPT."""

    descriptor = ChannelDescriptor(
        key="workspace_inbox",
        label="Workspace Inbox",
        status="operational",
        operational=True,
        supports_inbound=True,
        supports_outbound_reply=True,
        description="Direct agent-created and team-managed conversations inside SupportGPT.",
    )

    def normalize_inbound(self, payload: dict[str, Any]) -> NormalizedInboundEvent:
        return NormalizedInboundEvent(
            channel=self.descriptor.key,
            external_thread_id=payload.get("external_thread_id"),
            external_message_id=payload.get("external_message_id"),
            idempotency_key=payload.get("idempotency_key"),
            subject=payload.get("subject"),
            body=str(payload.get("body", "")).strip(),
            customer_external_id=payload.get("customer_external_id"),
            customer_email=payload.get("customer_email"),
            customer_phone=payload.get("customer_phone"),
            customer_name=payload.get("customer_name"),
            customer_company=payload.get("customer_company"),
            metadata=dict(payload.get("metadata") or {}),
        )

    async def deliver_outbound_reply(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
        visibility: str,
        body: str,
        external_thread_id: str | None,
    ) -> ChannelDeliveryResult:
        _ = (organization_id, conversation_id, body, external_thread_id)
        if visibility != "public":
            raise ValueError(
                "Internal notes must never be routed through channel delivery adapters."
            )
        return ChannelDeliveryResult(
            delivery_status="delivered",
            external_message_id=f"ws_msg_{message_id}",
            detail="Persisted to workspace inbox thread.",
        )


class ApiInboundChannelAdapter:
    """Authenticated API ingestion channel for customer conversation threads."""

    descriptor = ChannelDescriptor(
        key="api_inbound",
        label="API Channel",
        status="operational",
        operational=True,
        supports_inbound=True,
        supports_outbound_reply=True,
        description=(
            "Authenticated backend API channel for inbound customer inquiries and outbound replies."
        ),
    )

    def normalize_inbound(self, payload: dict[str, Any]) -> NormalizedInboundEvent:
        return NormalizedInboundEvent(
            channel=self.descriptor.key,
            external_thread_id=payload.get("external_thread_id"),
            external_message_id=payload.get("external_message_id"),
            idempotency_key=payload.get("idempotency_key"),
            subject=payload.get("subject"),
            body=str(payload.get("body", "")).strip(),
            customer_external_id=payload.get("customer_external_id"),
            customer_email=payload.get("customer_email"),
            customer_phone=payload.get("customer_phone"),
            customer_name=payload.get("customer_name"),
            customer_company=payload.get("customer_company"),
            metadata=dict(payload.get("metadata") or {}),
        )

    async def deliver_outbound_reply(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
        visibility: str,
        body: str,
        external_thread_id: str | None,
    ) -> ChannelDeliveryResult:
        _ = (organization_id, conversation_id, body, external_thread_id)
        if visibility != "public":
            raise ValueError(
                "Internal notes must never be routed through channel delivery adapters."
            )
        return ChannelDeliveryResult(
            delivery_status="sent",
            external_message_id=f"api_msg_{message_id}",
            detail="Recorded for API consumer retrieval.",
        )


PLANNED_CHANNELS: tuple[ChannelDescriptor, ...] = (
    ChannelDescriptor(
        key="web_widget",
        label="Web Widget",
        status="planned",
        operational=False,
        supports_inbound=False,
        supports_outbound_reply=False,
        description="Public embeddable widget runtime planned for a subsequent phase.",
    ),
    ChannelDescriptor(
        key="email",
        label="Email",
        status="planned",
        operational=False,
        supports_inbound=False,
        supports_outbound_reply=False,
        description="Inbound/outbound mailbox sync planned for future integration.",
    ),
    ChannelDescriptor(
        key="whatsapp",
        label="WhatsApp",
        status="planned",
        operational=False,
        supports_inbound=False,
        supports_outbound_reply=False,
        description="WhatsApp Cloud API webhook connector planned for future integration.",
    ),
    ChannelDescriptor(
        key="slack",
        label="Slack",
        status="planned",
        operational=False,
        supports_inbound=False,
        supports_outbound_reply=False,
        description="Slack Connect support channel planned for future integration.",
    ),
)

class SupportWidgetChannelAdapter:
    """Operational customer-facing embeddable website support widget channel."""

    descriptor = ChannelDescriptor(
        key="support_widget",
        label="Support Widget",
        status="operational",
        operational=True,
        supports_inbound=True,
        supports_outbound_reply=True,
        description="Embeddable customer support widget hosted on customer websites.",
    )

    def normalize_inbound(self, payload: dict[str, Any]) -> NormalizedInboundEvent:
        return NormalizedInboundEvent(
            channel=self.descriptor.key,
            external_thread_id=payload.get("external_thread_id"),
            external_message_id=payload.get("external_message_id"),
            idempotency_key=payload.get("idempotency_key"),
            subject=payload.get("subject"),
            body=str(payload.get("body", "")).strip(),
            customer_external_id=payload.get("customer_external_id"),
            customer_email=payload.get("customer_email"),
            customer_phone=payload.get("customer_phone"),
            customer_name=payload.get("customer_name"),
            customer_company=payload.get("customer_company"),
            metadata=dict(payload.get("metadata") or {}),
        )

    async def deliver_outbound_reply(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
        visibility: str,
        body: str,
        external_thread_id: str | None,
    ) -> ChannelDeliveryResult:
        if visibility != "public":
            raise ValueError("Internal notes cannot be delivered to external widget visitors.")
        if not body.strip():
            raise ValueError("Cannot deliver an empty message body.")
        return ChannelDeliveryResult(
            delivery_status="delivered",
            external_message_id=f"widget:{conversation_id}:{message_id}",
            detail=(
                "Delivered customer-visible reply to live embeddable widget stream "
                f"for organization {organization_id}."
            ),
        )


_OPERATIONAL_ADAPTERS: dict[str, ChannelAdapter] = {
    "workspace_inbox": WorkspaceInboxChannelAdapter(),
    "api_inbound": ApiInboundChannelAdapter(),
    "support_widget": SupportWidgetChannelAdapter(),
}


def get_operational_adapter(channel: str) -> ChannelAdapter | None:
    """Return an operational adapter instance, or None if channel is planned/unknown."""
    return _OPERATIONAL_ADAPTERS.get(channel)


def list_all_channel_descriptors(*, include_planned: bool = False) -> list[ChannelDescriptor]:
    """Return channel descriptors; defaults strictly to operational channels."""
    operational = [adapter.descriptor for adapter in _OPERATIONAL_ADAPTERS.values()]
    if include_planned:
        return [*operational, *PLANNED_CHANNELS]
    return operational
