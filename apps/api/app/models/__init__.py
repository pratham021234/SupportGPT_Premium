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
from app.models.permission import Permission
from app.models.platform_rbac import (
    PlatformPermission,
    PlatformRole,
    PlatformRoleAssignment,
    PlatformRolePermission,
)
from app.models.rbac_audit_event import PlatformAuditEvent, RbacAuditEvent
from app.models.resource_access_policy import ResourceAccessPolicy
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment

__all__ = [
    "AuthenticationAuditEvent",
    "AuthSession",
    "Base",
    "ContactMessage",
    "EmailVerificationToken",
    "Organization",
    "OrganizationMembership",
    "PasswordResetToken",
    "Permission",
    "PlatformAuditEvent",
    "PlatformPermission",
    "PlatformRole",
    "PlatformRoleAssignment",
    "PlatformRolePermission",
    "RbacAuditEvent",
    "ResourceAccessPolicy",
    "Role",
    "RolePermission",
    "User",
    "UserRoleAssignment",
]
