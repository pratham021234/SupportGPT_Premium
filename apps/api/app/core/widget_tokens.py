"""Signed expiring token helpers for public customer widget visitor sessions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt

from app.core.config import Settings
from app.core.tokens import hash_token

_WIDGET_TOKEN_TYPE = "widget_visitor_session"
_WIDGET_JWT_ALGORITHM = "HS256"


@dataclass(frozen=True, slots=True)
class WidgetSessionClaims:
    """Verified claims extracted from a customer widget session token."""

    session_id: UUID
    organization_id: UUID
    widget_config_id: UUID
    public_visitor_id: str
    token_version: int
    exp: int
    jti: str


def create_widget_session_token(
    *,
    session_id: UUID,
    organization_id: UUID,
    widget_config_id: UUID,
    public_visitor_id: str,
    token_version: int,
    jti: str,
    settings: Settings,
    expires_at: datetime | None = None,
) -> tuple[str, datetime, str]:
    """Issue a signed HS256 visitor session JWT plus its expiration timestamp and SHA-256 hash."""
    now = datetime.now(UTC)
    resolved_exp = expires_at or (now + timedelta(hours=settings.WIDGET_SESSION_EXPIRE_HOURS))
    payload: dict[str, Any] = {
        "sub": str(session_id),
        "org_id": str(organization_id),
        "widget_config_id": str(widget_config_id),
        "visitor_id": public_visitor_id,
        "ver": token_version,
        "jti": jti,
        "type": _WIDGET_TOKEN_TYPE,
        "iat": int(now.timestamp()),
        "exp": int(resolved_exp.timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.SECRET_KEY.get_secret_value(),
        algorithm=_WIDGET_JWT_ALGORITHM,
    )
    return token, resolved_exp, hash_token(token)


def decode_widget_session_token(token: str, settings: Settings) -> WidgetSessionClaims | None:
    """Decode and verify a visitor session token signature, type, and expiration."""
    raw = token.strip()
    if not raw or len(raw) > 2048:
        return None
    try:
        payload = jwt.decode(
            raw,
            settings.SECRET_KEY.get_secret_value(),
            algorithms=[_WIDGET_JWT_ALGORITHM],
            options={
                "require": [
                    "sub",
                    "org_id",
                    "widget_config_id",
                    "visitor_id",
                    "ver",
                    "type",
                    "iat",
                    "exp",
                    "jti",
                ]
            },
        )
    except jwt.PyJWTError:
        return None

    if payload.get("type") != _WIDGET_TOKEN_TYPE:
        return None
    try:
        return WidgetSessionClaims(
            session_id=UUID(str(payload["sub"])),
            organization_id=UUID(str(payload["org_id"])),
            widget_config_id=UUID(str(payload["widget_config_id"])),
            public_visitor_id=str(payload["visitor_id"]),
            token_version=int(payload.get("ver", 1)),
            exp=int(payload["exp"]),
            jti=str(payload["jti"]),
        )
    except (ValueError, TypeError):
        return None
