"""Tenant-isolated service for widget config, origin security, sessions, chat & handoff."""

from __future__ import annotations

import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import TenantContext, mask_ip_address
from app.core.tokens import hash_token
from app.core.widget_tokens import create_widget_session_token, decode_widget_session_token
from app.models.inbox import Conversation, ConversationMessage, Customer
from app.models.onboarding_configs import WidgetConfig
from app.models.tickets import (
    BusinessHoursCalendar,
    Ticket,
    TicketConversationLink,
)
from app.models.widget import WidgetVisitorSession
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.ticket_repository import TicketRepository
from app.repositories.widget_repository import WidgetRepository
from app.schemas.widget import (
    UpdateWidgetAdminConfigRequest,
    WidgetAdminConfigData,
    WidgetAdminConfigResponse,
    WidgetBusinessHoursOption,
    WidgetCitationItem,
    WidgetConversationItem,
    WidgetConversationListResponse,
    WidgetCreateTicketRequest,
    WidgetHandoffRequest,
    WidgetKnowledgeCollectionOption,
    WidgetMessageItem,
    WidgetPublicBootstrapResponse,
    WidgetSendMessageRequest,
    WidgetSendMessageResponse,
    WidgetSessionInitRequest,
    WidgetSessionResponse,
    WidgetSessionRevokeResponse,
    WidgetStartConversationRequest,
    WidgetTicketResponse,
    WidgetVisitorProfile,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.realtime_broker import RealtimeEvent, inbox_realtime_broker
from app.services.sla_engine import _intervals_for_local_date, ensure_utc
from app.services.sla_service import SlaService, _to_calendar_spec
from app.services.widget_ai_service import WidgetAIService

widget_session_rate_limiter = SlidingWindowRateLimiter()
widget_message_rate_limiter = SlidingWindowRateLimiter()


def _preview_text(body: str) -> str:
    collapsed = " ".join(body.split())
    return collapsed[:277] + "..." if len(collapsed) > 280 else collapsed


def _extract_host_with_port(raw_url_or_host: str | None) -> tuple[str | None, str | None]:
    """Parse (hostname_with_optional_port, bare_hostname) safely from Origin, Referer, or host."""
    if not raw_url_or_host:
        return None, None
    cleaned = raw_url_or_host.strip().lower()
    if not cleaned or cleaned == "null" or any(ch.isspace() for ch in cleaned):
        return None, None
    if "://" in cleaned:
        parsed = urlsplit(cleaned)
        if parsed.scheme not in {"http", "https"}:
            return None, None
    else:
        if "/" in cleaned or "?" in cleaned or "#" in cleaned:
            return None, None
        parsed = urlsplit(f"https://{cleaned}")
    netloc = (parsed.netloc or "").strip().lower()
    if not netloc or "@" in netloc:
        return None, None
    bare = (parsed.hostname or "").strip().rstrip(".").lower() or None
    if bare is None:
        return None, None
    norm_netloc = f"{bare}:{parsed.port}" if parsed.port else bare
    return norm_netloc, bare


def _origin_matches_rule(*, netloc: str, bare_host: str, rule: str) -> bool:
    """Safely evaluate whether a verified origin host matches a configured allowlist pattern."""
    norm_rule = rule.strip().lower()
    if not norm_rule:
        return False

    if norm_rule.startswith("*."):
        suffix = norm_rule[2:]
        if ":" in suffix:
            rule_host, rule_port = suffix.rsplit(":", 1)
            return netloc.endswith(f".{rule_host}:{rule_port}")
        return bare_host.endswith(f".{suffix}") and len(bare_host) > len(suffix) + 1

    if ":" in norm_rule:
        return netloc == norm_rule
    return bare_host == norm_rule


def evaluate_business_hours_status(
    calendar: BusinessHoursCalendar | None,
    *,
    enforce: bool,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Compute live online/offline status from an org's linked BusinessHoursCalendar."""
    if not enforce or calendar is None or not calendar.is_active:
        return True, None
    now_utc = ensure_utc(now or datetime.now(UTC))
    spec = _to_calendar_spec(calendar)
    local_now = now_utc.astimezone(spec.zone)
    day_intervals = _intervals_for_local_date(local_now.date(), spec)
    for interval in day_intervals:
        iv_start, iv_end = interval.to_utc_bounds(local_now.date(), spec.zone)
        if iv_start <= now_utc < iv_end:
            return True, f"Support desk open ({calendar.name} · {calendar.timezone})"
    return False, f"Outside business hours ({calendar.name} · {calendar.timezone})"


class WidgetService:
    """Service coordinating widget management, domain security, visitor sessions, and live chat."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        ai_service: WidgetAIService | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._repo = WidgetRepository(session)
        self._inbox_repo = InboxRepository(session)
        self._ticket_repo = TicketRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)
        self._sla = SlaService(session, settings)
        self._ai = ai_service or WidgetAIService(session, settings)

    # ------------------------------------------------------------------
    # Admin Configuration Helpers
    # ------------------------------------------------------------------

    async def _get_or_init_widget_config(
        self, *, organization_id: UUID, actor_user_id: UUID | None = None
    ) -> WidgetConfig:
        existing = await self._repo.get_config_by_org(organization_id)
        if existing is not None:
            return existing
        org = await self._repo.get_organization(organization_id)
        if org is None:
            raise NotFoundError("Organization not found.", code="organization_not_found")
        created = WidgetConfig(
            organization_id=organization_id,
            public_widget_key=f"wgt_{secrets.token_urlsafe(12)}",
            display_name=f"{org.name} Support"[:120],
            brand_name=org.name[:120],
            primary_color="#1B5E4A",
            launcher_position="bottom_right",
            greeting_message="Hi! How can we help you today?",
            welcome_message="Hi! Ask a question or connect with our support team.",
            assistant_avatar_initial=(org.name[:1] or "S").upper(),
            appearance="light",
            welcome_suggestions=[
                "How do I reset my password?",
                "How can I contact support?",
            ],
            language="en",
            enabled=True,
            ai_enabled=True,
            human_handoff_enabled=True,
            ticket_escalation_enabled=True,
            offline_message=(
                "Our support team is currently offline. Leave your message and email "
                "so we can follow up."
            ),
            enforce_business_hours=False,
            selected_collection_ids=[],
            collect_visitor_name=True,
            collect_visitor_email=True,
            require_visitor_email=False,
            allowed_domains=[],
            version=1,
            updated_by_user_id=actor_user_id,
        )
        self._session.add(created)
        await self._session.flush()
        return created

    def _build_admin_response(
        self,
        *,
        widget: WidgetConfig,
        collections: list[tuple[Any, int]],
        calendars: list[BusinessHoursCalendar],
        selected_calendar: BusinessHoursCalendar | None,
    ) -> WidgetAdminConfigResponse:
        public_origin = self._settings.FRONTEND_PUBLIC_URL.rstrip("/")
        script_url = f"{public_origin}/widget.js"
        iframe_url_preview = f"{public_origin}/widget?widgetId={widget.public_widget_key}"
        embed_script_html = (
            f'<script src="{script_url}" '
            f'data-widget-id="{widget.public_widget_key}" async></script>'
        )

        selected_ids_set: set[UUID] = set()
        selected_ids_list: list[UUID] = []
        for raw_cid in widget.selected_collection_ids or []:
            try:
                parsed = UUID(str(raw_cid))
            except ValueError:
                continue
            if parsed not in selected_ids_set:
                selected_ids_set.add(parsed)
                selected_ids_list.append(parsed)

        col_options = [
            WidgetKnowledgeCollectionOption(
                id=col.id,
                name=col.name,
                slug=col.slug,
                description=col.description,
                document_count=doc_count,
                is_selected=(col.id in selected_ids_set),
            )
            for col, doc_count in collections
        ]
        cal_options = [
            WidgetBusinessHoursOption(
                id=cal.id,
                name=cal.name,
                timezone=cal.timezone,
                is_default=cal.is_default,
            )
            for cal in calendars
        ]
        is_open, hours_note = evaluate_business_hours_status(
            selected_calendar, enforce=widget.enforce_business_hours
        )

        data = WidgetAdminConfigData(
            id=widget.id,
            public_widget_key=widget.public_widget_key,
            display_name=widget.display_name,
            brand_name=widget.brand_name,
            primary_color=widget.primary_color,
            launcher_position=widget.launcher_position,  # type: ignore[arg-type]
            appearance=widget.appearance,  # type: ignore[arg-type]
            greeting_message=widget.greeting_message,
            welcome_message=widget.welcome_message,
            offline_message=widget.offline_message,
            assistant_avatar_initial=widget.assistant_avatar_initial,
            company_logo_url=widget.company_logo_url,
            welcome_suggestions=list(widget.welcome_suggestions or []),
            language=widget.language,
            enabled=widget.enabled,
            ai_enabled=widget.ai_enabled,
            human_handoff_enabled=widget.human_handoff_enabled,
            ticket_escalation_enabled=widget.ticket_escalation_enabled,
            allowed_domains=list(widget.allowed_domains or []),
            selected_collection_ids=selected_ids_list,
            business_hours_calendar_id=widget.business_hours_calendar_id,
            enforce_business_hours=widget.enforce_business_hours,
            collect_visitor_name=widget.collect_visitor_name,
            collect_visitor_email=widget.collect_visitor_email,
            require_visitor_email=widget.require_visitor_email,
            version=widget.version,
            updated_at=widget.updated_at,
        )
        return WidgetAdminConfigResponse(
            widget=data,
            embed_script_html=embed_script_html,
            script_url=script_url,
            iframe_url_preview=iframe_url_preview,
            available_collections=col_options,
            available_calendars=cal_options,
            currently_open=is_open,
            business_hours_note=hours_note,
        )

    async def get_admin_widget_config(
        self,
        *,
        tenant: TenantContext,
    ) -> WidgetAdminConfigResponse:
        if not self._authz.has_any_permission(
            tenant.permissions, ("widget.read", "organization.settings.read")
        ):
            raise AuthorizationError("Missing permission to view widget configuration.")

        widget = await self._get_or_init_widget_config(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
        )
        await self._session.commit()
        await self._session.refresh(widget)
        collections = await self._repo.list_public_collections_for_org(tenant.organization_id)
        calendars = await self._repo.list_calendars_for_org(tenant.organization_id)
        selected_cal = next(
            (c for c in calendars if c.id == widget.business_hours_calendar_id), None
        )
        if selected_cal is None and widget.business_hours_calendar_id is not None:
            selected_cal = await self._repo.get_calendar_for_org(
                tenant.organization_id, widget.business_hours_calendar_id
            )
        return self._build_admin_response(
            widget=widget,
            collections=collections,
            calendars=calendars,
            selected_calendar=selected_cal,
        )

    async def update_admin_widget_config(
        self,
        *,
        tenant: TenantContext,
        payload: UpdateWidgetAdminConfigRequest,
        request_id: str | None = None,
    ) -> WidgetAdminConfigResponse:
        if not self._authz.has_any_permission(
            tenant.permissions, ("widget.manage", "organization.settings.manage")
        ):
            raise AuthorizationError("Missing permission widget.manage to update widget settings.")

        widget = await self._get_or_init_widget_config(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
        )
        if payload.expected_version is not None and widget.version != payload.expected_version:
            raise ConflictError(
                "Widget settings were modified by another administrator. Refresh and retry.",
                code="widget_version_conflict",
            )

        public_collections = await self._repo.list_public_collections_for_org(
            tenant.organization_id
        )
        public_collection_ids = {col.id for col, _ in public_collections}
        for requested_cid in payload.selected_collection_ids:
            if requested_cid not in public_collection_ids:
                raise AppError(
                    "Only active workspace (non-restricted) knowledge collections may be enabled "
                    "for the customer widget.",
                    code="restricted_collection_not_allowed",
                    status_code=400,
                )

        selected_cal: BusinessHoursCalendar | None = None
        if payload.business_hours_calendar_id is not None:
            selected_cal = await self._repo.get_calendar_for_org(
                tenant.organization_id, payload.business_hours_calendar_id
            )
            if selected_cal is None or not selected_cal.is_active:
                raise AppError(
                    "Selected business hours calendar does not exist or is inactive.",
                    code="invalid_business_hours_calendar",
                    status_code=400,
                )

        widget.display_name = payload.display_name
        widget.brand_name = payload.brand_name or payload.display_name
        widget.primary_color = payload.primary_color
        widget.launcher_position = payload.launcher_position
        widget.appearance = payload.appearance
        widget.greeting_message = payload.greeting_message
        widget.welcome_message = payload.welcome_message or payload.greeting_message
        widget.offline_message = payload.offline_message
        widget.assistant_avatar_initial = payload.assistant_avatar_initial
        widget.company_logo_url = payload.company_logo_url
        widget.welcome_suggestions = list(payload.welcome_suggestions)
        widget.language = payload.language
        widget.enabled = payload.enabled
        widget.ai_enabled = payload.ai_enabled
        widget.human_handoff_enabled = payload.human_handoff_enabled
        widget.ticket_escalation_enabled = payload.ticket_escalation_enabled
        widget.allowed_domains = list(payload.allowed_domains)
        widget.selected_collection_ids = [str(cid) for cid in payload.selected_collection_ids]
        widget.business_hours_calendar_id = payload.business_hours_calendar_id
        widget.enforce_business_hours = payload.enforce_business_hours
        widget.collect_visitor_name = payload.collect_visitor_name
        widget.collect_visitor_email = payload.collect_visitor_email
        widget.require_visitor_email = payload.require_visitor_email
        widget.version += 1
        widget.updated_by_user_id = tenant.actor_id

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="widget.config.updated",
            target_type="widget_config",
            target_id=widget.id,
            request_id=request_id,
            event_metadata={
                "enabled": widget.enabled,
                "ai_enabled": widget.ai_enabled,
                "human_handoff_enabled": widget.human_handoff_enabled,
                "allowed_domains_count": len(widget.allowed_domains),
                "selected_collections_count": len(widget.selected_collection_ids),
                "version": widget.version,
            },
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="widget.config_updated",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="widget_config",
            subject_id=widget.id,
            summary=f"Updated embeddable widget '{widget.display_name}' (v{widget.version}).",
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        await self._session.refresh(widget)

        calendars = await self._repo.list_calendars_for_org(tenant.organization_id)
        if selected_cal is None and widget.business_hours_calendar_id is not None:
            selected_cal = next(
                (c for c in calendars if c.id == widget.business_hours_calendar_id), None
            )
        return self._build_admin_response(
            widget=widget,
            collections=public_collections,
            calendars=calendars,
            selected_calendar=selected_cal,
        )

    # ------------------------------------------------------------------
    # Domain Allowlist & Public Origin Validation
    # ------------------------------------------------------------------

    def _enforce_allowed_domain(
        self,
        *,
        widget: WidgetConfig,
        header_origin: str | None,
        header_referer: str | None,
        explicit_host_origin: str | None,
    ) -> str | None:
        """Enforce domain allowlists and prevent external origins from spoofing host_origin."""
        hdr_netloc, hdr_bare = _extract_host_with_port(header_origin)
        ref_netloc, ref_bare = _extract_host_with_port(header_referer)
        exp_netloc, exp_bare = _extract_host_with_port(explicit_host_origin)

        rules = [r.strip().lower() for r in (widget.allowed_domains or []) if r and r.strip()]
        if not rules:
            return exp_bare or hdr_bare or ref_bare

        # Never accept opaque sandboxed frames ("Origin: null") when domain rules are active
        if header_origin is not None and header_origin.strip().lower() == "null":
            raise AppError(
                "Opaque sandboxed origins are not authorized for this widget.",
                code="domain_not_allowed",
                status_code=403,
            )

        # Collect trusted SupportGPT app frame origins allowed to relay host_origin
        app_origins: set[str] = set()
        for raw_app_origin in (
            self._settings.FRONTEND_PUBLIC_URL,
            *self._settings.CORS_ORIGINS,
        ):
            app_netloc, app_bare = _extract_host_with_port(raw_app_origin)
            if app_netloc:
                app_origins.add(app_netloc)
            if app_bare:
                app_origins.add(app_bare)

        # If browser sends an external Origin or Referer not allowed on its own and not the
        # SupportGPT hosted widget frame, reject even if payload/query tries to spoof host_origin.
        for candidate_netloc, candidate_bare in ((hdr_netloc, hdr_bare), (ref_netloc, ref_bare)):
            if (
                candidate_netloc
                and candidate_bare
                and candidate_netloc not in app_origins
                and candidate_bare not in app_origins
                and not any(
                    _origin_matches_rule(
                        netloc=candidate_netloc, bare_host=candidate_bare, rule=rule
                    )
                    for rule in rules
                )
            ):
                raise AppError(
                    "This support widget is not authorized to load from this origin.",
                    code="domain_not_allowed",
                    status_code=403,
                )

        resolved_netloc = exp_netloc or hdr_netloc or ref_netloc
        resolved_bare = exp_bare or hdr_bare or ref_bare

        if not resolved_netloc or not resolved_bare:
            raise AppError(
                "This support widget is restricted to authorized domains.",
                code="domain_not_allowed",
                status_code=403,
            )

        if any(
            _origin_matches_rule(netloc=resolved_netloc, bare_host=resolved_bare, rule=rule)
            for rule in rules
        ):
            return resolved_bare

        raise AppError(
            "This support widget is not authorized to load on this domain.",
            code="domain_not_allowed",
            status_code=403,
        )

    async def _require_active_widget(
        self,
        *,
        widget_id: str,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None,
        require_enabled: bool = True,
    ) -> tuple[WidgetConfig, str | None]:
        widget = await self._repo.get_config_by_public_key(widget_id)
        if widget is None:
            raise NotFoundError("Widget not found.", code="widget_not_found")
        resolved_domain = self._enforce_allowed_domain(
            widget=widget,
            header_origin=header_origin,
            header_referer=header_referer,
            explicit_host_origin=host_origin,
        )
        if require_enabled and not widget.enabled:
            raise AppError(
                "This support widget is currently disabled.",
                code="widget_disabled",
                status_code=403,
            )
        return widget, resolved_domain

    async def verify_visitor_session_token(
        self,
        *,
        session_token: str | None,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> tuple[WidgetConfig, WidgetVisitorSession]:
        """Verify signed visitor token signature, DB status/hash, expiration, and domain policy."""
        if not session_token:
            raise AppError(
                "Missing widget visitor session token.",
                code="widget_session_required",
                status_code=401,
            )
        claims = decode_widget_session_token(session_token, self._settings)
        if claims is None:
            raise AppError(
                "Invalid or expired widget session.",
                code="invalid_widget_session",
                status_code=401,
            )

        visitor_session = await self._repo.get_visitor_session(
            organization_id=claims.organization_id,
            session_id=claims.session_id,
        )
        if (
            visitor_session is None
            or visitor_session.widget_config_id != claims.widget_config_id
            or visitor_session.public_visitor_id != claims.public_visitor_id
            or visitor_session.token_version != claims.token_version
            or visitor_session.status != "active"
            or visitor_session.revoked_at is not None
            or not hmac.compare_digest(
                visitor_session.token_hash, hash_token(session_token.strip())
            )
        ):
            raise AppError(
                "Invalid or revoked widget visitor session.",
                code="invalid_widget_session",
                status_code=401,
            )

        now = datetime.now(UTC)
        exp = ensure_utc(visitor_session.expires_at)
        if exp <= now:
            visitor_session.status = "expired"
            await self._session.commit()
            raise AppError(
                "Your widget session has expired. Please start a new session.",
                code="widget_session_expired",
                status_code=401,
            )

        widget = await self._repo.get_config_by_org(claims.organization_id)
        if widget is None or widget.id != visitor_session.widget_config_id:
            raise AppError(
                "Widget configuration is no longer available.",
                code="widget_unavailable",
                status_code=404,
            )

        self._enforce_allowed_domain(
            widget=widget,
            header_origin=header_origin,
            header_referer=header_referer,
            explicit_host_origin=host_origin or visitor_session.origin_domain,
        )
        if not widget.enabled:
            raise AppError(
                "This support widget is currently disabled.",
                code="widget_disabled",
                status_code=403,
            )
        return widget, visitor_session

    # ------------------------------------------------------------------
    # Public Bootstrap & Session Management
    # ------------------------------------------------------------------

    async def bootstrap_widget(
        self,
        *,
        widget_id: str,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None,
    ) -> WidgetPublicBootstrapResponse:
        widget, _ = await self._require_active_widget(
            widget_id=widget_id,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
            require_enabled=False,
        )
        cal: BusinessHoursCalendar | None = None
        if widget.business_hours_calendar_id is not None:
            cal = await self._repo.get_calendar_for_org(
                widget.organization_id, widget.business_hours_calendar_id
            )
        is_online, hours_note = evaluate_business_hours_status(
            cal, enforce=widget.enforce_business_hours
        )
        return WidgetPublicBootstrapResponse(
            widget_id=widget.public_widget_key,
            enabled=widget.enabled,
            display_name=widget.display_name,
            brand_name=widget.brand_name or widget.display_name,
            primary_color=widget.primary_color,
            launcher_position=widget.launcher_position,  # type: ignore[arg-type]
            appearance=widget.appearance,  # type: ignore[arg-type]
            greeting_message=widget.greeting_message,
            welcome_message=widget.welcome_message or widget.greeting_message,
            offline_message=widget.offline_message,
            assistant_avatar_initial=widget.assistant_avatar_initial,
            company_logo_url=widget.company_logo_url,
            welcome_suggestions=list(widget.welcome_suggestions or []),
            language=widget.language,
            ai_enabled=widget.ai_enabled,
            human_handoff_enabled=widget.human_handoff_enabled,
            ticket_escalation_enabled=widget.ticket_escalation_enabled,
            collect_visitor_name=widget.collect_visitor_name,
            collect_visitor_email=widget.collect_visitor_email,
            require_visitor_email=widget.require_visitor_email,
            is_online=is_online and widget.enabled,
            business_hours_note=hours_note,
        )

    async def _ensure_visitor_customer(
        self,
        *,
        widget: WidgetConfig,
        visitor_session: WidgetVisitorSession,
        visitor_name: str | None,
        visitor_email: str | None,
        now: datetime,
    ) -> Customer:
        clean_name = visitor_name.strip() if visitor_name and visitor_name.strip() else None
        clean_email = (
            visitor_email.strip().lower() if visitor_email and visitor_email.strip() else None
        )

        if clean_name:
            visitor_session.visitor_name = clean_name[:160]
        if clean_email:
            visitor_session.visitor_email = clean_email[:320]

        if visitor_session.customer_id is not None:
            existing = await self._repo.get_customer_for_org(
                widget.organization_id, visitor_session.customer_id
            )
            if existing is not None:
                if clean_name and existing.is_anonymous:
                    existing.display_name = clean_name[:160]
                if clean_email and existing.email is None:
                    # Only enrich if no conflicting org email record exists
                    dupe = await self._inbox_repo.find_customer_by_email(
                        widget.organization_id, clean_email
                    )
                    if dupe is None:
                        existing.email = clean_email
                        existing.is_anonymous = False
                existing.last_seen_at = now
                await self._session.flush()
                return existing

        resolved_name = (
            visitor_session.visitor_name
            or (
                visitor_session.visitor_email.split("@", 1)[0]
                if visitor_session.visitor_email
                else None
            )
            or "Website Visitor"
        )
        customer = Customer(
            organization_id=widget.organization_id,
            display_name=resolved_name[:160],
            email=None,  # Keep anonymous visitor isolated unless unique email added
            external_id=f"widget_visitor:{visitor_session.public_visitor_id}",
            status="active",
            is_anonymous=(visitor_session.visitor_email is None),
            custom_attributes={
                "source_channel": "support_widget",
                "public_visitor_id": visitor_session.public_visitor_id,
                "contact_email_submitted": visitor_session.visitor_email,
            },
            first_seen_at=now,
            last_seen_at=now,
            version=1,
        )
        if visitor_session.visitor_email:
            dupe_email = await self._inbox_repo.find_customer_by_email(
                widget.organization_id, visitor_session.visitor_email
            )
            if dupe_email is None:
                customer.email = visitor_session.visitor_email
                customer.is_anonymous = False

        self._session.add(customer)
        await self._session.flush()
        visitor_session.customer_id = customer.id
        return customer

    async def init_or_restore_session(
        self,
        *,
        payload: WidgetSessionInitRequest,
        header_origin: str | None,
        header_referer: str | None,
        client_ip: str | None,
        user_agent: str | None,
    ) -> WidgetSessionResponse:
        widget, origin_domain = await self._require_active_widget(
            widget_id=payload.widget_id,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=payload.host_origin,
            require_enabled=True,
        )

        ip_key = mask_ip_address(client_ip) or "unknown"
        await widget_session_rate_limiter.enforce(
            key=f"widget_session:{widget.public_widget_key}:{ip_key}",
            max_requests=self._settings.WIDGET_SESSION_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.WIDGET_SESSION_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )

        now = datetime.now(UTC)
        # Restore session only when signed JWT matches active DB state, hash & optional visitor_id
        if payload.session_token:
            claims = decode_widget_session_token(payload.session_token, self._settings)
            if (
                claims is not None
                and claims.organization_id == widget.organization_id
                and claims.widget_config_id == widget.id
                and (
                    payload.visitor_id is None
                    or payload.visitor_id.strip() == claims.public_visitor_id
                )
            ):
                existing = await self._repo.get_visitor_session(
                    organization_id=widget.organization_id,
                    session_id=claims.session_id,
                )
                if (
                    existing is not None
                    and existing.status == "active"
                    and existing.revoked_at is None
                    and existing.token_version == claims.token_version
                    and hmac.compare_digest(
                        existing.token_hash, hash_token(payload.session_token.strip())
                    )
                    and ensure_utc(existing.expires_at) > now
                ):
                    await self._ensure_visitor_customer(
                        widget=widget,
                        visitor_session=existing,
                        visitor_name=payload.visitor_name,
                        visitor_email=str(payload.visitor_email) if payload.visitor_email else None,
                        now=now,
                    )
                    await self._repo.touch_visitor_session(
                        existing,
                        now=now,
                        origin_domain=origin_domain,
                    )
                    returned_token = payload.session_token.strip()
                    returned_exp = ensure_utc(existing.expires_at)
                    if payload.rotate:
                        existing.token_version += 1
                        new_jti = secrets.token_hex(16)
                        next_exp = now + timedelta(hours=self._settings.WIDGET_SESSION_EXPIRE_HOURS)
                        returned_token, returned_exp, new_hash = create_widget_session_token(
                            session_id=existing.id,
                            organization_id=widget.organization_id,
                            widget_config_id=widget.id,
                            public_visitor_id=existing.public_visitor_id,
                            token_version=existing.token_version,
                            jti=new_jti,
                            settings=self._settings,
                            expires_at=next_exp,
                        )
                        existing.token_hash = new_hash
                        existing.expires_at = returned_exp
                    await self._session.commit()
                    return WidgetSessionResponse(
                        session_token=returned_token,
                        visitor_id=existing.public_visitor_id,
                        expires_at=returned_exp,
                        restored=True,
                        visitor=WidgetVisitorProfile(
                            visitor_id=existing.public_visitor_id,
                            name=existing.visitor_name,
                            email=existing.visitor_email,
                        ),
                        active_conversation_id=existing.last_conversation_id,
                    )

        public_visitor_id = f"vis_{secrets.token_urlsafe(18)}"
        jti = secrets.token_hex(16)
        expires_at = now + timedelta(hours=self._settings.WIDGET_SESSION_EXPIRE_HOURS)
        new_session = WidgetVisitorSession(
            organization_id=widget.organization_id,
            widget_config_id=widget.id,
            public_visitor_id=public_visitor_id,
            token_hash="pending",
            token_version=1,
            status="active",
            origin_domain=origin_domain,
            visitor_name=payload.visitor_name,
            visitor_email=str(payload.visitor_email).lower() if payload.visitor_email else None,
            ip_prefix=mask_ip_address(client_ip),
            user_agent=(user_agent or "")[:250] or None,
            expires_at=expires_at,
            last_seen_at=now,
        )
        self._session.add(new_session)
        await self._session.flush()

        token, resolved_exp, token_hash = create_widget_session_token(
            session_id=new_session.id,
            organization_id=widget.organization_id,
            widget_config_id=widget.id,
            public_visitor_id=public_visitor_id,
            token_version=new_session.token_version,
            jti=jti,
            settings=self._settings,
            expires_at=expires_at,
        )
        new_session.token_hash = token_hash
        new_session.expires_at = resolved_exp

        await self._ensure_visitor_customer(
            widget=widget,
            visitor_session=new_session,
            visitor_name=payload.visitor_name,
            visitor_email=str(payload.visitor_email) if payload.visitor_email else None,
            now=now,
        )
        await self._session.commit()

        return WidgetSessionResponse(
            session_token=token,
            visitor_id=public_visitor_id,
            expires_at=resolved_exp,
            restored=False,
            visitor=WidgetVisitorProfile(
                visitor_id=public_visitor_id,
                name=new_session.visitor_name,
                email=new_session.visitor_email,
            ),
            active_conversation_id=None,
        )

    # ------------------------------------------------------------------
    # Message & Conversation Hydration (Strictly Visitor-Safe!)
    # ------------------------------------------------------------------

    @staticmethod
    def _hydrate_visitor_message(
        msg: ConversationMessage,
        *,
        widget: WidgetConfig,
        visitor_session: WidgetVisitorSession,
        agent_names: dict[UUID, str],
    ) -> WidgetMessageItem:
        meta = dict(msg.message_metadata or {})
        raw_citations = meta.get("citations") or []
        citations: list[WidgetCitationItem] = []
        for item in raw_citations:
            if not isinstance(item, dict):
                continue
            try:
                citations.append(
                    WidgetCitationItem(
                        rank=int(item.get("rank", len(citations) + 1)),
                        title=str(item.get("title") or "Help Document"),
                        source_name=item.get("source_name"),
                        section_heading=item.get("section_heading"),
                        page_number=item.get("page_number"),
                        excerpt=item.get("excerpt"),
                    )
                )
            except Exception:
                continue

        if msg.sender_type == "customer":
            sender_label = visitor_session.visitor_name or "You"
        elif msg.sender_type == "ai":
            sender_label = widget.display_name
        elif msg.sender_type == "agent" and msg.sender_user_id:
            sender_label = agent_names.get(msg.sender_user_id, "Support Agent")
        else:
            sender_label = "Support Desk"

        return WidgetMessageItem(
            id=msg.id,
            conversation_id=msg.conversation_id,
            message_sequence=msg.message_sequence,
            sender_type=msg.sender_type,  # type: ignore[arg-type]
            sender_label=sender_label,
            body=msg.body,
            created_at=msg.created_at,
            citations=citations,
            ai_status=meta.get("ai_status"),
            can_request_human=bool(meta.get("can_request_human", False)),
        )

    async def _hydrate_visitor_conversation(
        self,
        *,
        widget: WidgetConfig,
        visitor_session: WidgetVisitorSession,
        conv: Conversation,
        include_messages: bool = True,
    ) -> WidgetConversationItem:
        messages: list[WidgetMessageItem] = []
        if include_messages:
            rows = await self._repo.list_public_messages_for_visitor(
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                limit=100,
            )
            agent_ids = {r.sender_user_id for r in rows if r.sender_user_id}
            agent_names = await self._repo.resolve_agent_display_names(agent_ids)
            messages = [
                self._hydrate_visitor_message(
                    row,
                    widget=widget,
                    visitor_session=visitor_session,
                    agent_names=agent_names,
                )
                for row in rows
            ]

        ticket_map = await self._repo.get_linked_ticket_reference_map(
            organization_id=widget.organization_id,
            conversation_ids=[conv.id],
        )
        return WidgetConversationItem(
            id=conv.id,
            reference_code=conv.reference_code,
            subject=conv.subject,
            status=conv.status,
            is_escalated=conv.is_escalated,
            human_participated=conv.human_participated,
            ai_participated=conv.ai_participated,
            ticket_reference_code=ticket_map.get(conv.id),
            last_message_at=conv.last_message_at,
            created_at=conv.created_at,
            messages=messages,
        )

    # ------------------------------------------------------------------
    # Visitor Conversation & Messaging Lifecycle
    # ------------------------------------------------------------------

    async def list_visitor_conversations(
        self,
        *,
        session_token: str | None,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> WidgetConversationListResponse:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
        )
        rows = await self._repo.list_visitor_conversations(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            limit=20,
        )
        ticket_map = await self._repo.get_linked_ticket_reference_map(
            organization_id=widget.organization_id,
            conversation_ids=[r.id for r in rows],
        )
        items = [
            WidgetConversationItem(
                id=conv.id,
                reference_code=conv.reference_code,
                subject=conv.subject,
                status=conv.status,
                is_escalated=conv.is_escalated,
                human_participated=conv.human_participated,
                ai_participated=conv.ai_participated,
                ticket_reference_code=ticket_map.get(conv.id),
                last_message_at=conv.last_message_at,
                created_at=conv.created_at,
                messages=[],
            )
            for conv in rows
        ]
        return WidgetConversationListResponse(items=items)

    async def get_visitor_conversation(
        self,
        *,
        session_token: str | None,
        conversation_id: UUID,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> WidgetConversationItem:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
        )
        conv = await self._repo.get_visitor_conversation(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        return await self._hydrate_visitor_conversation(
            widget=widget,
            visitor_session=visitor_session,
            conv=conv,
            include_messages=True,
        )

    async def start_conversation(
        self,
        *,
        session_token: str | None,
        payload: WidgetStartConversationRequest,
        header_origin: str | None,
        header_referer: str | None,
    ) -> WidgetSendMessageResponse:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=payload.host_origin,
        )
        await widget_message_rate_limiter.enforce(
            key=f"widget_msg:{widget.organization_id}:{visitor_session.id}",
            max_requests=self._settings.WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )

        effective_email = (
            str(payload.visitor_email).lower()
            if payload.visitor_email
            else visitor_session.visitor_email
        )
        if widget.require_visitor_email and not effective_email:
            raise AppError(
                "Please enter your email address before starting a support conversation.",
                code="visitor_email_required",
                status_code=422,
            )

        now = datetime.now(UTC)
        customer = await self._ensure_visitor_customer(
            widget=widget,
            visitor_session=visitor_session,
            visitor_name=payload.visitor_name,
            visitor_email=effective_email,
            now=now,
        )
        seq_num, ref_code = await self._inbox_repo.next_conversation_sequence(
            widget.organization_id
        )
        preview = _preview_text(payload.message)
        conv = Conversation(
            organization_id=widget.organization_id,
            customer_id=customer.id,
            sequence_number=seq_num,
            reference_code=ref_code,
            subject=payload.subject or preview[:120],
            channel="support_widget",
            status="open",
            priority="medium",
            last_message_at=now,
            last_message_preview=preview,
            last_public_message_preview=preview,
            first_customer_message_at=now,
            human_participated=False,
            ai_participated=False,
            custom_metadata={
                "widget_config_id": str(widget.id),
                "widget_session_id": str(visitor_session.id),
                "public_visitor_id": visitor_session.public_visitor_id,
                "origin_domain": visitor_session.origin_domain,
            },
            version=1,
        )
        self._session.add(conv)
        await self._session.flush()

        cust_msg = ConversationMessage(
            organization_id=widget.organization_id,
            conversation_id=conv.id,
            message_sequence=1,
            sender_type="customer",
            sender_user_id=None,
            sender_customer_id=customer.id,
            body=payload.message,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            message_metadata={"channel": "support_widget"},
        )
        self._session.add(cust_msg)
        await self._session.flush()

        await self._repo.touch_visitor_session(
            visitor_session,
            now=now,
            last_conversation_id=conv.id,
        )
        self._inbox_repo.add_customer_activity(
            organization_id=widget.organization_id,
            customer_id=customer.id,
            conversation_id=conv.id,
            event_type="conversation.started",
            summary=f"Visitor started widget chat {conv.reference_code}.",
            actor_user_id=None,
        )
        self._onb_repo.add_operational_event(
            organization_id=widget.organization_id,
            event_type="widget.conversation_started",
            category="support",
            outcome="success",
            actor_user_id=None,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Customer started support widget conversation {conv.reference_code}.",
        )

        ai_msg = await self._ai.maybe_reply_to_visitor_turn(
            organization_id=widget.organization_id,
            widget_config=widget,
            conversation=conv,
            latest_customer_message=cust_msg,
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(widget.organization_id, self._settings)

        events: list[RealtimeEvent] = [
            inbox_realtime_broker.build_event(
                event_type="conversation.created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=customer.id,
                visibility="public",
                payload={"channel": "support_widget"},
            ),
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=customer.id,
                visibility="public",
                payload={"sender_type": "customer", "message_id": str(cust_msg.id)},
            ),
        ]
        if ai_msg is not None:
            events.append(
                inbox_realtime_broker.build_event(
                    event_type="message.created",
                    organization_id=widget.organization_id,
                    conversation_id=conv.id,
                    customer_id=customer.id,
                    visibility="public",
                    payload={"sender_type": "ai", "message_id": str(ai_msg.id)},
                )
            )
        for ev in events:
            await inbox_realtime_broker.publish(ev, self._settings)

        hydrated_conv = await self._hydrate_visitor_conversation(
            widget=widget,
            visitor_session=visitor_session,
            conv=conv,
            include_messages=True,
        )
        hydrated_cust = self._hydrate_visitor_message(
            cust_msg, widget=widget, visitor_session=visitor_session, agent_names={}
        )
        hydrated_ai = (
            self._hydrate_visitor_message(
                ai_msg, widget=widget, visitor_session=visitor_session, agent_names={}
            )
            if ai_msg is not None
            else None
        )
        return WidgetSendMessageResponse(
            conversation=hydrated_conv,
            customer_message=hydrated_cust,
            ai_message=hydrated_ai,
        )

    async def send_visitor_message(
        self,
        *,
        session_token: str | None,
        conversation_id: UUID,
        payload: WidgetSendMessageRequest,
        header_origin: str | None,
        header_referer: str | None,
    ) -> WidgetSendMessageResponse:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=payload.host_origin,
        )
        await widget_message_rate_limiter.enforce(
            key=f"widget_msg:{widget.organization_id}:{visitor_session.id}",
            max_requests=self._settings.WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )

        conv = await self._repo.get_visitor_conversation(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        if conv.status == "closed":
            raise AppError(
                "This conversation is closed. Please start a new conversation.",
                code="conversation_closed",
                status_code=409,
            )

        if payload.client_message_id:
            existing = await self._inbox_repo.find_message_by_idempotency(
                widget.organization_id, conv.id, payload.client_message_id.strip()
            )
            if existing is not None:
                hydrated_conv = await self._hydrate_visitor_conversation(
                    widget=widget,
                    visitor_session=visitor_session,
                    conv=conv,
                    include_messages=True,
                )
                return WidgetSendMessageResponse(
                    conversation=hydrated_conv,
                    customer_message=self._hydrate_visitor_message(
                        existing, widget=widget, visitor_session=visitor_session, agent_names={}
                    ),
                    ai_message=None,
                )

        now = datetime.now(UTC)
        if conv.status == "resolved":
            conv.status = "open"
            conv.reopened_at = now
            conv.reopen_count = (conv.reopen_count or 0) + 1

        seq = await self._inbox_repo.next_message_sequence(conv.id)
        cust_msg = ConversationMessage(
            organization_id=widget.organization_id,
            conversation_id=conv.id,
            message_sequence=seq,
            sender_type="customer",
            sender_user_id=None,
            sender_customer_id=visitor_session.customer_id,
            body=payload.body,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            idempotency_key=payload.client_message_id.strip()
            if payload.client_message_id
            else None,
            message_metadata={"channel": "support_widget"},
        )
        self._session.add(cust_msg)

        preview = _preview_text(payload.body)
        conv.last_message_at = now
        conv.last_message_preview = preview
        conv.last_public_message_preview = preview
        if conv.first_customer_message_at is None:
            conv.first_customer_message_at = now
        conv.version += 1
        await self._session.flush()

        await self._repo.touch_visitor_session(
            visitor_session,
            now=now,
            last_conversation_id=conv.id,
        )

        ai_msg = await self._ai.maybe_reply_to_visitor_turn(
            organization_id=widget.organization_id,
            widget_config=widget,
            conversation=conv,
            latest_customer_message=cust_msg,
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(widget.organization_id, self._settings)

        events: list[RealtimeEvent] = [
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=conv.customer_id,
                assigned_user_id=conv.assigned_user_id,
                visibility="public",
                payload={"sender_type": "customer", "message_id": str(cust_msg.id)},
            )
        ]
        if ai_msg is not None:
            events.append(
                inbox_realtime_broker.build_event(
                    event_type="message.created",
                    organization_id=widget.organization_id,
                    conversation_id=conv.id,
                    customer_id=conv.customer_id,
                    assigned_user_id=conv.assigned_user_id,
                    visibility="public",
                    payload={"sender_type": "ai", "message_id": str(ai_msg.id)},
                )
            )
        for ev in events:
            await inbox_realtime_broker.publish(ev, self._settings)

        hydrated_conv = await self._hydrate_visitor_conversation(
            widget=widget,
            visitor_session=visitor_session,
            conv=conv,
            include_messages=True,
        )
        hydrated_cust = self._hydrate_visitor_message(
            cust_msg, widget=widget, visitor_session=visitor_session, agent_names={}
        )
        hydrated_ai = (
            self._hydrate_visitor_message(
                ai_msg, widget=widget, visitor_session=visitor_session, agent_names={}
            )
            if ai_msg is not None
            else None
        )
        return WidgetSendMessageResponse(
            conversation=hydrated_conv,
            customer_message=hydrated_cust,
            ai_message=hydrated_ai,
        )

    async def request_human_handoff(
        self,
        *,
        session_token: str | None,
        conversation_id: UUID,
        payload: WidgetHandoffRequest,
        header_origin: str | None,
        header_referer: str | None,
    ) -> WidgetConversationItem:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=payload.host_origin,
        )
        await widget_message_rate_limiter.enforce(
            key=f"widget_msg:{widget.organization_id}:{visitor_session.id}",
            max_requests=self._settings.WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )
        if not widget.human_handoff_enabled:
            raise AppError(
                "Human agent handoff is disabled for this support widget.",
                code="human_handoff_disabled",
                status_code=403,
            )

        conv = await self._repo.get_visitor_conversation(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        if conv.status == "closed":
            raise AppError(
                "Cannot transfer a closed conversation.",
                code="conversation_closed",
                status_code=409,
            )

        now = datetime.now(UTC)
        if payload.visitor_name or payload.visitor_email:
            await self._ensure_visitor_customer(
                widget=widget,
                visitor_session=visitor_session,
                visitor_name=payload.visitor_name,
                visitor_email=str(payload.visitor_email) if payload.visitor_email else None,
                now=now,
            )

        cal: BusinessHoursCalendar | None = None
        if widget.business_hours_calendar_id is not None:
            cal = await self._repo.get_calendar_for_org(
                widget.organization_id, widget.business_hours_calendar_id
            )
        is_online, _ = evaluate_business_hours_status(
            cal, enforce=widget.enforce_business_hours, now=now
        )

        notice_body = (
            "Your request has been transferred to a human support specialist. "
            "An agent will respond here shortly."
            if is_online
            else widget.offline_message
        )
        seq = await self._inbox_repo.next_message_sequence(conv.id)
        sys_msg = ConversationMessage(
            organization_id=widget.organization_id,
            conversation_id=conv.id,
            message_sequence=seq,
            sender_type="system",
            body=notice_body,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            message_metadata={
                "event": "human_handoff_requested",
                "is_online": is_online,
            },
        )
        self._session.add(sys_msg)

        conv.is_escalated = True
        conv.escalated_at = now
        conv.escalation_reason = (payload.reason or "Customer requested human support via widget.")[
            :500
        ]
        if conv.status == "resolved":
            conv.status = "open"
            conv.reopened_at = now
            conv.reopen_count = (conv.reopen_count or 0) + 1
        conv.last_message_at = now
        preview = _preview_text(notice_body)
        conv.last_message_preview = preview
        conv.last_public_message_preview = preview
        conv.version += 1

        self._inbox_repo.add_customer_activity(
            organization_id=widget.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="conversation.escalated",
            summary=f"Visitor requested human support on {conv.reference_code}.",
            actor_user_id=None,
        )
        self._onb_repo.add_operational_event(
            organization_id=widget.organization_id,
            event_type="widget.human_handoff_requested",
            category="support",
            outcome="info",
            actor_user_id=None,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Visitor requested human handoff on {conv.reference_code}.",
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(widget.organization_id, self._settings)

        for ev in (
            inbox_realtime_broker.build_event(
                event_type="conversation.escalated",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=conv.customer_id,
                assigned_user_id=conv.assigned_user_id,
                visibility="public",
                payload={"is_online": is_online},
            ),
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=conv.customer_id,
                assigned_user_id=conv.assigned_user_id,
                visibility="public",
                payload={"sender_type": "system", "message_id": str(sys_msg.id)},
            ),
        ):
            await inbox_realtime_broker.publish(ev, self._settings)

        return await self._hydrate_visitor_conversation(
            widget=widget,
            visitor_session=visitor_session,
            conv=conv,
            include_messages=True,
        )

    async def create_ticket_from_conversation(
        self,
        *,
        session_token: str | None,
        conversation_id: UUID,
        payload: WidgetCreateTicketRequest,
        header_origin: str | None,
        header_referer: str | None,
    ) -> WidgetTicketResponse:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=payload.host_origin,
        )
        await widget_message_rate_limiter.enforce(
            key=f"widget_msg:{widget.organization_id}:{visitor_session.id}",
            max_requests=self._settings.WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )
        if not widget.ticket_escalation_enabled:
            raise AppError(
                "Support ticket creation is disabled for this widget.",
                code="ticket_escalation_disabled",
                status_code=403,
            )

        conv = await self._repo.get_visitor_conversation(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")

        now = datetime.now(UTC)
        if payload.visitor_name or payload.visitor_email:
            await self._ensure_visitor_customer(
                widget=widget,
                visitor_session=visitor_session,
                visitor_name=payload.visitor_name,
                visitor_email=str(payload.visitor_email) if payload.visitor_email else None,
                now=now,
            )

        existing_ticket = await self._repo.find_ticket_linked_to_conversation(
            organization_id=widget.organization_id,
            conversation_id=conv.id,
        )
        if existing_ticket is not None:
            public_msgs = await self._repo.list_public_messages_for_visitor(
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                limit=100,
            )
            existing_notice = next(
                (
                    m
                    for m in reversed(public_msgs)
                    if m.sender_type == "system"
                    and (m.message_metadata or {}).get("ticket_reference_code")
                    == existing_ticket.reference_code
                ),
                None,
            )
            if existing_notice is None:
                seq = await self._inbox_repo.next_message_sequence(conv.id)
                notice = (
                    f"Support ticket {existing_ticket.reference_code} "
                    "is already tracking this inquiry."
                )
                existing_notice = ConversationMessage(
                    organization_id=widget.organization_id,
                    conversation_id=conv.id,
                    message_sequence=seq,
                    sender_type="system",
                    body=notice,
                    content_format="plain_text",
                    visibility="public",
                    delivery_status="delivered",
                    message_metadata={"ticket_reference_code": existing_ticket.reference_code},
                )
                self._session.add(existing_notice)
                await self._session.commit()
            return WidgetTicketResponse(
                ticket_reference_code=existing_ticket.reference_code,
                subject=existing_ticket.subject,
                status=existing_ticket.status,
                message=self._hydrate_visitor_message(
                    existing_notice,
                    widget=widget,
                    visitor_session=visitor_session,
                    agent_names={},
                ),
            )

        seq_num, ref_code = await self._ticket_repo.next_ticket_sequence(widget.organization_id)
        description = payload.description or (
            conv.last_public_message_preview or f"Customer request from {conv.reference_code}."
        )
        ticket = Ticket(
            organization_id=widget.organization_id,
            customer_id=conv.customer_id,
            primary_conversation_id=conv.id,
            sequence_number=seq_num,
            reference_code=ref_code,
            subject=payload.subject,
            description=description,
            status="new",
            priority="medium",
            source="conversation",
            created_by_user_id=None,
            custom_metadata={
                "origin_channel": "support_widget",
                "widget_config_id": str(widget.id),
                "widget_session_id": str(visitor_session.id),
            },
            version=1,
        )
        self._session.add(ticket)
        await self._session.flush()

        self._session.add(
            TicketConversationLink(
                organization_id=widget.organization_id,
                ticket_id=ticket.id,
                conversation_id=conv.id,
                link_type="primary",
                linked_by_user_id=None,
            )
        )
        await self._sla.initialize_ticket_clocks(ticket, now)

        self._ticket_repo.add_ticket_event(
            organization_id=widget.organization_id,
            ticket_id=ticket.id,
            event_type="ticket.created",
            actor_type="customer",
            actor_user_id=None,
            summary=f"Visitor created ticket {ticket.reference_code} from widget chat.",
            event_metadata={
                "source": "conversation",
                "origin_channel": "support_widget",
                "conversation_id": str(conv.id),
            },
        )
        self._inbox_repo.add_customer_activity(
            organization_id=widget.organization_id,
            customer_id=conv.customer_id,
            conversation_id=conv.id,
            event_type="ticket.created",
            summary=f"Created support ticket {ticket.reference_code}: {ticket.subject}",
            actor_user_id=None,
        )

        notice_body = f"Support ticket {ticket.reference_code} has been created: {ticket.subject}."
        msg_seq = await self._inbox_repo.next_message_sequence(conv.id)
        sys_msg = ConversationMessage(
            organization_id=widget.organization_id,
            conversation_id=conv.id,
            message_sequence=msg_seq,
            sender_type="system",
            body=notice_body,
            content_format="plain_text",
            visibility="public",
            delivery_status="delivered",
            message_metadata={
                "event": "ticket_created",
                "ticket_reference_code": ticket.reference_code,
            },
        )
        self._session.add(sys_msg)

        conv.is_escalated = True
        conv.escalated_at = conv.escalated_at or now
        conv.last_message_at = now
        conv.last_message_preview = _preview_text(notice_body)
        conv.last_public_message_preview = _preview_text(notice_body)
        conv.version += 1

        self._onb_repo.add_operational_event(
            organization_id=widget.organization_id,
            event_type="widget.ticket_created",
            category="support",
            outcome="success",
            actor_user_id=None,
            subject_type="ticket",
            subject_id=ticket.id,
            summary=f"Visitor created ticket {ticket.reference_code} via support widget.",
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(widget.organization_id, self._settings)

        for ev in (
            inbox_realtime_broker.build_event(
                event_type="conversation.ticket_created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=conv.customer_id,
                assigned_user_id=conv.assigned_user_id,
                visibility="public",
                payload={"ticket_reference_code": ticket.reference_code},
            ),
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                customer_id=conv.customer_id,
                assigned_user_id=conv.assigned_user_id,
                visibility="public",
                payload={"sender_type": "system", "message_id": str(sys_msg.id)},
            ),
        ):
            await inbox_realtime_broker.publish(ev, self._settings)

        return WidgetTicketResponse(
            ticket_reference_code=ticket.reference_code,
            subject=ticket.subject,
            status=ticket.status,
            message=self._hydrate_visitor_message(
                sys_msg, widget=widget, visitor_session=visitor_session, agent_names={}
            ),
        )

    async def close_visitor_conversation(
        self,
        *,
        session_token: str | None,
        conversation_id: UUID,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> WidgetConversationItem:
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
        )
        conv = await self._repo.get_visitor_conversation(
            organization_id=widget.organization_id,
            visitor_session=visitor_session,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise NotFoundError("Conversation not found.", code="conversation_not_found")
        if conv.status != "closed":
            now = datetime.now(UTC)
            seq = await self._inbox_repo.next_message_sequence(conv.id)
            notice = "Conversation ended by visitor."
            sys_msg = ConversationMessage(
                organization_id=widget.organization_id,
                conversation_id=conv.id,
                message_sequence=seq,
                sender_type="system",
                body=notice,
                content_format="plain_text",
                visibility="public",
                delivery_status="delivered",
                message_metadata={"event": "visitor_closed"},
            )
            self._session.add(sys_msg)
            conv.status = "closed"
            conv.closed_at = now
            conv.last_message_at = now
            conv.last_message_preview = notice
            conv.last_public_message_preview = notice
            conv.version += 1
            await self._session.commit()
            await invalidate_org_dashboard_cache(widget.organization_id, self._settings)
            await inbox_realtime_broker.publish(
                inbox_realtime_broker.build_event(
                    event_type="conversation.status_changed",
                    organization_id=widget.organization_id,
                    conversation_id=conv.id,
                    customer_id=conv.customer_id,
                    assigned_user_id=conv.assigned_user_id,
                    visibility="public",
                    payload={"status": "closed"},
                ),
                self._settings,
            )

        return await self._hydrate_visitor_conversation(
            widget=widget,
            visitor_session=visitor_session,
            conv=conv,
            include_messages=True,
        )

    async def rotate_visitor_session(
        self,
        *,
        session_token: str | None,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> WidgetSessionResponse:
        """Issue a rotated token and invalidate replay of the superseded token."""
        widget, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
        )
        now = datetime.now(UTC)
        visitor_session.token_version += 1
        visitor_session.last_seen_at = now
        next_exp = now + timedelta(hours=self._settings.WIDGET_SESSION_EXPIRE_HOURS)
        new_jti = secrets.token_hex(16)
        new_token, resolved_exp, new_hash = create_widget_session_token(
            session_id=visitor_session.id,
            organization_id=widget.organization_id,
            widget_config_id=widget.id,
            public_visitor_id=visitor_session.public_visitor_id,
            token_version=visitor_session.token_version,
            jti=new_jti,
            settings=self._settings,
            expires_at=next_exp,
        )
        visitor_session.token_hash = new_hash
        visitor_session.expires_at = resolved_exp
        await self._session.commit()
        return WidgetSessionResponse(
            session_token=new_token,
            visitor_id=visitor_session.public_visitor_id,
            expires_at=resolved_exp,
            restored=True,
            visitor=WidgetVisitorProfile(
                visitor_id=visitor_session.public_visitor_id,
                name=visitor_session.visitor_name,
                email=visitor_session.visitor_email,
            ),
            active_conversation_id=visitor_session.last_conversation_id,
        )

    async def revoke_visitor_session(
        self,
        *,
        session_token: str | None,
        header_origin: str | None,
        header_referer: str | None,
        host_origin: str | None = None,
    ) -> WidgetSessionRevokeResponse:
        """Invalidate the active visitor session server-side immediately."""
        _, visitor_session = await self.verify_visitor_session_token(
            session_token=session_token,
            header_origin=header_origin,
            header_referer=header_referer,
            host_origin=host_origin,
        )
        now = datetime.now(UTC)
        visitor_session.status = "revoked"
        visitor_session.revoked_at = now
        visitor_session.token_version += 1
        visitor_session.token_hash = hash_token(secrets.token_hex(32))
        await self._session.commit()
        return WidgetSessionRevokeResponse(
            session_id=visitor_session.id,
            visitor_id=visitor_session.public_visitor_id,
            status="revoked",
            revoked_at=now,
        )

    async def admin_revoke_visitor_session(
        self,
        *,
        tenant: TenantContext,
        session_id: UUID,
        request_id: str | None = None,
    ) -> WidgetSessionRevokeResponse:
        """Allow workspace admins to revoke any tenant visitor session immediately."""
        if not self._authz.has_any_permission(
            tenant.permissions, ("widget.manage", "organization.settings.manage")
        ):
            raise AuthorizationError("Missing permission widget.manage to revoke sessions.")

        visitor_session = await self._repo.get_visitor_session(
            organization_id=tenant.organization_id,
            session_id=session_id,
        )
        if visitor_session is None:
            raise NotFoundError("Visitor session not found.", code="widget_session_not_found")

        now = datetime.now(UTC)
        visitor_session.status = "revoked"
        visitor_session.revoked_at = now
        visitor_session.token_version += 1
        visitor_session.token_hash = hash_token(secrets.token_hex(32))
        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="widget.session.revoked",
            target_type="widget_visitor_session",
            target_id=visitor_session.id,
            request_id=request_id,
            event_metadata={"public_visitor_id": visitor_session.public_visitor_id},
        )
        await self._session.commit()
        return WidgetSessionRevokeResponse(
            session_id=visitor_session.id,
            visitor_id=visitor_session.public_visitor_id,
            status="revoked",
            revoked_at=now,
        )
