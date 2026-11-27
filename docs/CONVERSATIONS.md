# SupportGPT Conversation Engine & AI-Assisted Inbox Architecture

**Implemented in:** Prompt 6 (`0006_inbox_crm_tables`) & Prompt 9 (`0009_conversation_ai_inbox`)  
**Primary code:** `apps/api/app/models/inbox.py`, `apps/api/app/services/conversation_service.py`, `apps/api/app/services/conversation_ai_service.py`, `apps/api/app/integrations/ai/llm.py`, `apps/api/app/api/v1/conversations.py`, `apps/web/src/components/inbox/*`

## 1. Data Model & Sequencing

- **`ConversationSequence`** (`conversation_sequences`): Per-organization monotonic counter enforcing zero-collision human-friendly reference codes (`CONV-0001`, `CONV-0002`, ...) independently per tenant.
- **`Conversation`** (`conversations`): Channel-neutral customer support thread containing status (`open`, `pending`, `resolved`, `closed`), priority (`low`, `medium`, `high`, `urgent`), assignment (`assigned_user_id`, `assigned_role_id`), escalation flags (`is_escalated`, `escalation_reason`), resolution metadata (`resolution_type`, `resolved_at`, `closed_at`, `reopened_at`), attribution timestamps (`first_customer_message_at`, `first_human_response_at`), AI vs human participation flags (`ai_participated`, `human_participated`), and optimistic concurrency `version`.
- **`ConversationMessage`** (`conversation_messages`): Chronologically ordered (`message_sequence`) message log supporting `sender_type` (`customer`, `agent`, `ai`, `system`) and strict `visibility` (`public` vs `internal`). Idempotency (`uq_conversation_messages_idempotency`) prevents duplicate writes across network retries (`Idempotency-Key` header or request field).
- **`ConversationReadState`** (`conversation_read_states`): Per-actor monotonic read-cursor (`(conversation_id, user_id) -> last_read_sequence`) powering accurate per-user unread badge counts (`unread_count`) without leaking internal notes to unpermitted users.
- **`ConversationAIDraft`** (`conversation_ai_drafts`): Persisted RAG-grounded AI reply draft storage capturing style (`concise` | `detailed`), execution status (`generated`, `insufficient_evidence`, `provider_unavailable`, `failed`), retrieved verified citation provenance, latency/error diagnostics, agent edit/insert tracking, `sent_message_id` / `edited_before_send` attribution, and `helpful` / `not_helpful` feedback.
- **`ConversationAssignmentHistory`** (`conversation_assignment_history`): Append-only assignment, reassignment, and unassignment trail.
- **`ConversationTag` & `ConversationTagLink`**: Tenant-scoped categorization labels.

## 2. Lifecycle, Read State & Ticket Synchronization Rules

1. **First Human Response Attribution**: `first_human_response_at` and `human_participated` are updated **only** when a public (`visibility = "public"`) agent reply (`sender_type = "agent"`) is sent. Internal notes and AI messages never mark human response attribution.
2. **Resolution Truthfulness & Explicit Closing**: `resolution_type = "ai_verified"` is rejected unless `ai_participated == True` and `human_participated == False`. `POST /conversations/{id}/close` explicitly transitions threads to `closed` (`closed_at` recorded); both `resolved` and `closed` threads reject arbitrary `PATCH` status transitions and reopen cleanly via `POST /reopen` or inbound customer replies.
3. **Internal Note Isolation**: Messages with `visibility = "internal"` require `conversations.internal_note` to read or write, are stripped from queries and read-cursor sequence calculations for unpermitted roles, are never pushed to unpermitted SSE subscribers, and are **strictly excluded** from `ConversationAIService` prompts and retrieval queries.
4. **Optimistic Concurrency & Filtering**: Mutating endpoints accept `expected_version` and reject stale writes with `409 Conflict` (`conversation_version_conflict`). `GET /conversations` supports server-side `queue` (`high_priority`, `closed`, etc.), `assigned_to`, `date_from`, `date_to`, `priority`, `channel`, `tag_id`, `search`, sorting, and offset/limit pagination.
5. **Conversation <-> Ticket Sync**: Linking, creating, unlinking, or transitioning a ticket (`TicketService`) emits `conversation.ticket_linked` / `conversation.ticket_updated` real-time SSE events and system timeline notices on affected conversations (`POST /conversations/{id}/tickets/link` supports one-click linking of existing customer tickets directly from the Inbox).

## 3. AI-Assisted Reply Safety & RBAC Controls

1. **Human-in-the-Loop Guarantee (Never Auto-Sent)**: `POST /conversations/{id}/ai-suggestions` persists draft text on `ConversationAIDraft` only. It never writes outbound `ConversationMessage` rows or alters `Conversation.status`. Outbound delivery occurs solely when an authorized agent submits `POST /conversations/{id}/messages` (optionally linking `source_ai_draft_id`).
2. **RAG + SQL Verification + Restricted ACLs**: `ConversationAIService` invokes `RetrievalService` (requiring `knowledge.search` and enforcing restricted collection `allowed_role_ids` + `ResourceAccessPolicy` + SQL `CitationVerifier` currency) before calling `GeminiLLMProvider` (`LLMProvider`). Zero verified hits short-circuits honestly with `insufficient_evidence` without invoking the LLM.
3. **Honest Degraded States & Rate Limiting**: Missing `GEMINI_API_KEY`, unavailable embeddings/Qdrant, or upstream Gemini failures persist explicit `provider_unavailable` or `failed` draft statuses alongside `AIExecutionEvent` + `OperationalEvent` records without fabricating answers or confidence metrics. AI suggestion generation is rate-limited (`20 / 60s` per organization + actor).
4. **Granular RBAC**:
   - `conversations.close`: Explicit conversation closure.
   - `conversations.ai_suggest`: Generate, edit, insert, and rate AI reply drafts (scoped to `read_all` vs `read_assigned`, returning `404` outside scope).
   - `conversations.ai_citations`: Inspect persisted drafts and verified citation links.
   - Platform Super Admins remain blocked from tenant conversations without an active organization membership.
