# SupportGPT Real-Time Event Streaming Architecture

**Primary code:** `apps/api/app/services/realtime_broker.py`, `apps/api/app/api/v1/realtime.py`, `apps/web/src/hooks/use-inbox-realtime.ts`

## 1. Endpoints

- `GET /api/v1/realtime/status?organization_id=...`: Probes live Redis connectivity and reports whether real-time delivery uses multi-worker Redis Pub/Sub (`sse_redis_pubsub`) or single-node in-memory SSE (`sse_in_memory`).
- `GET /api/v1/realtime/inbox/events?organization_id=...`: Cookie-authenticated Server-Sent Events (`text/event-stream`) emitting heartbeat comments and live inbox events (`conversation.created`, `message.created`, `conversation.assigned`, `conversation.status_changed`, `conversation.priority_changed`, `conversation.escalated`, `conversation.tags_updated`, `customer.updated`).

## 2. Per-Event Security & Visibility Enforcement

Every event popped from Redis Pub/Sub or in-memory channels is evaluated inside `InboxRealtimeBroker.is_event_authorized()` **against live PostgreSQL state** prior to writing SSE bytes:

1. Confirms `event.organization_id == tenant.organization_id`.
2. Verifies the actor still holds an `"active"` `OrganizationMembership` and resolves live RBAC permissions.
3. Strips `visibility == "internal"` events unless the subscriber holds `conversations.internal_note`.
4. Enforces `AuthorizationService` resource-level access so `support_agent` subscribers receive events only for conversations assigned to them (or unassignment notification when previously assigned).

## 3. Honest Client Fallback

`useInboxRealtime` opens `EventSource` with `{ withCredentials: true }`. If `EventSource` is unavailable or disconnects, it transparently switches to a 15-second controlled polling interval and displays the polling status in the Inbox sidebar.
