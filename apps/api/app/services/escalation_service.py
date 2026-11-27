"""Escalation rules, idempotent SLA monitoring worker logic, bounded retries & runtime status."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol
from uuid import UUID

from celery.exceptions import CeleryError
from kombu.exceptions import KombuError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.security import TenantContext
from app.db.redis import get_redis, init_redis
from app.models.tickets import (
    EscalationExecution,
    EscalationRule,
    SlaExecutionRecord,
    Ticket,
    TicketAssignmentHistory,
)
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.ticket_repository import TicketRepository
from app.schemas.inbox import ActorBrief, RoleBrief
from app.schemas.tickets import (
    EscalationExecutionResponse,
    EscalationExecutionsListResponse,
    EscalationRuleCreateRequest,
    EscalationRuleResponse,
    EscalationRulesListResponse,
    EscalationRuleUpdateRequest,
    EscalationRunEvaluationResponse,
    SlaRuntimeStatusResponse,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.realtime_broker import inbox_realtime_broker
from app.services.sla_engine import ensure_utc

logger = get_logger("escalation_service")

_PRIORITY_ORDER: dict[str, int] = {"low": 0, "medium": 1, "high": 2, "urgent": 3}
_PRIORITY_BY_LEVEL: tuple[str, ...] = ("low", "medium", "high", "urgent")


@dataclass(frozen=True, slots=True)
class NotificationDispatchResult:
    """Honest result returned by an escalation notification dispatcher."""

    status: Literal["delivered", "unavailable_no_provider", "failed"]
    detail: str


class EscalationNotificationDispatcher(Protocol):
    """Pluggable outbound notification dispatcher for escalation rules."""

    is_configured: bool

    async def dispatch(
        self,
        *,
        organization_id: UUID,
        ticket: Ticket,
        rule: EscalationRule,
        sla_execution: SlaExecutionRecord,
    ) -> NotificationDispatchResult:
        """Attempt outbound escalation notification without fabricating success."""
        ...


class UnconfiguredNotificationDispatcher:
    """Default dispatcher truthfully reporting that no external notifier is configured."""

    is_configured = False

    async def dispatch(
        self,
        *,
        organization_id: UUID,
        ticket: Ticket,
        rule: EscalationRule,
        sla_execution: SlaExecutionRecord,
    ) -> NotificationDispatchResult:
        _ = (organization_id, ticket, rule, sla_execution)
        return NotificationDispatchResult(
            status="unavailable_no_provider",
            detail=(
                "No external escalation notification provider (email/Slack/webhook) is configured."
            ),
        )


def _compute_retry_at(attempt_count: int, max_attempts: int, now: datetime) -> datetime | None:
    if attempt_count >= max_attempts:
        return None
    delay_seconds = min(3600, 60 * (2 ** max(0, attempt_count - 1)))
    return now + timedelta(seconds=delay_seconds)


class EscalationService:
    """Enterprise escalation rules CRUD and bounded idempotent SLA evaluation engine."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        notification_dispatcher: EscalationNotificationDispatcher | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._repo = TicketRepository(session)
        self._inbox_repo = InboxRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)
        self._dispatcher: EscalationNotificationDispatcher = (
            notification_dispatcher or UnconfiguredNotificationDispatcher()
        )

    def _require_escalation_perm(self, tenant: TenantContext, action: str) -> None:
        allowed = (
            ("escalations.read", "escalations.manage")
            if action == "read"
            else ("escalations.manage",)
        )
        if not self._authz.has_any_permission(tenant.permissions, allowed):
            raise AuthorizationError(f"Missing required permission escalations.{action}.")

    async def _hydrate_rules(self, rules: list[EscalationRule]) -> list[EscalationRuleResponse]:
        if not rules:
            return []
        u_ids = {r.target_user_id for r in rules if r.target_user_id}
        r_ids = {r.target_role_id for r in rules if r.target_role_id}
        users_map = await self._repo.resolve_users_map(u_ids)
        roles_map = await self._repo.resolve_roles_map(r_ids)
        items: list[EscalationRuleResponse] = []
        for r in rules:
            u = users_map.get(r.target_user_id) if r.target_user_id else None
            role = roles_map.get(r.target_role_id) if r.target_role_id else None
            items.append(
                EscalationRuleResponse(
                    id=r.id,
                    organization_id=r.organization_id,
                    name=r.name,
                    description=r.description,
                    is_active=r.is_active,
                    trigger_type=r.trigger_type,  # type: ignore[arg-type]
                    clock_type=r.clock_type,  # type: ignore[arg-type]
                    delay_minutes=r.delay_minutes,
                    priority_filter=list(r.priority_filter or []),
                    category_filter=list(r.category_filter or []),
                    action_type=r.action_type,  # type: ignore[arg-type]
                    target_user=(
                        ActorBrief(id=u.id, full_name=u.full_name, email=u.email)
                        if u is not None
                        else None
                    ),
                    target_role=(
                        RoleBrief(id=role.id, name=role.name, slug=role.slug)
                        if role is not None
                        else None
                    ),
                    target_priority=r.target_priority,  # type: ignore[arg-type]
                    version=r.version,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
            )
        return items

    async def _validate_rule_targets(
        self, *, organization_id: UUID, target_user_id: UUID | None, target_role_id: UUID | None
    ) -> None:
        if target_user_id is not None:
            u = await self._inbox_repo.get_active_org_member_user(organization_id, target_user_id)
            if u is None:
                raise NotFoundError(
                    "Escalation target user is not an active member of this organization.",
                    code="escalation_target_user_not_found",
                )
        if target_role_id is not None:
            role = await self._inbox_repo.get_role_for_org(organization_id, target_role_id)
            if role is None:
                raise NotFoundError(
                    "Escalation target role was not found in this organization.",
                    code="escalation_target_role_not_found",
                )

    async def list_rules(self, *, tenant: TenantContext) -> EscalationRulesListResponse:
        self._require_escalation_perm(tenant, "read")
        rows = await self._repo.list_escalation_rules(tenant.organization_id)
        return EscalationRulesListResponse(items=await self._hydrate_rules(rows))

    async def create_rule(
        self,
        *,
        tenant: TenantContext,
        payload: EscalationRuleCreateRequest,
        request_id: str | None = None,
    ) -> EscalationRuleResponse:
        self._require_escalation_perm(tenant, "manage")
        await self._validate_rule_targets(
            organization_id=tenant.organization_id,
            target_user_id=payload.target_user_id,
            target_role_id=payload.target_role_id,
        )
        rule = EscalationRule(
            organization_id=tenant.organization_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            is_active=payload.is_active,
            trigger_type=payload.trigger_type,
            clock_type=payload.clock_type,
            delay_minutes=payload.delay_minutes,
            priority_filter=list(payload.priority_filter),
            category_filter=[c.strip() for c in payload.category_filter if c.strip()],
            action_type=payload.action_type,
            target_user_id=payload.target_user_id,
            target_role_id=payload.target_role_id,
            target_priority=payload.target_priority,
            created_by_user_id=tenant.actor_id,
            version=1,
        )
        self._session.add(rule)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "An escalation rule with this name already exists.",
                code="escalation_rule_name_conflict",
            ) from exc

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="escalation.rule_created",
            target_type="escalation_rule",
            target_id=rule.id,
            request_id=request_id,
            event_metadata={
                "name": rule.name,
                "trigger_type": rule.trigger_type,
                "action_type": rule.action_type,
            },
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="escalation.rule_created",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="escalation_rule",
            subject_id=rule.id,
            summary=f"Created escalation rule '{rule.name}'.",
        )
        await self._session.commit()
        return (await self._hydrate_rules([rule]))[0]

    async def update_rule(
        self,
        *,
        tenant: TenantContext,
        rule_id: UUID,
        payload: EscalationRuleUpdateRequest,
        request_id: str | None = None,
    ) -> EscalationRuleResponse:
        self._require_escalation_perm(tenant, "manage")
        rule = await self._repo.get_escalation_rule_for_org(tenant.organization_id, rule_id)
        if rule is None:
            raise NotFoundError("Escalation rule not found.", code="escalation_rule_not_found")

        fields_set = payload.model_fields_set
        next_user = (
            payload.target_user_id if "target_user_id" in fields_set else rule.target_user_id
        )
        next_role = (
            payload.target_role_id if "target_role_id" in fields_set else rule.target_role_id
        )
        await self._validate_rule_targets(
            organization_id=tenant.organization_id,
            target_user_id=next_user,
            target_role_id=next_role,
        )

        if "name" in fields_set and payload.name is not None:
            rule.name = payload.name.strip()
        if "description" in fields_set and payload.description is not None:
            rule.description = payload.description.strip()
        if "is_active" in fields_set and payload.is_active is not None:
            rule.is_active = payload.is_active
        if "trigger_type" in fields_set and payload.trigger_type is not None:
            rule.trigger_type = payload.trigger_type
        if "clock_type" in fields_set and payload.clock_type is not None:
            rule.clock_type = payload.clock_type
        if "delay_minutes" in fields_set and payload.delay_minutes is not None:
            rule.delay_minutes = payload.delay_minutes
        if "priority_filter" in fields_set and payload.priority_filter is not None:
            rule.priority_filter = list(payload.priority_filter)
        if "category_filter" in fields_set and payload.category_filter is not None:
            rule.category_filter = [c.strip() for c in payload.category_filter if c.strip()]
        if "action_type" in fields_set and payload.action_type is not None:
            rule.action_type = payload.action_type
        if "target_user_id" in fields_set:
            rule.target_user_id = payload.target_user_id
        if "target_role_id" in fields_set:
            rule.target_role_id = payload.target_role_id
        if "target_priority" in fields_set:
            rule.target_priority = payload.target_priority
        rule.version += 1

        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "An escalation rule with this name already exists.",
                code="escalation_rule_name_conflict",
            ) from exc

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="escalation.rule_updated",
            target_type="escalation_rule",
            target_id=rule.id,
            request_id=request_id,
            event_metadata={"name": rule.name, "is_active": rule.is_active},
        )
        await self._session.commit()
        return (await self._hydrate_rules([rule]))[0]

    async def list_executions(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> EscalationExecutionsListResponse:
        self._require_escalation_perm(tenant, "read")
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        rows, total = await self._repo.list_escalation_executions(
            tenant.organization_id,
            ticket_id=ticket_id,
            status_filter=status_filter,
            limit=safe_limit,
            offset=safe_offset,
        )
        rule_ids = {r.escalation_rule_id for r in rows}
        ticket_ids = {r.ticket_id for r in rows}
        rules_map: dict[UUID, str] = {}
        if rule_ids:
            rule_rows = list(
                (
                    await self._session.scalars(
                        select(EscalationRule).where(EscalationRule.id.in_(rule_ids))
                    )
                ).all()
            )
            rules_map = {r.id: r.name for r in rule_rows}
        ticket_refs: dict[UUID, str] = {}
        if ticket_ids:
            t_rows = list(
                (await self._session.scalars(select(Ticket).where(Ticket.id.in_(ticket_ids)))).all()
            )
            ticket_refs = {t.id: t.reference_code for t in t_rows}

        items = [
            EscalationExecutionResponse(
                id=r.id,
                organization_id=r.organization_id,
                escalation_rule_id=r.escalation_rule_id,
                rule_name=rules_map.get(r.escalation_rule_id),
                sla_execution_id=r.sla_execution_id,
                ticket_id=r.ticket_id,
                ticket_reference_code=ticket_refs.get(r.ticket_id),
                status=r.status,  # type: ignore[arg-type]
                attempt_count=r.attempt_count,
                max_attempts=r.max_attempts,
                next_retry_at=r.next_retry_at,
                executed_at=r.executed_at,
                last_error=r.last_error,
                action_summary=r.action_summary,
                outcome_metadata=dict(r.outcome_metadata or {}),
                created_at=r.created_at,
            )
            for r in rows
        ]
        return EscalationExecutionsListResponse(
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
        )

    # ------------------------------------------------------------------
    # Bounded Batch SLA Monitoring & Idempotent Escalation Runner
    # ------------------------------------------------------------------

    async def evaluate_pending_slas_and_escalations(
        self,
        *,
        organization_id: UUID | None = None,
        now: datetime | None = None,
        batch_size: int = 50,
    ) -> EscalationRunEvaluationResponse:
        """Detect warnings/breaches and run due escalations idempotently in bounded batches."""
        eval_now = ensure_utc(now or datetime.now(UTC))
        safe_batch = max(1, min(batch_size, 200))
        affected_orgs: set[UUID] = set()

        warnings_triggered = 0
        breaches_detected = 0
        escalations_completed = 0
        escalations_failed = 0
        escalations_retried = 0

        # 1) Detect SLA Warnings
        warn_clocks = await self._repo.list_clocks_due_for_warning(
            eval_now, organization_id=organization_id, limit=safe_batch
        )
        ticket_cache: dict[UUID, Ticket | None] = {}

        async def _get_ticket(t_id: UUID) -> Ticket | None:
            if t_id not in ticket_cache:
                ticket_cache[t_id] = await self._session.scalar(
                    select(Ticket).where(Ticket.id == t_id).limit(1)
                )
            return ticket_cache[t_id]

        for rec in warn_clocks:
            ticket = await _get_ticket(rec.ticket_id)
            if ticket is None or ticket.status in {"resolved", "closed"}:
                continue
            rec.state = "warning"
            rec.warning_triggered_at = eval_now
            hist = list(rec.recalculation_history or [])
            hist.append({"event": "warning_triggered", "at": eval_now.isoformat()})
            rec.recalculation_history = hist
            rec.version += 1
            warnings_triggered += 1
            affected_orgs.add(rec.organization_id)
            clock_label = rec.clock_type.replace("_", " ").title()
            self._repo.add_ticket_event(
                organization_id=rec.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.sla_warning",
                actor_type="system",
                actor_user_id=None,
                summary=(
                    f"{clock_label} SLA reached {rec.warning_threshold_percent}% warning threshold."
                ),
                event_metadata={"sla_execution_id": str(rec.id), "clock_type": rec.clock_type},
            )
            self._onb_repo.add_operational_event(
                organization_id=rec.organization_id,
                event_type="sla.warning",
                category="support",
                outcome="warning",
                subject_type="ticket",
                subject_id=ticket.id,
                summary=f"Ticket {ticket.reference_code} entered {rec.clock_type} SLA warning.",
            )

        # 2) Detect SLA Breaches
        breach_clocks = await self._repo.list_clocks_due_for_breach(
            eval_now, organization_id=organization_id, limit=safe_batch
        )
        for rec in breach_clocks:
            ticket = await _get_ticket(rec.ticket_id)
            if ticket is None or ticket.status in {"resolved", "closed"}:
                continue
            due_utc = ensure_utc(rec.calculated_due_at)
            rec.state = "breached"
            rec.breached_at = due_utc
            hist = list(rec.recalculation_history or [])
            hist.append(
                {
                    "event": "breached",
                    "at": eval_now.isoformat(),
                    "due_at": due_utc.isoformat(),
                }
            )
            rec.recalculation_history = hist
            rec.version += 1
            breaches_detected += 1
            affected_orgs.add(rec.organization_id)
            self._repo.add_ticket_event(
                organization_id=rec.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.sla_breached",
                actor_type="system",
                actor_user_id=None,
                summary=f"{rec.clock_type.replace('_', ' ').title()} SLA deadline breached.",
                event_metadata={
                    "sla_execution_id": str(rec.id),
                    "clock_type": rec.clock_type,
                    "due_at": due_utc.isoformat(),
                },
            )
            self._onb_repo.add_operational_event(
                organization_id=rec.organization_id,
                event_type="sla.breached",
                category="support",
                outcome="failure",
                subject_type="ticket",
                subject_id=ticket.id,
                summary=f"Ticket {ticket.reference_code} breached {rec.clock_type} SLA.",
            )

        await self._session.flush()

        # 3) Evaluate active escalation rules against warning/breached clocks + retries
        rule_filters: list[Any] = [EscalationRule.is_active.is_(True)]
        if organization_id is not None:
            rule_filters.append(EscalationRule.organization_id == organization_id)
        active_rules = list(
            (await self._session.scalars(select(EscalationRule).where(*rule_filters))).all()
        )

        rules_by_org: dict[UUID, list[EscalationRule]] = {}
        for rule in active_rules:
            rules_by_org.setdefault(rule.organization_id, []).append(rule)

        clock_filters: list[Any] = [
            SlaExecutionRecord.state.in_(("warning", "breached")),
            SlaExecutionRecord.completed_at.is_(None),
        ]
        if organization_id is not None:
            clock_filters.append(SlaExecutionRecord.organization_id == organization_id)
        candidate_clocks = list(
            (
                await self._session.scalars(
                    select(SlaExecutionRecord)
                    .where(*clock_filters)
                    .order_by(SlaExecutionRecord.calculated_due_at.asc())
                    .limit(safe_batch * 2)
                )
            ).all()
        )

        for rec in candidate_clocks:
            org_rules = rules_by_org.get(rec.organization_id, [])
            if not org_rules:
                continue
            ticket = await _get_ticket(rec.ticket_id)
            if ticket is None or ticket.status in {"resolved", "closed"}:
                continue

            for rule in org_rules:
                if not self._rule_matches(rule=rule, rec=rec, ticket=ticket, now=eval_now):
                    continue

                ledger, is_retry, should_run = await self._claim_or_check_execution_ledger(
                    rule=rule, rec=rec, ticket=ticket, now=eval_now
                )
                if not should_run or ledger is None:
                    continue

                if is_retry:
                    escalations_retried += 1

                ok = await self._execute_single_escalation(
                    ledger=ledger, rule=rule, rec=rec, ticket=ticket, now=eval_now
                )
                affected_orgs.add(rec.organization_id)
                if ok:
                    escalations_completed += 1
                else:
                    escalations_failed += 1

        await self._session.commit()

        for org_id in affected_orgs:
            await invalidate_org_dashboard_cache(org_id, self._settings)
            await inbox_realtime_broker.publish(
                inbox_realtime_broker.build_event(
                    event_type="ticket.sla_evaluated",
                    organization_id=org_id,
                    payload={
                        "warnings_triggered": warnings_triggered,
                        "breaches_detected": breaches_detected,
                        "escalations_completed": escalations_completed,
                    },
                ),
                self._settings,
            )

        return EscalationRunEvaluationResponse(
            execution_mode="single_org" if organization_id else "all_orgs",
            warnings_triggered=warnings_triggered,
            breaches_detected=breaches_detected,
            escalations_completed=escalations_completed,
            escalations_failed=escalations_failed,
            escalations_retried=escalations_retried,
        )

    def _rule_matches(
        self,
        *,
        rule: EscalationRule,
        rec: SlaExecutionRecord,
        ticket: Ticket,
        now: datetime,
    ) -> bool:
        if rule.clock_type not in {"any", rec.clock_type}:
            return False
        if rule.priority_filter and ticket.priority not in rule.priority_filter:
            return False
        if rule.category_filter:
            allowed_cats = {c.strip().lower() for c in rule.category_filter if c.strip()}
            if (ticket.category or "").strip().lower() not in allowed_cats:
                return False

        if rule.trigger_type == "sla_warning":
            return rec.state == "warning"
        if rule.trigger_type == "sla_breach":
            return rec.state == "breached"
        if rule.trigger_type == "time_after_breach":
            if rec.state != "breached" or rec.breached_at is None:
                return False
            due_at = ensure_utc(rec.breached_at) + timedelta(minutes=rule.delay_minutes)
            return now >= due_at
        return False

    async def _claim_or_check_execution_ledger(
        self,
        *,
        rule: EscalationRule,
        rec: SlaExecutionRecord,
        ticket: Ticket,
        now: datetime,
    ) -> tuple[EscalationExecution | None, bool, bool]:
        """Claim an execution slot cleanly via unique constraint + savepoint."""
        existing = await self._session.scalar(
            select(EscalationExecution).where(
                EscalationExecution.organization_id == rec.organization_id,
                EscalationExecution.escalation_rule_id == rule.id,
                EscalationExecution.sla_execution_id == rec.id,
            )
        )
        if existing is not None:
            if existing.status in {"completed", "skipped"}:
                return (existing, False, False)
            if existing.status == "failed":
                if existing.attempt_count >= existing.max_attempts:
                    return (existing, False, False)
                if existing.next_retry_at is not None and ensure_utc(existing.next_retry_at) > now:
                    return (existing, False, False)
                return (existing, True, True)
            return (existing, False, False)

        ledger = EscalationExecution(
            organization_id=rec.organization_id,
            escalation_rule_id=rule.id,
            sla_execution_id=rec.id,
            ticket_id=ticket.id,
            status="pending",
            attempt_count=0,
            max_attempts=3,
            outcome_metadata={},
            version=1,
        )
        try:
            async with self._session.begin_nested():
                self._session.add(ledger)
                await self._session.flush()
            return (ledger, False, True)
        except IntegrityError:
            # Another concurrent worker inserted the row first; skip duplicate execution.
            return (None, False, False)

    async def _execute_single_escalation(
        self,
        *,
        ledger: EscalationExecution,
        rule: EscalationRule,
        rec: SlaExecutionRecord,
        ticket: Ticket,
        now: datetime,
    ) -> bool:
        ledger.attempt_count += 1
        try:
            actions_taken: list[str] = []
            meta: dict[str, Any] = {
                "rule_name": rule.name,
                "action_type": rule.action_type,
                "clock_type": rec.clock_type,
            }

            if rule.action_type in {"reassign", "reassign_and_notify"}:
                prev_u = ticket.assigned_user_id
                prev_r = ticket.assigned_role_id
                ticket.assigned_user_id = rule.target_user_id
                ticket.assigned_role_id = rule.target_role_id
                ticket.version += 1
                self._session.add(
                    TicketAssignmentHistory(
                        organization_id=ticket.organization_id,
                        ticket_id=ticket.id,
                        action="escalated",
                        previous_assigned_user_id=prev_u,
                        new_assigned_user_id=rule.target_user_id,
                        previous_assigned_role_id=prev_r,
                        new_assigned_role_id=rule.target_role_id,
                        assigned_by_user_id=None,
                        reason=f"Escalation rule '{rule.name}' triggered on {rec.clock_type} SLA.",
                    )
                )
                actions_taken.append("reassigned")

            elif rule.action_type == "raise_priority":
                current_level = _PRIORITY_ORDER.get(ticket.priority, 1)
                if rule.target_priority and rule.target_priority in _PRIORITY_ORDER:
                    desired_prio = rule.target_priority
                else:
                    desired_prio = _PRIORITY_BY_LEVEL[min(3, current_level + 1)]
                if _PRIORITY_ORDER.get(desired_prio, 0) > current_level:
                    old_prio = ticket.priority
                    ticket.priority = desired_prio
                    ticket.version += 1
                    actions_taken.append(f"priority {old_prio}->{desired_prio}")
                else:
                    actions_taken.append(f"priority already {ticket.priority}")

            if rule.action_type in {"record_notification", "reassign_and_notify"}:
                dispatch_res = await self._dispatcher.dispatch(
                    organization_id=ticket.organization_id,
                    ticket=ticket,
                    rule=rule,
                    sla_execution=rec,
                )
                meta["notification_delivery"] = dispatch_res.status
                meta["notification_detail"] = dispatch_res.detail
                if dispatch_res.status == "failed":
                    raise RuntimeError(dispatch_res.detail)
                actions_taken.append(f"notification:{dispatch_res.status}")

            summary = (
                f"Executed escalation rule '{rule.name}': {', '.join(actions_taken) or 'recorded'}."
            )
            ledger.status = "completed"
            ledger.executed_at = now
            ledger.next_retry_at = None
            ledger.last_error = None
            ledger.action_summary = summary[:500]
            ledger.outcome_metadata = meta
            ledger.version += 1

            self._repo.add_ticket_event(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                event_type="ticket.escalated",
                actor_type="system",
                actor_user_id=None,
                summary=summary[:500],
                event_metadata={
                    "escalation_rule_id": str(rule.id),
                    "escalation_execution_id": str(ledger.id),
                    **meta,
                },
            )
            self._onb_repo.add_operational_event(
                organization_id=ticket.organization_id,
                event_type="ticket.escalated",
                category="support",
                outcome="success",
                subject_type="ticket",
                subject_id=ticket.id,
                summary=f"Escalated {ticket.reference_code}: {summary[:300]}",
            )
            return True
        except Exception as exc:
            logger.warning(
                "escalation_execution_failed",
                extra={
                    "ticket_id": str(ticket.id),
                    "rule_id": str(rule.id),
                    "attempt": ledger.attempt_count,
                    "error": str(exc)[:200],
                },
            )
            ledger.status = "failed"
            ledger.last_error = str(exc)[:500]
            ledger.next_retry_at = _compute_retry_at(ledger.attempt_count, ledger.max_attempts, now)
            ledger.action_summary = f"Attempt {ledger.attempt_count}/{ledger.max_attempts} failed."
            ledger.version += 1
            self._onb_repo.add_operational_event(
                organization_id=ticket.organization_id,
                event_type="ticket.escalation_failed",
                category="support",
                outcome="failure",
                subject_type="ticket",
                subject_id=ticket.id,
                summary=f"Escalation '{rule.name}' failed on {ticket.reference_code}.",
                event_metadata={"attempt": ledger.attempt_count, "error": str(exc)[:200]},
            )
            return False

    async def inspect_runtime_status(self, *, tenant: TenantContext) -> SlaRuntimeStatusResponse:
        """Truthfully report Redis & Celery worker health without fabricating running status."""
        if not self._authz.has_any_permission(
            tenant.permissions,
            ("sla.read", "sla.manage", "escalations.read", "escalations.manage"),
        ):
            raise AuthorizationError("Missing permission to view SLA runtime status.")

        redis_status = "not_configured"
        if self._settings.REDIS_URL:
            client = get_redis() or init_redis(self._settings)
            if client is not None:
                try:
                    async with asyncio.timeout(self._settings.HEALTHCHECK_TIMEOUT_SECONDS):
                        await client.ping()
                    redis_status = "healthy"
                except Exception:
                    redis_status = "unavailable"
            else:
                redis_status = "unavailable"

        broker_configured = bool(self._settings.CELERY_BROKER_URL)
        workers_online: int | None = None
        worker_status: Literal["healthy", "unavailable", "not_verified"] = "unavailable"
        detail = (
            "Redis broker is unreachable; Celery SLA periodic evaluation requires an active "
            "Redis broker and worker process."
            if redis_status != "healthy"
            else "Redis is healthy; verifying active Celery workers."
        )

        if broker_configured and redis_status == "healthy":
            try:
                from app.workers.celery_app import celery_app

                responses = await asyncio.to_thread(celery_app.control.ping, timeout=1.0)
                workers_online = len(responses or [])
                if workers_online > 0:
                    worker_status = "healthy"
                    detail = (
                        f"{workers_online} Celery worker(s) answered ping for "
                        "60s Beat SLA schedule."
                    )
                else:
                    worker_status = "unavailable"
                    detail = "Redis is reachable, but 0 Celery workers answered ping."
            except (CeleryError, KombuError, OSError, TimeoutError) as exc:
                worker_status = "unavailable"
                detail = f"Celery control ping failed: {str(exc)[:180]}"
        elif not broker_configured:
            worker_status = "not_verified"
            detail = "CELERY_BROKER_URL is not configured."

        return SlaRuntimeStatusResponse(
            redis_status=redis_status,
            celery_broker_configured=broker_configured,
            celery_workers_online=workers_online,
            worker_status=worker_status,
            beat_schedule_interval_seconds=60,
            notification_provider_configured=self._dispatcher.is_configured,
            detail=detail,
        )
