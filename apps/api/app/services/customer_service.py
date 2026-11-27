"""Tenant-isolated CRM customer service with safe identity resolution and RBAC scoping."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.security import TenantContext
from app.models.inbox import Customer
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.rbac_repository import RbacRepository
from app.schemas.inbox import (
    CustomerActivityItem,
    CustomerActivityListResponse,
    CustomerCreateRequest,
    CustomerListResponse,
    CustomerSummary,
    CustomerUpdateRequest,
)
from app.services.authorization_service import AuthorizationService, ResourceContext
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.realtime_broker import inbox_realtime_broker

_ALLOWED_CUSTOMER_SORTS = frozenset({"last_seen_desc", "last_seen_asc", "name_asc", "created_desc"})


def _csv_safe(val: Any) -> str:
    """Neutralize spreadsheet formula injection characters in CSV exports."""
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{s}"
    return s


class CustomerService:
    """Service layer for tenant-isolated Customer CRM operations."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = InboxRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)

    async def _require_customer_access(
        self,
        *,
        tenant: TenantContext,
        customer_id: UUID | None,
        action: str,
    ) -> None:
        if not self._authz.has_any_permission(
            tenant.permissions,
            ("customers.read", "customers.read_all")
            if action == "read"
            else (f"customers.{action}",),
        ):
            raise AuthorizationError(f"Missing required permission for customer {action}.")

        membership = await RbacRepository(self._session).get_membership_for_user_in_organization(
            user_id=tenant.actor_id,
            organization_id=tenant.organization_id,
        )
        can_all = self._authz.has_any_permission(
            tenant.permissions, ("customers.read_all", "conversations.read_all")
        )
        decision = await self._authz.evaluate_resource_access(
            actor_user_id=tenant.actor_id,
            actor_membership=membership,
            tenant=tenant,
            resource=ResourceContext(
                organization_id=tenant.organization_id,
                resource_type="customers",
                action=action,
                resource_id=customer_id,
            ),
        )
        if not decision.allowed:
            raise AuthorizationError(decision.reason)

        if customer_id is not None and not can_all:
            has_conv = await self._repo.agent_has_customer_access(
                tenant.organization_id, tenant.actor_id, customer_id
            )
            if not has_conv:
                # Return 404 to avoid enumerating customers assigned outside agent scope
                raise NotFoundError("Customer not found.", code="customer_not_found")

    def _to_summary(self, customer: Customer, counts: tuple[int, int] = (0, 0)) -> CustomerSummary:
        return CustomerSummary(
            id=customer.id,
            organization_id=customer.organization_id,
            display_name=customer.display_name,
            email=customer.email,
            phone=customer.phone,
            external_id=customer.external_id,
            avatar_url=customer.avatar_url,
            preferred_language=customer.preferred_language,
            company_name=customer.company_name,
            status=customer.status,  # type: ignore[arg-type]
            is_anonymous=customer.is_anonymous,
            custom_attributes=dict(customer.custom_attributes or {}),
            total_conversations=counts[0],
            open_conversations=counts[1],
            first_seen_at=customer.first_seen_at,
            last_seen_at=customer.last_seen_at,
            version=customer.version,
            created_at=customer.created_at,
            updated_at=customer.updated_at,
        )

    async def list_customers(
        self,
        *,
        tenant: TenantContext,
        search: str | None = None,
        status_filter: str | None = None,
        sort_by: str = "last_seen_desc",
        limit: int = 25,
        offset: int = 0,
    ) -> CustomerListResponse:
        await self._require_customer_access(tenant=tenant, customer_id=None, action="read")
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        safe_sort = sort_by if sort_by in _ALLOWED_CUSTOMER_SORTS else "last_seen_desc"

        can_all = self._authz.has_any_permission(
            tenant.permissions, ("customers.read_all", "conversations.read_all")
        )
        scoped_ids: list[UUID] | None = None
        if not can_all:
            scoped_ids = await self._repo.list_accessible_customer_ids_for_agent(
                tenant.organization_id, tenant.actor_id
            )

        rows, total = await self._repo.list_customers(
            organization_id=tenant.organization_id,
            accessible_customer_ids=scoped_ids,
            search=search,
            status_filter=status_filter,
            sort_by=safe_sort,
            limit=safe_limit,
            offset=safe_offset,
        )
        counts_map = await self._repo.get_customer_conversation_counts(
            tenant.organization_id, [c.id for c in rows]
        )
        items = [self._to_summary(c, counts_map.get(c.id, (0, 0))) for c in rows]
        return CustomerListResponse(
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    async def create_customer(
        self,
        *,
        tenant: TenantContext,
        payload: CustomerCreateRequest,
    ) -> CustomerSummary:
        if not self._authz.has_any_permission(
            tenant.permissions, ("customers.update", "conversations.create")
        ):
            raise AuthorizationError("Missing permission to create customer profiles.")

        now = datetime.now(UTC)
        customer, created = await self._repo.resolve_or_create_customer(
            organization_id=tenant.organization_id,
            now=now,
            display_name=payload.display_name,
            email=str(payload.email) if payload.email else None,
            phone=payload.phone,
            external_id=payload.external_id,
            avatar_url=payload.avatar_url,
            preferred_language=payload.preferred_language,
            company_name=payload.company_name,
            is_anonymous=payload.is_anonymous,
            custom_attributes=payload.custom_attributes,
        )
        if created:
            self._repo.add_customer_activity(
                organization_id=tenant.organization_id,
                customer_id=customer.id,
                conversation_id=None,
                event_type="customer.created",
                summary=f"Customer profile '{customer.display_name}' initialized.",
                actor_user_id=tenant.actor_id,
                event_metadata={"is_anonymous": customer.is_anonymous},
            )
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="customer.created",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="customer",
                subject_id=customer.id,
                summary=f"Created customer profile '{customer.display_name}'.",
                event_metadata={"is_anonymous": customer.is_anonymous},
            )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        await inbox_realtime_broker.publish(
            inbox_realtime_broker.build_event(
                event_type="customer.updated",
                organization_id=tenant.organization_id,
                customer_id=customer.id,
                payload={"customer_id": str(customer.id), "action": "created"},
            ),
            self._settings,
        )
        counts = await self._repo.get_customer_conversation_counts(
            tenant.organization_id, [customer.id]
        )
        return self._to_summary(customer, counts.get(customer.id, (0, 0)))

    async def get_customer(self, *, tenant: TenantContext, customer_id: UUID) -> CustomerSummary:
        await self._require_customer_access(tenant=tenant, customer_id=customer_id, action="read")
        customer = await self._repo.get_customer_for_org(tenant.organization_id, customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.", code="customer_not_found")
        counts = await self._repo.get_customer_conversation_counts(
            tenant.organization_id, [customer.id]
        )
        return self._to_summary(customer, counts.get(customer.id, (0, 0)))

    async def update_customer(
        self,
        *,
        tenant: TenantContext,
        customer_id: UUID,
        payload: CustomerUpdateRequest,
    ) -> CustomerSummary:
        await self._require_customer_access(tenant=tenant, customer_id=customer_id, action="update")
        customer = await self._repo.get_customer_for_org(tenant.organization_id, customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.", code="customer_not_found")

        if payload.expected_version is not None and customer.version != payload.expected_version:
            raise ConflictError(
                "Customer profile was modified concurrently. Refresh and retry.",
                code="customer_version_conflict",
            )

        changed_fields: list[str] = []
        fields_set = payload.model_fields_set

        if "email" in fields_set:
            new_email = str(payload.email).strip().lower() if payload.email else None
            if new_email != customer.email:
                if new_email is not None:
                    existing = await self._repo.find_customer_by_email(
                        tenant.organization_id, new_email
                    )
                    if existing is not None and existing.id != customer.id:
                        raise ConflictError(
                            "Another customer in this workspace already uses this email.",
                            code="customer_email_conflict",
                        )
                    customer.is_anonymous = False
                customer.email = new_email
                changed_fields.append("email")

        if "external_id" in fields_set:
            new_ext = payload.external_id.strip() if payload.external_id else None
            if new_ext != customer.external_id:
                if new_ext is not None:
                    existing_ext = await self._repo.find_customer_by_external_id(
                        tenant.organization_id, new_ext
                    )
                    if existing_ext is not None and existing_ext.id != customer.id:
                        raise ConflictError(
                            "Another customer in this workspace already uses this external ID.",
                            code="customer_external_id_conflict",
                        )
                    customer.is_anonymous = False
                customer.external_id = new_ext
                changed_fields.append("external_id")

        for field_name in (
            "display_name",
            "phone",
            "avatar_url",
            "preferred_language",
            "company_name",
            "status",
        ):
            if field_name in fields_set:
                val = getattr(payload, field_name)
                if val is not None or field_name in {
                    "phone",
                    "avatar_url",
                    "preferred_language",
                    "company_name",
                }:
                    cleaned = val.strip() if isinstance(val, str) else val
                    if cleaned != getattr(customer, field_name):
                        setattr(
                            customer, field_name, cleaned or None if isinstance(val, str) else val
                        )
                        changed_fields.append(field_name)

        if "custom_attributes" in fields_set and payload.custom_attributes is not None:
            customer.custom_attributes = dict(payload.custom_attributes)
            changed_fields.append("custom_attributes")

        if changed_fields:
            customer.version += 1
            customer.updated_at = datetime.now(UTC)
            self._repo.add_customer_activity(
                organization_id=tenant.organization_id,
                customer_id=customer.id,
                conversation_id=None,
                event_type="customer.profile_updated",
                summary=f"Updated customer profile fields: {', '.join(changed_fields)}.",
                actor_user_id=tenant.actor_id,
                event_metadata={"updated_fields": changed_fields},
            )
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="customer.profile_updated",
                category="support",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="customer",
                subject_id=customer.id,
                summary=f"Updated customer profile '{customer.display_name}'.",
                event_metadata={"updated_fields": changed_fields},
            )

        await self._session.commit()
        await self._session.refresh(customer)
        await inbox_realtime_broker.publish(
            inbox_realtime_broker.build_event(
                event_type="customer.updated",
                organization_id=tenant.organization_id,
                customer_id=customer.id,
                payload={"customer_id": str(customer.id), "updated_fields": changed_fields},
            ),
            self._settings,
        )
        counts = await self._repo.get_customer_conversation_counts(
            tenant.organization_id, [customer.id]
        )
        return self._to_summary(customer, counts.get(customer.id, (0, 0)))

    async def list_customer_activity(
        self,
        *,
        tenant: TenantContext,
        customer_id: UUID,
        limit: int = 30,
        offset: int = 0,
    ) -> CustomerActivityListResponse:
        await self._require_customer_access(tenant=tenant, customer_id=customer_id, action="read")
        customer = await self._repo.get_customer_for_org(tenant.organization_id, customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.", code="customer_not_found")

        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        rows, total = await self._repo.list_customer_activity(
            organization_id=tenant.organization_id,
            customer_id=customer_id,
            limit=safe_limit,
            offset=safe_offset,
        )
        actor_ids = {r.actor_user_id for r in rows if r.actor_user_id is not None}
        users = await self._repo.resolve_users_map(actor_ids)
        items = [
            CustomerActivityItem(
                id=ev.id,
                customer_id=ev.customer_id,
                conversation_id=ev.conversation_id,
                event_type=ev.event_type,
                summary=ev.summary,
                actor_user_id=ev.actor_user_id,
                actor_name=users[ev.actor_user_id].full_name
                if ev.actor_user_id and ev.actor_user_id in users
                else None,
                event_metadata=dict(ev.event_metadata or {}),
                created_at=ev.created_at,
            )
            for ev in rows
        ]
        return CustomerActivityListResponse(
            customer_id=customer_id,
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    async def export_customers_csv(
        self,
        *,
        tenant: TenantContext,
    ) -> str:
        """Permissioned CSV export strictly requiring customers.export."""
        if not self._authz.has_permission(tenant.permissions, "customers.export"):
            raise AuthorizationError("Missing required permission customers.export.")

        can_all = self._authz.has_any_permission(
            tenant.permissions, ("customers.read_all", "conversations.read_all")
        )
        scoped_ids: list[UUID] | None = None
        if not can_all:
            scoped_ids = await self._repo.list_accessible_customer_ids_for_agent(
                tenant.organization_id, tenant.actor_id
            )

        rows, _ = await self._repo.list_customers(
            organization_id=tenant.organization_id,
            accessible_customer_ids=scoped_ids,
            search=None,
            status_filter=None,
            sort_by="created_desc",
            limit=1000,
            offset=0,
        )
        counts_map = await self._repo.get_customer_conversation_counts(
            tenant.organization_id, [c.id for c in rows]
        )

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "display_name",
                "email",
                "phone",
                "company_name",
                "external_id",
                "status",
                "is_anonymous",
                "total_conversations",
                "open_conversations",
                "first_seen_at",
                "last_seen_at",
            ]
        )
        for c in rows:
            tot, op = counts_map.get(c.id, (0, 0))
            writer.writerow(
                [
                    str(c.id),
                    _csv_safe(c.display_name),
                    _csv_safe(c.email),
                    _csv_safe(c.phone),
                    _csv_safe(c.company_name),
                    _csv_safe(c.external_id),
                    c.status,
                    str(c.is_anonymous).lower(),
                    str(tot),
                    str(op),
                    c.first_seen_at.isoformat(),
                    c.last_seen_at.isoformat(),
                ]
            )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="customer.exported",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="organization",
            subject_id=tenant.organization_id,
            summary=f"Exported {len(rows)} customer CRM record(s) to CSV.",
            event_metadata={"exported_count": len(rows)},
        )
        await self._session.commit()
        return buf.getvalue()
