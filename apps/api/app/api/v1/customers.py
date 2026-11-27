"""Authenticated Customer CRM directory, profile management, conversations, activity & export."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.inbox import (
    ConversationListResponse,
    CustomerActivityListResponse,
    CustomerCreateRequest,
    CustomerListResponse,
    CustomerSummary,
    CustomerUpdateRequest,
)
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers")


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


@router.get(
    "",
    response_model=CustomerListResponse,
    summary="List organization CRM customers scoped by actor permissions",
)
async def list_customers(
    search: str | None = Query(default=None, max_length=160),
    status_filter: str | None = Query(default=None, alias="status"),
    sort: str = Query(default="last_seen_desc"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CustomerListResponse:
    tenant = _require_tenant(auth_ctx)
    return await CustomerService(db, settings).list_customers(
        tenant=tenant,
        search=search,
        status_filter=status_filter,
        sort_by=sort,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=CustomerSummary,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create or safely resolve a customer CRM record",
)
async def create_customer(
    payload: CustomerCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CustomerSummary:
    tenant = _require_tenant(auth_ctx)
    return await CustomerService(db, settings).create_customer(tenant=tenant, payload=payload)


@router.get(
    "/export",
    summary="Export permitted CRM customers as sanitized CSV (requires customers.export)",
)
async def export_customers_csv(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> Response:
    tenant = _require_tenant(auth_ctx)
    csv_data = await CustomerService(db, settings).export_customers_csv(tenant=tenant)
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="customers.csv"'},
    )


@router.get(
    "/{customer_id}",
    response_model=CustomerSummary,
    summary="Retrieve customer profile details within tenant and agent scope",
)
async def get_customer(
    customer_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CustomerSummary:
    tenant = _require_tenant(auth_ctx)
    return await CustomerService(db, settings).get_customer(tenant=tenant, customer_id=customer_id)


@router.patch(
    "/{customer_id}",
    response_model=CustomerSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update customer profile attributes with conflict and uniqueness checks",
)
async def update_customer(
    customer_id: UUID,
    payload: CustomerUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CustomerSummary:
    tenant = _require_tenant(auth_ctx)
    return await CustomerService(db, settings).update_customer(
        tenant=tenant, customer_id=customer_id, payload=payload
    )


@router.get(
    "/{customer_id}/conversations",
    response_model=ConversationListResponse,
    summary="List conversations belonging to a customer within caller permission scope",
)
async def list_customer_conversations(
    customer_id: UUID,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationListResponse:
    tenant = _require_tenant(auth_ctx)
    # Verify caller is permitted to read this customer first
    await CustomerService(db, settings).get_customer(tenant=tenant, customer_id=customer_id)
    return await ConversationService(db, settings).list_conversations(
        tenant=tenant,
        queue="all",
        customer_id_filter=customer_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{customer_id}/activity",
    response_model=CustomerActivityListResponse,
    summary="List persisted support activity events for a customer",
)
async def list_customer_activity(
    customer_id: UUID,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CustomerActivityListResponse:
    tenant = _require_tenant(auth_ctx)
    return await CustomerService(db, settings).list_customer_activity(
        tenant=tenant, customer_id=customer_id, limit=limit, offset=offset
    )
