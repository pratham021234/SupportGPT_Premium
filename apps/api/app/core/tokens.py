"""Cryptographic token generation, hashing, JWT access tokens, and rotating refresh tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Verified short-lived JWT access token claims."""

    user_id: UUID
    session_id: UUID
    organization_id: UUID | None
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ParsedRefreshToken:
    """Cryptographically verified components of a rotating refresh token."""

    session_id: UUID
    generation: int
    raw_token: str
    token_hash: str


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for persisted tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_one_time_token() -> tuple[str, str]:
    """Generate a high-entropy URL-safe token and its SHA-256 hash."""
    raw = secrets.token_urlsafe(32)
    return (raw, hash_token(raw))


def _sign_hmac(message: str, settings: Settings) -> str:
    secret = settings.SECRET_KEY.get_secret_value().encode("utf-8")
    return hmac.new(secret, message.encode("utf-8"), hashlib.sha256).hexdigest()


def create_access_token(
    *,
    user_id: UUID,
    session_id: UUID,
    organization_id: UUID | None,
    settings: Settings,
) -> str:
    """Create a short-lived HS256 JWT access token."""
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, object] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "org": str(organization_id) if organization_id else None,
        "typ": "access",
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY.get_secret_value(), algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims | None:
    """Decode and validate an access JWT, returning claims or None when invalid/expired."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["sub", "sid", "exp", "iat", "typ"]},
        )
        if payload.get("typ") != "access":
            return None
        org_raw = payload.get("org")
        return AccessTokenClaims(
            user_id=UUID(str(payload["sub"])),
            session_id=UUID(str(payload["sid"])),
            organization_id=UUID(str(org_raw)) if org_raw else None,
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
    except (InvalidTokenError, ValueError, KeyError, TypeError):
        return None


def issue_refresh_token(
    *,
    session_id: UUID,
    generation: int,
    settings: Settings,
) -> tuple[str, str]:
    """Create a signed, generation-tagged refresh token and its SHA-256 hash."""
    nonce = secrets.token_urlsafe(32)
    sig = _sign_hmac(f"refresh:{session_id}:{generation}:{nonce}", settings)
    raw = f"{session_id}.{generation}.{nonce}.{sig}"
    return (raw, hash_token(raw))


def parse_and_verify_refresh_token(
    raw_token: str,
    settings: Settings,
) -> ParsedRefreshToken | None:
    """Parse refresh token and verify its HMAC signature before DB comparison."""
    parts = raw_token.split(".")
    if len(parts) != 4:
        return None
    session_raw, gen_raw, nonce, provided_sig = parts
    try:
        session_id = UUID(session_raw)
        generation = int(gen_raw)
        if generation < 1 or not nonce:
            return None
    except ValueError:
        return None

    expected_sig = _sign_hmac(f"refresh:{session_id}:{generation}:{nonce}", settings)
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None

    return ParsedRefreshToken(
        session_id=session_id,
        generation=generation,
        raw_token=raw_token,
        token_hash=hash_token(raw_token),
    )


def create_csrf_token(settings: Settings) -> str:
    """Create a cryptographically signed double-submit CSRF token."""
    nonce = secrets.token_urlsafe(24)
    sig = _sign_hmac(f"csrf:{nonce}", settings)
    return f"{nonce}.{sig}"


def verify_csrf_token(token: str, settings: Settings) -> bool:
    """Verify format and HMAC signature of a double-submit CSRF token."""
    parts = token.split(".")
    if len(parts) != 2:
        return False
    nonce, provided_sig = parts
    if not nonce:
        return False
    expected_sig = _sign_hmac(f"csrf:{nonce}", settings)
    return hmac.compare_digest(provided_sig, expected_sig)
