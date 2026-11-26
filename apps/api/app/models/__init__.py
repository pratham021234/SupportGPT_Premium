"""SQLAlchemy model registry.

All ORM models must be imported here so Alembic autogenerate discovers their
table metadata automatically.
"""

from app.db.base import Base
from app.models.auth_audit_event import AuthenticationAuditEvent
from app.models.auth_session import AuthSession
from app.models.contact_message import ContactMessage
from app.models.email_verification_token import EmailVerificationToken
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User

__all__ = [
    "AuthenticationAuditEvent",
    "AuthSession",
    "Base",
    "ContactMessage",
    "EmailVerificationToken",
    "Organization",
    "OrganizationMembership",
    "PasswordResetToken",
    "User",
]
