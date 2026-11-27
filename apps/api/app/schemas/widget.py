"""Pydantic v2 schemas and sanitizers for support widget administration and runtime."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

_SCRIPT_STYLE_RE = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def sanitize_widget_text(value: str) -> str:
    """Strip unsafe script/style blocks, HTML tags, and control characters from text."""
    cleaned = _SCRIPT_STYLE_RE.sub(" ", value)
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    lines = [" ".join(part.split()) for part in cleaned.splitlines()]
    normalized = "\n".join(line for line in lines if line)
    return normalized.strip()


def normalize_widget_domain(raw: str) -> str:
    """Validate and canonicalize an allowed website hostname or bounded subdomain wildcard."""
    candidate = raw.strip().lower()
    if not candidate or len(candidate) > 253:
        raise ValueError("Allowed domain must be between 1 and 253 characters.")
    if (
        "://" in candidate
        or "/" in candidate
        or "@" in candidate
        or "?" in candidate
        or "#" in candidate
    ):
        raise ValueError(
            "Enter hostnames without protocol or path "
            "(for example 'example.com' or '*.example.com')."
        )
    if candidate in {"*", "*.*"}:
        raise ValueError("Global wildcard '*' is not permitted in allowed_domains.")

    wildcard = candidate.startswith("*.")
    host_with_port = candidate[2:] if wildcard else candidate
    if "*" in host_with_port:
        raise ValueError("Wildcards are only supported as a leading '*.' subdomain prefix.")

    host = host_with_port
    if ":" in host_with_port:
        host_part, port_part = host_with_port.rsplit(":", 1)
        if not port_part.isdigit() or not (1 <= int(port_part) <= 65535):
            raise ValueError(f"Invalid port in allowed domain '{raw}'.")
        host = host_part

    labels = host.split(".")
    if wildcard and len(labels) < 2:
        raise ValueError(
            "Wildcard domains must specify at least a domain and TLD (e.g. '*.example.com')."
        )
    if len(labels) == 1:
        if host != "localhost":
            raise ValueError(f"Invalid domain '{raw}'.")
    else:
        for label in labels:
            if not _DOMAIN_LABEL_RE.match(label):
                raise ValueError(f"Invalid hostname label '{label}' in allowed domain '{raw}'.")
    return candidate


def validate_widget_logo_url(raw: str | None) -> str | None:
    """Allow safe HTTPS or root-relative image paths while rejecting javascript:/data: URIs."""
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("Company logo URL must not exceed 500 characters.")
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("Company logo URL must use https:// or a root-relative path.")
    return cleaned


class WidgetKnowledgeCollectionOption(BaseModel):
    """Non-restricted workspace knowledge collection available for widget customer AI answers."""

    id: UUID
    name: str
    slug: str
    description: str | None = None
    document_count: int = 0
    is_selected: bool = False


class WidgetBusinessHoursOption(BaseModel):
    """Business hours calendar option available to bind widget online/offline status."""

    id: UUID
    name: str
    timezone: str
    is_default: bool = False


class WidgetAdminConfigData(BaseModel):
    """Administrative configuration state for an organization's embeddable support widget."""

    id: UUID
    public_widget_key: str
    display_name: str
    brand_name: str | None = None
    primary_color: str
    launcher_position: Literal["bottom_right", "bottom_left"]
    appearance: Literal["light", "dark"]
    greeting_message: str
    welcome_message: str | None = None
    offline_message: str
    assistant_avatar_initial: str
    company_logo_url: str | None = None
    welcome_suggestions: list[str]
    language: str
    enabled: bool
    ai_enabled: bool
    human_handoff_enabled: bool
    ticket_escalation_enabled: bool
    allowed_domains: list[str]
    selected_collection_ids: list[UUID]
    business_hours_calendar_id: UUID | None = None
    enforce_business_hours: bool
    collect_visitor_name: bool
    collect_visitor_email: bool
    require_visitor_email: bool
    version: int
    updated_at: datetime


class WidgetAdminConfigResponse(BaseModel):
    """Full widget management payload including install snippet and workspace reference options."""

    widget: WidgetAdminConfigData
    embed_script_html: str
    script_url: str
    iframe_url_preview: str
    available_collections: list[WidgetKnowledgeCollectionOption]
    available_calendars: list[WidgetBusinessHoursOption]
    currently_open: bool
    business_hours_note: str | None = None


