"""SQLAlchemy model registry.

All ORM models must be imported here so Alembic autogenerate discovers their
table metadata automatically.
"""

from app.db.base import Base
from app.models.auth_audit_event import AuthenticationAuditEvent
from app.models.auth_session import AuthSession
from app.models.contact_message import ContactMessage
from app.models.dashboard_events import AIExecutionEvent, OperationalEvent
from app.models.email_verification_token import EmailVerificationToken
from app.models.inbox import (
    Conversation,
    ConversationAIDraft,
    ConversationAssignmentHistory,
    ConversationMessage,
    ConversationReadState,
    ConversationSequence,
    ConversationTag,
    ConversationTagLink,
    Customer,
    CustomerActivityEvent,
)
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeRetrievalLog,
    KnowledgeSource,
)
from app.models.onboarding import OrganizationOnboarding
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig, WidgetConfig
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
from app.models.team_invitation import TeamInvitation
from app.models.tickets import (
    BusinessHoursCalendar,
    CalendarHoliday,
    EscalationExecution,
    EscalationRule,
    SlaExecutionRecord,
    SlaPolicy,
    Ticket,
    TicketAssignmentHistory,
    TicketComment,
    TicketConversationLink,
    TicketEvent,
    TicketSequence,
)
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.models.widget import WidgetVisitorSession
from app.models.workspace import Workspace

__all__ = [
    "AIAgentConfig",
    "AIExecutionEvent",
    "AuthenticationAuditEvent",
    "AuthSession",
    "Base",
    "BusinessHoursCalendar",
    "CalendarHoliday",
    "ContactMessage",
    "Conversation",
    "ConversationAIDraft",
    "ConversationAssignmentHistory",
    "ConversationMessage",
    "ConversationReadState",
    "ConversationSequence",
    "ConversationTag",
    "ConversationTagLink",
    "Customer",
    "CustomerActivityEvent",
    "EmailVerificationToken",
    "EscalationExecution",
    "EscalationRule",
    "HumanSupportConfig",
    "KnowledgeChunk",
    "KnowledgeCollection",
    "KnowledgeDocument",
    "KnowledgeIngestionJob",
    "KnowledgeRetrievalLog",
    "WidgetVisitorSession",
    "KnowledgeSource",
    "OperationalEvent",
    "Organization",
    "OrganizationMembership",
    "OrganizationOnboarding",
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
    "SlaExecutionRecord",
    "SlaPolicy",
    "TeamInvitation",
    "Ticket",
    "TicketAssignmentHistory",
    "TicketComment",
    "TicketConversationLink",
    "TicketEvent",
    "TicketSequence",
    "User",
    "UserRoleAssignment",
    "WidgetConfig",
    "Workspace",
]
