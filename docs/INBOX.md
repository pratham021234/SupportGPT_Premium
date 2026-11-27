# SupportGPT Agent Inbox Workspace & Queues

**Implemented in:** Prompt 6  
**Frontend:** `apps/web/src/app/app/inbox/page.tsx`, `apps/web/src/components/inbox/*`  
**Backend:** `apps/api/app/api/v1/conversations.py`

## 1. Workspace Layout

- **Left Column (`InboxQueuesSidebar`)**: Displays real RBAC-scoped queue counts (`All Conversations`, `Assigned to Me`, `Unassigned`, `Open`, `Pending`, `Resolved`, `Escalated`, `AI Handled`), facet filters (Priority, Channel, Tag), manual refresh button, and truthful live connection indicator (`Live SSE (Redis Pub/Sub)`, `Live SSE (Single-node memory)`, or `Polling fallback`).
- **Middle Column (`InboxConversationList`)**: Search (`CONV-XXXX`, subject, customer name/email), sort selector (`last_activity_desc`, `last_activity_asc`, `priority_desc`, `created_desc`), paginated thread list, and `+ New` workspace conversation creation modal.
- **Main Pane (`MessageTimeline`, `MessageComposer`, `ConversationActionsPanel`)**:
  - Distinct visual treatments for Customer messages, Agent replies, AI responses, System events, and Internal Notes.
  - Segmented composer toggling cleanly between **Public Reply** and **Internal Note** (protected by `conversations.internal_note`) with per-submit `Idempotency-Key`.
  - Lifecycle workflow rail for Status, Priority, Resolve / Reopen, Escalate, Agent / Team Role assignment, Tag management, CRM customer quick-link, and Assignment History.
- **Responsive Mobile Support**: List view and Conversation workspace toggle smoothly on smaller screens with a dedicated Back button.

## 2. Explicit Boundaries

- Support tickets & SLA timers, public chat widget runtime, and file attachment object uploads are **not** included in Prompt 6 and are labeled accurately rather than simulated.
