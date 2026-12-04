"""Pydantic v2 authentication, registration, verification, and session schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.passwords import PASSWORD_MAX_LENGTH, validate_password_policy


class RegisterRequest(BaseModel):
    """Organization Owner self-registration payload."""

    full_name: str = Field(min_length=2, max_length=120)
    work_email: EmailStr
    organization_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    confirm_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    accept_terms: bool

    @field_validator("full_name", "organization_name", mode="before")
    @classmethod
    def _strip_names(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("work_email", mode="after")
    @classmethod
    def _normalize_email(cls, value: EmailStr) -> str:
        return value.strip().lower()

    @field_validator("password", mode="after")
    @classmethod
    def _check_password(cls, value: str) -> str:
        return validate_password_policy(value)

    @model_validator(mode="after")
    def _check_confirmation_and_terms(self) -> RegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if not self.accept_terms:
            raise ValueError("You must accept the Terms and Privacy Policy to continue.")
        return self


class RegisterResponse(BaseModel):
    """Truthful registration confirmation without exposing verification tokens."""

    user_id: UUID
    email: str
    organization_id: UUID
    organization_name: str
    verification_email_sent: bool
    delivery_status: Literal[
        "sent",
        "smtp_unconfigured",
        "provider_unconfigured",
        "delivery_failed",
        "dev_outbox",
    ]
    expires_in_hours: int
    message: str


class VerifyEmailRequest(BaseModel):
    """Single-use email verification token submission."""

    token: str = Field(min_length=16, max_length=512)

    @field_validator("token", mode="before")
    @classmethod
    def _strip_token(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class VerifyEmailResponse(BaseModel):
    """Result of verifying an email address."""

    verified: bool
    email: str | None = None
    message: str


class ResendVerificationRequest(BaseModel):
    """Request to resend an email verification link."""

    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def _normalize_email(cls, value: EmailStr) -> str:
        return value.strip().lower()


class LoginRequest(BaseModel):
    """Email and password authentication payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    remember_me: bool = False

    @field_validator("email", mode="after")
    @classmethod
    def _normalize_email(cls, value: EmailStr) -> str:
        return value.strip().lower()


class ForgotPasswordRequest(BaseModel):
    """Password reset request payload."""

    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def _normalize_email(cls, value: EmailStr) -> str:
        return value.strip().lower()


class ResetPasswordRequest(BaseModel):
    """Single-use token and new password payload."""

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    confirm_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("token", mode="before")
    @classmethod
    def _strip_token(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("new_password", mode="after")
    @classmethod
    def _check_password(cls, value: str) -> str:
        return validate_password_policy(value)

    @model_validator(mode="after")
    def _check_match(self) -> ResetPasswordRequest:
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class GenericActionResponse(BaseModel):
    """Non-enumerating status confirmation payload."""

    message: str
    email_delivery_configured: bool | None = None
    delivery_status: str | None = None


class OrganizationSummary(BaseModel):
    """Safe organization membership summary returned to authenticated users."""

    id: UUID
    name: str
    slug: str
    role: str
    roles: list[str] = Field(default_factory=list)
    role_names: list[str] = Field(default_factory=list)
    effective_permissions: list[str] = Field(default_factory=list)
    status: str
    is_default: bool


class UserProfile(BaseModel):
    """Safe authenticated user representation (never includes hashes or tokens)."""

    id: UUID
    full_name: str
    email: str
    is_email_verified: bool
    status: str
    memberships: list[OrganizationSummary]
    current_organization: OrganizationSummary | None = None
    is_platform_admin: bool = False
    platform_roles: list[str] = Field(default_factory=list)
    platform_permissions: list[str] = Field(default_factory=list)


class AuthSessionResponse(BaseModel):
    """Authenticated user profile + current session metadata."""

    user: UserProfile
    session_id: UUID
    csrf_token: str
    expires_at: datetime


class SessionInfoResponse(BaseModel):
    """Active session details exposed in /api/v1/auth/sessions."""

    id: UUID
    is_current: bool
    device_label: str | None
    user_agent: str | None
    ip_address_masked: str | None
    remember_me: bool
    created_at: datetime
    last_active_at: datetime
    expires_at: datetime


class SessionsListResponse(BaseModel):
    """List of active sessions belonging to the authenticated user."""

    sessions: list[SessionInfoResponse]


class CsrfTokenResponse(BaseModel):
    """Issued double-submit CSRF token payload."""

    csrf_token: str
