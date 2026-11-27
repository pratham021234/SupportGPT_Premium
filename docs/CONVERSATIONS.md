# SupportGPT Conversation Engine Architecture

**Implemented in:** Prompt 6 (`0006_inbox_crm_tables`)  
**Primary code:** `apps/api/app/models/inbox.py`, `apps/api/app/services/conversation_service.py`, `apps/api/app/api/v1/conversations.py`

## 1. Data Model & Sequencing

- **`ConversationSequence`** (`conversation_sequences`): Per-organization monotonic counter enforcing zero-collision human-friendly reference codes (`CONV-0001`, `CONV-0002`, ...) independently per tenant.
- **`Conversation`** (`conversations`): Channel-neutral customer support thread containing status (`open`, `pending`, `resolved`), priority (`low`, `medium`, `high`, `urgent`), assignment (`assigned_user_id`, `assigned_role_id`), escalation flags (`is_escalated`, `escalation_reason`), resolution metadata (`resolution_type`, `resolved_at`, `reopened_at`), attribution timestamps (`first_customer_message_at`, `first_human_response_at`), AI vs human participation flags (`ai_participated`, `human_participated`), and optimistic concurrency `version`.
- **`ConversationMessage`** (`conversation_messages`): Chronologically ordered (`message_sequence`) message log supporting `sender_type` (`customer`, `agent`, `ai`, `system`) and strict `visibility` (`public` vs `internal`). Idempotency (`uq_conversation_messages_idempotency`) prevents duplicate writes across network retries (`Idempotency-Key` header or request field).
- **`ConversationAssignmentHistory`** (`conversation_assignment_history`): Append-only assignment, reassignment, and unassignment trail.
- **`ConversationTag` & `ConversationTagLink`**: Tenant-scoped categorization labels.

## 2. Lifecycle & Integrity Rules

1. **First Human Response Attribution**: `first_human_response_at` and `human_participated` are updated **only** when a public (`visibility = "public"`) agent reply (`sender_type = "agent"`) is sent. Internal notes and AI messages never mark human response attribution.
2. **Resolution Truthfulness**: `resolution_type = "ai_verified"` is rejected unless `ai_participated == True` and `human_participated == False`.
3. **Internal Note Isolation**: Messages with `visibility = "internal"` require `conversations.internal_note` to read or write, are stripped from conversation detail/list queries for roles lacking `conversations.internal_note`, are never transmitted over outbound channel adapters, and are never pushed to unpermitted SSE subscribers.
4. **Optimistic Concurrency**: Mutating endpoints accept `expected_version` and reject stale writes with `409 Conflict` (`conversation_version_conflict`).

## 3. Resource-Level Access Control

- `conversations.read_all`: Organization-wide conversation visibility.
- `conversations.read_assigned`: Scopes queries and direct `/conversations/{id}` lookups to threads assigned to `actor_id`, returning `404 Not Found` for outside-scope threads to prevent enumeration.
- Platform Super Admins cannot read tenant conversations unless they hold an active membership inside that organization.