class UpdateWidgetAdminConfigRequest(BaseModel):
    """Validated widget settings update submitted from /app/settings/widget."""

    display_name: str = Field(min_length=2, max_length=120)
    brand_name: str | None = Field(default=None, max_length=120)
    primary_color: str = Field(default="#1B5E4A", min_length=7, max_length=7)
    launcher_position: Literal["bottom_right", "bottom_left"] = "bottom_right"
    appearance: Literal["light", "dark"] = "light"
    greeting_message: str = Field(min_length=4, max_length=500)
    welcome_message: str | None = Field(default=None, max_length=500)
    offline_message: str = Field(
        default=(
            "Our support team is currently offline. Leave your message and email "
            "so we can follow up."
        ),
        min_length=4,
        max_length=500,
    )
    assistant_avatar_initial: str = Field(default="S", min_length=1, max_length=4)
    company_logo_url: str | None = Field(default=None, max_length=500)
    welcome_suggestions: list[str] = Field(default_factory=list, max_length=5)
    language: str = Field(default="en", min_length=2, max_length=32)
    enabled: bool = True
    ai_enabled: bool = True
    human_handoff_enabled: bool = True
    ticket_escalation_enabled: bool = True
    allowed_domains: list[str] = Field(default_factory=list, max_length=50)
    selected_collection_ids: list[UUID] = Field(default_factory=list, max_length=30)
    business_hours_calendar_id: UUID | None = None
    enforce_business_hours: bool = False
    collect_visitor_name: bool = True
    collect_visitor_email: bool = True
    require_visitor_email: bool = False
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("display_name", "greeting_message", "offline_message", "language")
    @classmethod
    def _clean_required_text(cls, value: str) -> str:
        cleaned = sanitize_widget_text(value)
        if not cleaned:
            raise ValueError("Field cannot be blank or contain only unsafe HTML.")
        return cleaned

    @field_validator("brand_name", "welcome_message")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)
        return cleaned or None

    @field_validator("assistant_avatar_initial")
    @classmethod
    def _clean_avatar(cls, value: str) -> str:
        cleaned = sanitize_widget_text(value)[:4]
        return cleaned or "S"

    @field_validator("primary_color")
    @classmethod
    def _check_hex_color(cls, value: str) -> str:
        cleaned = value.strip()
        if not _HEX_COLOR_RE.match(cleaned):
            raise ValueError("Primary color must be a valid 6-digit hex color (e.g. #1B5E4A).")
        return cleaned.upper()

    @field_validator("company_logo_url")
    @classmethod
    def _check_logo_url(cls, value: str | None) -> str | None:
        return validate_widget_logo_url(value)

    @field_validator("welcome_suggestions")
    @classmethod
    def _clean_suggestions(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            s = sanitize_widget_text(item)[:120]
            if s and s.lower() not in seen:
                cleaned.append(s)
                seen.add(s.lower())
            if len(cleaned) >= 5:
                break
        return cleaned

    @field_validator("allowed_domains")
    @classmethod
    def _clean_domains(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not item.strip():
                continue
            dom = normalize_widget_domain(item)
            if dom not in seen:
                normalized.append(dom)
                seen.add(dom)
        return normalized

    @field_validator("selected_collection_ids")
    @classmethod
    def _dedupe_collections(cls, value: list[UUID]) -> list[UUID]:
        unique: list[UUID] = []
        seen: set[UUID] = set()
        for cid in value:
            if cid not in seen:
                unique.append(cid)
                seen.add(cid)
        return unique

    @model_validator(mode="after")
    def _validate_visitor_collection_rules(self) -> UpdateWidgetAdminConfigRequest:
        if self.require_visitor_email and not self.collect_visitor_email:
            self.collect_visitor_email = True
        return self


class WidgetPublicBootstrapResponse(BaseModel):
    """Customer-safe widget metadata (excludes secrets, internal IDs, and private config)."""

    widget_id: str
    enabled: bool
    display_name: str
    brand_name: str
    primary_color: str
    launcher_position: Literal["bottom_right", "bottom_left"]
    appearance: Literal["light", "dark"]
    greeting_message: str
    welcome_message: str
    offline_message: str
    assistant_avatar_initial: str
    company_logo_url: str | None = None
    welcome_suggestions: list[str]
    language: str
    ai_enabled: bool
    human_handoff_enabled: bool
    ticket_escalation_enabled: bool
    collect_visitor_name: bool
    collect_visitor_email: bool
    require_visitor_email: bool
    is_online: bool
    business_hours_note: str | None = None


class WidgetSessionInitRequest(BaseModel):
    """Create or restore a signed widget visitor session."""

    widget_id: str = Field(min_length=8, max_length=64)
    visitor_id: str | None = Field(default=None, min_length=8, max_length=80)
    session_token: str | None = Field(default=None, min_length=16, max_length=2048)
    rotate: bool = False
    host_origin: str | None = Field(default=None, max_length=512)
    visitor_name: str | None = Field(default=None, max_length=120)
    visitor_email: EmailStr | None = None

    @field_validator("visitor_name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)[:120]
        return cleaned or None


class WidgetSessionRevokeResponse(BaseModel):
    """Confirmation that a widget visitor session has been revoked server-side."""

    session_id: UUID
    visitor_id: str
    status: Literal["revoked"]
    revoked_at: datetime


class WidgetVisitorProfile(BaseModel):
    """Public visitor profile surfaced back inside the widget session."""

    visitor_id: str
    name: str | None = None
    email: str | None = None


class WidgetSessionResponse(BaseModel):
    """Signed widget visitor session credential and restoration metadata."""

    session_token: str
    visitor_id: str
    expires_at: datetime
    restored: bool
    visitor: WidgetVisitorProfile
    active_conversation_id: UUID | None = None


class WidgetCitationItem(BaseModel):
    """Customer-safe grounded document citation (excludes internal chunk UUIDs and scores)."""

    rank: int
    title: str
    source_name: str | None = None
    section_heading: str | None = None
    page_number: int | None = None
    excerpt: str | None = None


class WidgetMessageItem(BaseModel):
    """Customer-visible message turn rendered inside the embeddable widget."""

    id: UUID
    conversation_id: UUID
    message_sequence: int
    sender_type: Literal["customer", "ai", "agent", "system"]
    sender_label: str
    body: str
    created_at: datetime
    citations: list[WidgetCitationItem] = Field(default_factory=list)
    ai_status: str | None = None
    can_request_human: bool = False


class WidgetConversationItem(BaseModel):
    """Customer-safe summary and timeline for a single widget conversation."""

    id: UUID
    reference_code: str
    subject: str | None = None
    status: str
    is_escalated: bool
    human_participated: bool
    ai_participated: bool
    ticket_reference_code: str | None = None
    last_message_at: datetime | None = None
    created_at: datetime
    messages: list[WidgetMessageItem] = Field(default_factory=list)


class WidgetConversationListResponse(BaseModel):
    """Recent conversations owned exclusively by the authenticated widget visitor session."""

    items: list[WidgetConversationItem] = Field(default_factory=list)


class WidgetStartConversationRequest(BaseModel):
    """Start a new customer conversation from the embeddable support widget."""

    subject: str | None = Field(default=None, max_length=160)
    message: str = Field(min_length=1, max_length=2000)
    visitor_name: str | None = Field(default=None, max_length=120)
    visitor_email: EmailStr | None = None
    host_origin: str | None = None

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str) -> str:
        cleaned = sanitize_widget_text(value)
        if not cleaned:
            raise ValueError("Message cannot be empty or contain only unsafe HTML.")
        return cleaned

    @field_validator("subject")
    @classmethod
    def _clean_subject(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)[:160]
        return cleaned or None

    @field_validator("visitor_name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)[:120]
        return cleaned or None


class WidgetSendMessageRequest(BaseModel):
    """Post a follow-up customer message inside an active widget conversation."""

    body: str = Field(min_length=1, max_length=2000)
    client_message_id: str | None = Field(default=None, max_length=80)
    host_origin: str | None = None

    @field_validator("body")
    @classmethod
    def _clean_body(cls, value: str) -> str:
        cleaned = sanitize_widget_text(value)
        if not cleaned:
            raise ValueError("Message cannot be empty or contain only unsafe HTML.")
        return cleaned


class WidgetSendMessageResponse(BaseModel):
    """Result after delivering a visitor turn and optional grounded AI reply."""

    conversation: WidgetConversationItem
    customer_message: WidgetMessageItem
    ai_message: WidgetMessageItem | None = None


class WidgetHandoffRequest(BaseModel):
    """Visitor request to transfer the conversation to human support."""

    reason: str | None = Field(default=None, max_length=500)
    visitor_name: str | None = Field(default=None, max_length=120)
    visitor_email: EmailStr | None = None
    host_origin: str | None = None

    @field_validator("reason", "visitor_name")
    @classmethod
    def _clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)
        return cleaned or None


class WidgetCreateTicketRequest(BaseModel):
    """Request to open or link a support ticket from an active widget conversation."""

    subject: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    visitor_name: str | None = Field(default=None, max_length=120)
    visitor_email: EmailStr | None = None
    host_origin: str | None = None

    @field_validator("subject")
    @classmethod
    def _clean_subject(cls, value: str) -> str:
        cleaned = sanitize_widget_text(value)
        if len(cleaned) < 3:
            raise ValueError("Ticket subject must be at least 3 characters.")
        return cleaned

    @field_validator("description", "visitor_name")
    @classmethod
    def _clean_desc(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_widget_text(value)
        return cleaned or None


class WidgetTicketResponse(BaseModel):
    """Customer-safe confirmation after creating a support ticket from the widget."""

    ticket_reference_code: str
    subject: str
    status: str
    message: WidgetMessageItem
