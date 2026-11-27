"""Channel adapters for SupportGPT conversation ingestion and outbound replies."""

from app.integrations.channels.base import (
    ApiInboundChannelAdapter,
    ChannelAdapter,
    ChannelDeliveryResult,
    ChannelDescriptor,
    NormalizedInboundEvent,
    WorkspaceInboxChannelAdapter,
    get_operational_adapter,
    list_all_channel_descriptors,
)

__all__ = [
    "ApiInboundChannelAdapter",
    "ChannelAdapter",
    "ChannelDeliveryResult",
    "ChannelDescriptor",
    "NormalizedInboundEvent",
    "WorkspaceInboxChannelAdapter",
    "get_operational_adapter",
    "list_all_channel_descriptors",
]
