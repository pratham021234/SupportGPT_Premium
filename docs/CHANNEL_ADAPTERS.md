# SupportGPT Channel Adapter Architecture

**Primary code:** `apps/api/app/integrations/channels/base.py`, `apps/api/app/api/v1/conversations.py`

## 1. Channel-Neutral Ingestion & Outbound Protocol

`ChannelAdapter` defines a clean boundary between external channels and the canonical `ConversationService`:

- `normalize_inbound(payload) -> NormalizedInboundEvent`
- `deliver_outbound_reply(...) -> ChannelDeliveryResult` (raises `ValueError` if called on non-public visibility)

## 2. Honest Operational Status Matrix

| Channel Key | Status | Operational | Behavior |
|---|---|---|---|
| `workspace_inbox` | `operational` | Yes | Direct agent & internal inbox threads inside `/app/inbox` |
| `api_inbound` | `operational` | Yes | Authenticated `POST /api/v1/channels/api_inbound/inbound` ingestion & response |
| `web_widget` | `planned` | No | Scheduled for public Web Widget runtime milestone; inbound returns error |
| `email` | `planned` | No | Scheduled for Email gateway milestone; inbound returns error |
| `whatsapp` | `planned` | No | Scheduled for WhatsApp Cloud API milestone; inbound returns error |
| `slack` | `planned` | No | Scheduled for Slack Connect milestone; inbound returns error |

Filter metadata (`/api/v1/conversations/filters`) returns **only** operational adapters by default (`list_all_channel_descriptors(include_planned=False)`), ensuring no placeholder channel poses as active.
