"""Authenticated Business Hours Calendars, SLA Policies, Deadline Preview & Escalation API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.tickets import (
    BusinessCalendarCreateRequest,
    BusinessCalendarResponse,
    BusinessCalendarsListResponse,
    BusinessCalendarUpdateRequest,
    CalendarHolidayCreateRequest,
    CalendarHolidayItem,
    EscalationExecutionsListResponse,
    EscalationRuleCreateRequest,
    EscalationRuleResponse,
    EscalationRulesListResponse,
    EscalationRuleUpdateRequest,
    EscalationRunEvaluationResponse,
    SlaDeadlinePreviewRequest,
    SlaDeadlinePreviewResponse,
    SlaExecutionsListResponse,
    SlaPoliciesListResponse,
    SlaPolicyCreateRequest,
    SlaPolicyResponse,
    SlaPolicyUpdateRequest,
    SlaRuntimeStatusResponse,
)
from app.services.authorization_service import AuthorizationService
from app.services.escalation_service import EscalationService
from app.services.sla_service import SlaService

router = APIRouter()


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


# ---------------------------------------------------------------------------
# Business Hours Calendars & Holidays
# ---------------------------------------------------------------------------


@router.get(
    "/sla/calendars",
    response_model=BusinessCalendarsListResponse,
    summary="List organization business hours calendars and holidays",
)
async def list_sla_calendars(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> BusinessCalendarsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await SlaService(db, settings).list_calendars(tenant=tenant)


@router.post(
    "/sla/calendars",
    response_model=BusinessCalendarResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a timezone-aware business hours calendar",
)
async def create_sla_calendar(
    payload: BusinessCalendarCreateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> BusinessCalendarResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await SlaService(db, settings).create_calendar(
        tenant=tenant, payload=payload, request_id=req_id
    )


@router.patch(
    "/sla/calendars/{calendar_id}",
    response_model=BusinessCalendarResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update a business hours calendar schedule or default flag",
)
async def update_sla_calendar(
    calendar_id: UUID,
    payload: BusinessCalendarUpdateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> BusinessCalendarResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await SlaService(db, settings).update_calendar(
        tenant=tenant, calendar_id=calendar_id, payload=payload, request_id=req_id
    )


@router.post(
    "/sla/calendars/{calendar_id}/holidays",
    response_model=CalendarHolidayItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Add or override a holiday closure on a business hours calendar",
)
async def add_calendar_holiday(
    calendar_id: UUID,
    payload: CalendarHolidayCreateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CalendarHolidayItem:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await SlaService(db, settings).add_holiday(
        tenant=tenant, calendar_id=calendar_id, payload=payload, request_id=req_id
    )


@router.delete(
    "/sla/calendars/{calendar_id}/holidays/{holiday_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Remove a holiday from a business hours calendar",
)
async def delete_calendar_holiday(
    calendar_id: UUID,
    holiday_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> None:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    await SlaService(db, settings).delete_holiday(
        tenant=tenant, calendar_id=calendar_id, holiday_id=holiday_id, request_id=req_id
    )


# ---------------------------------------------------------------------------
# SLA Policies, Preview, Executions & Runtime Health
# ---------------------------------------------------------------------------


@router.get(
    "/sla/policies",
    response_model=SlaPoliciesListResponse,
    summary="List organization SLA policies ordered by specificity",
)
async def list_sla_policies(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaPoliciesListResponse:
    tenant = _require_tenant(auth_ctx)
    return await SlaService(db, settings).list_policies(tenant=tenant)


@router.post(
    "/sla/policies",
    response_model=SlaPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create an SLA policy rule with response & resolution targets",
)
async def create_sla_policy(
    payload: SlaPolicyCreateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaPolicyResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await SlaService(db, settings).create_policy(
        tenant=tenant, payload=payload, request_id=req_id
    )


@router.patch(
    "/sla/policies/{policy_id}",
    response_model=SlaPolicyResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update SLA policy targets (increments policy version cleanly)",
)
async def update_sla_policy(
    policy_id: UUID,
    payload: SlaPolicyUpdateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaPolicyResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await SlaService(db, settings).update_policy(
        tenant=tenant, policy_id=policy_id, payload=payload, request_id=req_id
    )


@router.post(
    "/sla/preview",
    response_model=SlaDeadlinePreviewResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Simulate exact warning and breach deadlines against current calendars & policies",
)
async def preview_sla_deadlines(
    payload: SlaDeadlinePreviewRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaDeadlinePreviewResponse:
    tenant = _require_tenant(auth_ctx)
    return await SlaService(db, settings).preview_deadlines(tenant=tenant, payload=payload)


@router.get(
    "/sla/executions",
    response_model=SlaExecutionsListResponse,
    summary="List organization SLA clock execution records",
)
async def list_sla_executions(
    ticket_id: UUID | None = Query(default=None),
    state: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaExecutionsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await SlaService(db, settings).list_sla_executions(
        tenant=tenant, ticket_id=ticket_id, state=state, limit=limit, offset=offset
    )


@router.get(
    "/sla/runtime-status",
    response_model=SlaRuntimeStatusResponse,
    summary="Report truthful Redis broker, Celery Beat worker, and notification provider state",
)
async def get_sla_runtime_status(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SlaRuntimeStatusResponse:
    tenant = _require_tenant(auth_ctx)
    return await EscalationService(db, settings).inspect_runtime_status(tenant=tenant)


# ---------------------------------------------------------------------------
# Escalation Rules, Executions & Bounded Admin Trigger
# ---------------------------------------------------------------------------


@router.get(
    "/escalations/rules",
    response_model=EscalationRulesListResponse,
    summary="List organization SLA warning/breach escalation rules",
)
async def list_escalation_rules(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> EscalationRulesListResponse:
    tenant = _require_tenant(auth_ctx)
    return await EscalationService(db, settings).list_rules(tenant=tenant)


@router.post(
    "/escalations/rules",
    response_model=EscalationRuleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create an SLA escalation automation rule",
)
async def create_escalation_rule(
    payload: EscalationRuleCreateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> EscalationRuleResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await EscalationService(db, settings).create_rule(
        tenant=tenant, payload=payload, request_id=req_id
    )


@router.patch(
    "/escalations/rules/{rule_id}",
    response_model=EscalationRuleResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update or toggle an SLA escalation rule",
)
async def update_escalation_rule(
    rule_id: UUID,
    payload: EscalationRuleUpdateRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> EscalationRuleResponse:
    tenant = _require_tenant(auth_ctx)
    req_id = request.headers.get("X-Request-Id")
    return await EscalationService(db, settings).update_rule(
        tenant=tenant, rule_id=rule_id, payload=payload, request_id=req_id
    )


@router.get(
    "/escalations/executions",
    response_model=EscalationExecutionsListResponse,
    summary="List idempotent escalation execution attempts, outcomes & retry schedules",
)
async def list_escalation_executions(
    ticket_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> EscalationExecutionsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await EscalationService(db, settings).list_executions(
        tenant=tenant, ticket_id=ticket_id, status_filter=status_filter, limit=limit, offset=offset
    )


@router.post(
    "/escalations/evaluate",
    response_model=EscalationRunEvaluationResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Run bounded SLA evaluation & due escalations for this organization (admin trigger)",
)
async def evaluate_organization_slas_and_escalations(
    batch_size: int = Query(default=50, ge=1, le=200),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> EscalationRunEvaluationResponse:
    tenant = _require_tenant(auth_ctx)
    if not AuthorizationService(db).has_any_permission(
        tenant.permissions, ("escalations.manage", "sla.manage")
    ):
        raise AuthorizationError("Missing permission escalations.manage or sla.manage.")
    return await EscalationService(db, settings).evaluate_pending_slas_and_escalations(
        organization_id=tenant.organization_id,
        batch_size=batch_size,
    )
