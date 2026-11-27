# SupportGPT Enterprise Ticket Management

## Overview
Prompt 7 introduces the tenant-isolated **Support Ticket Lifecycle**, separating durable issue tracking and SLA commitments from customer conversations in the Inbox.

- **ORM Models:** [`apps/api/app/models/tickets.py`](../apps/api/app/models/tickets.py)
- **Migration:** [`apps/api/alembic/versions/0007_create_tickets_sla_escalations.py`](../apps/api/alembic/versions/0007_create_tickets_sla_escalations.py)
- **Service & Repository:** `TicketService` ([`ticket_service.py`](../apps/api/app/services/ticket_service.py)), `TicketRepository` ([`ticket_repository.py`](../apps/api/app/repositories/ticket_repository.py))
- **Frontend Views:** `/app/tickets`, `/app/tickets/[ticketId]`

---

## Atomic Reference Sequencing & Idempotency
Every ticket receives a monotonic per-organization sequence number and formatted reference code (`TKT-000001`). Sequence allocation uses `TicketSequence` with atomic SQL `UPDATE ... RETURNING` increment (and savepoint retry if first row initialization races across concurrent transactions), ensuring zero duplicate numbers within an organization while allowing independent sequences per organization.

Ticket creation (`POST /api/v1/tickets`, `POST /api/v1/conversations/{id}/tickets`) and comment/note creation (`POST /api/v1/tickets/{id}/comments`, `POST /api/v1/tickets/{id}/notes`) support `Idempotency-Key` headers and payload keys backed by partial unique database indexes (`uq_tickets_org_idempotency`, `uq_ticket_comments_idempotency`).

---

## Explicit Lifecycle State Machine & Reopen Integrity
Valid ticket states: `new`, `open`, `pending`, `on_hold`, `resolved`, `closed`.

- General status transitions (`POST /api/v1/tickets/{id}/transition`):
  - `new` -> `open`, `pending`, `on_hold`
  - `open` -> `pending`, `on_hold`
  - `pending` -> `open`, `on_hold`
  - `on_hold` -> `open`, `pending`
- Dedicated lifecycle endpoints:
  - `POST /api/v1/tickets/{id}/resolve` (`tickets.resolve`): requires non-empty `resolution_summary`, sets `resolved_at` and completes the `resolution` SLA clock.
  - `POST /api/v1/tickets/{id}/close` (`tickets.close`): closes the ticket independently without closing linked customer conversations.
  - `POST /api/v1/tickets/{id}/reopen` (`tickets.reopen`): allowed only from `resolved` or `closed`; **preserves prior `resolution_summary`, `resolution_code`, `resolved_at`, and `closed_at`**, increments `reopen_count`, and triggers `SlaService.handle_ticket_reopen(...)`.
- Optimistic concurrency: mutations accept `expected_version` and raise `409 Conflict` (`ticket_version_conflict`) on stale writes.

---

## Comments, Internal Notes & Honest Delivery States
- **Internal Notes** (`POST /api/v1/tickets/{id}/notes`, permission `tickets.internal_note`): stored with `visibility="internal"`, `delivery_status="internal_only"`, `counts_for_first_response=false`. Never visible to users lacking `tickets.internal_note`, never triggers outbound delivery, and never completes `first_response` SLA.
- **Public Replies** (`POST /api/v1/tickets/{id}/comments`, permission `tickets.reply`): checks `get_operational_adapter(channel)` on the linked conversation (`deliver_via_conversation_id` or `primary_conversation_id`).
  - Operational channels (`workspace_inbox`, `api_inbound`) return adapter delivery status (`delivered` / `sent`).
  - Standalone tickets or planned channels record **`unavailable_no_channel`** cleanly instead of fabricating `"sent"`.
  - Only the first qualifying human public response sets `first_response_at` and completes the `first_response` SLA clock.

---

## Customer & Multi-Conversation Linking
- Creating a ticket from an existing conversation (`POST /api/v1/conversations/{id}/tickets`) reuses the conversation's `customer_id` cleanly without duplicating customer CRM profiles.
- Multiple conversations belonging to the **same customer** within the organization can be linked (`POST /api/v1/tickets/{id}/links/conversations`) and unlinked (`DELETE /api/v1/tickets/{id}/links/conversations/{conv_id}`). Cross-customer linking is rejected with `409 Conflict`.

---

## Secure RBAC & CSV Export
- Read scoping (`AuthorizationService`, resource_type `"tickets"`):
  - `tickets.read_all`: access all organization tickets and `unassigned` queue.
  - `tickets.read_assigned`: access only tickets where `assigned_user_id == actor_id`; unassigned/other-agent ticket IDs return `404` to prevent resource enumeration.
- `GET /api/v1/tickets/export`: requires `tickets.export` and neutralizes leading CSV formula characters (`=`, `+`, `-`, `@`, `\t`, `\r`).
