# Customer-Facing Embeddable Support Widget (`Prompt 10`)

SupportGPT provides a production-oriented, multi-tenant embeddable customer support widget so organizations can deploy grounded AI answers, cited documentation, human agent escalation, and ticket creation on external websites without CSS conflicts or cross-tenant data leakage.

---

## 1. Architecture & Isolation Model

1. **Zero-Dependency Embed Loader (`apps/web/public/widget.js`)**:
   - Installed via a single asynchronous tag:
     ```html
     <script src="https://YOUR_DOMAIN/widget.js" data-widget-id="PUBLIC_WIDGET_ID" async></script>
     ```
   - Bootstraps public appearance metadata via `GET /api/v1/widget/bootstrap/{widget_id}?origin=...`.
   - Renders the floating launcher button inside an isolated Shadow DOM (`#supportgpt-widget-root`) and mounts the chat experience inside a sandboxed `<iframe>` pointing to `/widget?widgetId=...&hostOrigin=...` so host website stylesheets never interfere with the widget UI.
   - Communicates `supportgpt:open`, `supportgpt:close`, and `supportgpt:resize` events via `window.postMessage` verified against `appOrigin`, and supports full-viewport mobile drawer layout below `640px`.

2. **Public Frame Headers (`apps/web/next.config.ts`)**:
   - Application routes retain `X-Frame-Options: DENY`.
   - `/widget` intentionally omits `X-Frame-Options: DENY` so approved customer websites can render the `/widget` iframe, while backend APIs enforce tenant-configured `allowed_domains` dynamically.

3. **Workspace Configuration Console (`/app/settings/widget`)**:
   - Backed by `GET /api/v1/settings/widget` and `PUT /api/v1/settings/widget`.
   - Provides branding controls (display name, brand header, hex color, avatar initial, company logo URL, light/dark appearance, launcher corner, welcome message, starter suggestions), knowledge collection selection (strictly restricted to active non-restricted workspace collections), human handoff/ticketing toggles, business-hours linkage & offline message, visitor name/email capture preferences, domain allowlist editor, copyable install snippet, and a live interactive preview.

---

## 2. Anonymous Visitor Identity & Security Boundaries

- **Signed Expiring Sessions (`WidgetVisitorSession` + `app/core/widget_tokens.py`)**:
  - `POST /api/v1/widget/sessions` issues an HS256-signed JWT stored server-side by SHA-256 `token_hash` alongside `token_version`, `status`, `public_visitor_id`, masked IP prefix, and `expires_at` (`WIDGET_SESSION_EXPIRE_HOURS`).
  - Returning browsers restore their session safely only when the signed token matches the active database record; expired, revoked, or tampered tokens return `401`.
- **Anti-Spoofing Domain Allowlist (`WidgetService._enforce_allowed_domain`)**:
  - Validates exact hostnames (`example.com`, `localhost:3000`) and bounded single-prefix subdomain wildcards (`*.example.com`). Rejects global wildcards (`*`) and URL/path smuggling.
  - Rejects disallowed external `Origin` headers even when `origin` query params or `host_origin` fields try to spoof an allowed domain.
- **No Conversation Enumeration or Internal Leakage**:
  - Widget conversations use channel `support_widget` and bind strictly to the visitor's session (`widget_session_id` + `public_visitor_id`). Another visitor—even within the same organization or submitting the same email—cannot list, read, post to, escalate, or stream another visitor's conversations (`404`).
  - Internal agent notes (`visibility == "internal"`), internal chunk UUIDs, similarity scores, and agent emails/credentials are never exposed to widget endpoints, AI prompts, or visitor SSE frames.

---

## 3. Customer-Facing RAG AI, Human Handoff, Tickets & Live Updates

- **Separate Customer RAG Responder (`app/services/widget_ai_service.py`)**:
  - Distinct from agent-facing Inbox reply drafts (`ConversationAIDraft` / `conversation_ai_service.py`).
  - Queries Qdrant and PostgreSQL `CitationVerifier` strictly intersected with non-restricted (`visibility == "workspace"`), non-archived knowledge collections.
  - Emits customer-safe citations (`rank`, `title`, `source_name`, `section_heading`, `page_number`, `excerpt`) without internal chunk identifiers.
  - Degrades honestly on insufficient evidence or provider unavailability (`insufficient_evidence`, `provider_unavailable`) with clear human escalation options, recording `AIExecutionEvent(source_context="widget_chat")`.
- **Human Handoff & Ticket Creation**:
  - When a visitor clicks **Talk to a human** (`POST /api/v1/widget/conversations/{id}/handoff`), the conversation is marked `is_escalated = True`, automatic AI replies pause once human handoff or agent participation begins, and human agents reply seamlessly via `SupportWidgetChannelAdapter` inside `/app/inbox`.
  - Visitors can submit **Create ticket** (`POST /api/v1/widget/conversations/{id}/ticket`), creating a tracked `Ticket` (`source="conversation"`) with initialized SLA clocks and idempotent duplicate protection.
- **Real-Time Delivery**:
  - `GET /api/v1/widget/conversations/{id}/events` reuses `InboxRealtimeBroker.stream_widget_visitor_events` over SSE (with automatic 5-second polling fallback in `EmbedWidgetApp`), authenticating the visitor session per connection and publishing only public customer/AI/named-agent/system events.
