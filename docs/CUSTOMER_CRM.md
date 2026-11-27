# SupportGPT Customer CRM Foundation

**Implemented in:** Prompt 6 (`0006_inbox_crm_tables`)  
**Primary code:** `apps/api/app/models/inbox.py`, `apps/api/app/services/customer_service.py`, `apps/api/app/api/v1/customers.py`

## 1. Customer Identity Model & Safe Resolution

- **`Customer`** (`customers`): Multi-tenant CRM profile scoped by `organization_id`.
- **Safe Deduplication**: Partial unique indexes enforce uniqueness for active (`archived_at IS NULL`) `(organization_id, email)` and `(organization_id, external_id)`.
- **No Accidental Merging**: Calling `POST /api/v1/customers` or channel inbound ingestion checks `external_id` and normalized lowercase `email`. If they resolve to two distinct records or conflict on established identifiers, the API returns `409 Conflict` (`customer_identity_conflict`) rather than silently merging identities. Missing optional fields may be enriched on a clean match.
- **Anonymous Visitors**: `is_anonymous = True` permits pre-identification visitor records without requiring an email address.
- **Metadata Hygiene**: `custom_attributes` rejects reserved core keys (`id`, `organization_id`, `email`, `version`, `status`, etc.) and restricts entries to validated scalar values.

## 2. CRM Activity Timeline & Export

- **`CustomerActivityEvent`** (`customer_activity_events`): Records customer lifecycle milestones (`customer.created`, `customer.profile_updated`, `conversation.started`, `conversation.resolved`, `conversation.reopened`, `conversation.escalated`).
- **CSV Formula Injection Neutralization**: `GET /api/v1/customers/export` requires explicit `customers.export` permission and prefixes dangerous leading characters (`=`, `+`, `-`, `@`, tab, CR) with `'`.

## 3. Agent & Tenant Isolation

- Actors with `customers.read` (but without `customers.read_all` / `conversations.read_all`) can access only customers associated with conversations currently assigned to them, returning `404` otherwise.
- Customer records in Org A are strictly unreachable from Org B.
