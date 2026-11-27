"""Tenant-isolated SQLAlchemy repository for widget settings, sessions, and conversations."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.inbox import Conversation, ConversationMessage, Customer
from app.models.knowledge import KnowledgeCollection, KnowledgeSource
from app.models.onboarding_configs import AIAgentConfig, WidgetConfig
from app.models.organization import Organization
from app.models.tickets import BusinessHoursCalendar, Ticket, TicketConversationLink
from app.models.user import User
from app.models.widget import WidgetVisitorSession


class WidgetRepository:
    """Data access layer for widget administration and isolated visitor runtime operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Widget Config & Workspace Metadata
    # ------------------------------------------------------------------

    async def get_config_by_org(self, organization_id: UUID) -> WidgetConfig | None:
        return await self.session.scalar(
            select(WidgetConfig).where(WidgetConfig.organization_id == organization_id).limit(1)
        )

    async def get_config_by_public_key(self, public_widget_key: str) -> WidgetConfig | None:
        return await self.session.scalar(
            select(WidgetConfig)
            .where(WidgetConfig.public_widget_key == public_widget_key.strip())
            .limit(1)
        )

    async def get_organization(self, organization_id: UUID) -> Organization | None:
        return await self.session.scalar(
            select(Organization).where(Organization.id == organization_id).limit(1)
        )

    async def get_ai_config(self, organization_id: UUID) -> AIAgentConfig | None:
        return await self.session.scalar(
            select(AIAgentConfig).where(AIAgentConfig.organization_id == organization_id).limit(1)
        )

    async def list_public_collections_for_org(
        self, organization_id: UUID
    ) -> list[tuple[KnowledgeCollection, int]]:
        """Return workspace-wide (non-restricted, active) collections with source counts."""
        stmt = (
            select(KnowledgeCollection, func.count(KnowledgeSource.id))
            .outerjoin(
                KnowledgeSource,
                (KnowledgeSource.collection_id == KnowledgeCollection.id)
                & (KnowledgeSource.organization_id == organization_id)
                & (KnowledgeSource.archived_at.is_(None)),
            )
            .where(
                KnowledgeCollection.organization_id == organization_id,
                KnowledgeCollection.visibility == "workspace",
                KnowledgeCollection.is_archived.is_(False),
            )
            .group_by(KnowledgeCollection.id)
            .order_by(KnowledgeCollection.name.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], int(row[1] or 0)) for row in rows]

    async def list_calendars_for_org(self, organization_id: UUID) -> list[BusinessHoursCalendar]:
        stmt = (
            select(BusinessHoursCalendar)
            .where(
                BusinessHoursCalendar.organization_id == organization_id,
                BusinessHoursCalendar.is_active.is_(True),
            )
            .options(selectinload(BusinessHoursCalendar.holidays))
            .order_by(BusinessHoursCalendar.is_default.desc(), BusinessHoursCalendar.name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_calendar_for_org(
        self, organization_id: UUID, calendar_id: UUID
    ) -> BusinessHoursCalendar | None:
        stmt = (
            select(BusinessHoursCalendar)
            .where(
                BusinessHoursCalendar.organization_id == organization_id,
                BusinessHoursCalendar.id == calendar_id,
            )
            .options(selectinload(BusinessHoursCalendar.holidays))
            .limit(1)
        )
        return await self.session.scalar(stmt)

    # ------------------------------------------------------------------
    # Visitor Sessions
    # ------------------------------------------------------------------

    async def get_visitor_session(
        self,
        *,
        organization_id: UUID,
        session_id: UUID,
    ) -> WidgetVisitorSession | None:
        return await self.session.scalar(
            select(WidgetVisitorSession)
            .where(
                WidgetVisitorSession.id == session_id,
                WidgetVisitorSession.organization_id == organization_id,
            )
            .limit(1)
        )

    async def get_visitor_session_by_visitor_id(
        self,
        *,
        organization_id: UUID,
        public_visitor_id: str,
    ) -> WidgetVisitorSession | None:
        return await self.session.scalar(
            select(WidgetVisitorSession)
            .where(
                WidgetVisitorSession.organization_id == organization_id,
                WidgetVisitorSession.public_visitor_id == public_visitor_id,
            )
            .limit(1)
        )

    async def get_customer_for_org(
        self, organization_id: UUID, customer_id: UUID
    ) -> Customer | None:
        return await self.session.scalar(
            select(Customer)
            .where(
                Customer.id == customer_id,
                Customer.organization_id == organization_id,
                Customer.archived_at.is_(None),
            )
            .limit(1)
        )

    # ------------------------------------------------------------------
    # Visitor-Owned Conversations & Public Messages
    # ------------------------------------------------------------------

    @staticmethod
    def _conv_belongs_to_visitor_session(
        conv: Conversation,
        session: WidgetVisitorSession,
    ) -> bool:
        if session.customer_id is not None and conv.customer_id != session.customer_id:
            return False
        meta: dict[str, Any] = dict(conv.custom_metadata or {})
        meta_widget_id = meta.get("widget_config_id")
        if meta_widget_id and meta_widget_id != str(session.widget_config_id):
            return False
        meta_session = meta.get("widget_session_id")
        return meta_session == str(session.id)

    async def list_visitor_conversations(
        self,
        *,
        organization_id: UUID,
        visitor_session: WidgetVisitorSession,
        limit: int = 20,
    ) -> list[Conversation]:
        if visitor_session.customer_id is None:
            return []
        stmt = (
            select(Conversation)
            .where(
                Conversation.organization_id == organization_id,
                Conversation.channel == "support_widget",
                Conversation.customer_id == visitor_session.customer_id,
            )
            .order_by(Conversation.last_message_at.desc(), Conversation.created_at.desc())
            .limit(limit * 2)
        )
        rows = list((await self.session.scalars(stmt)).all())
        owned = [row for row in rows if self._conv_belongs_to_visitor_session(row, visitor_session)]
        return owned[:limit]

    async def get_visitor_conversation(
        self,
        *,
        organization_id: UUID,
        visitor_session: WidgetVisitorSession,
        conversation_id: UUID,
    ) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.organization_id == organization_id,
                Conversation.channel == "support_widget",
            )
            .limit(1)
        )
        conv = await self.session.scalar(stmt)
        if conv is None or not self._conv_belongs_to_visitor_session(conv, visitor_session):
            return None
        return conv

    async def list_public_messages_for_visitor(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        after_sequence: int = 0,
        limit: int = 100,
    ) -> list[ConversationMessage]:
        stmt = (
            select(ConversationMessage)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.visibility == "public",
                ConversationMessage.message_sequence > after_sequence,
            )
            .order_by(ConversationMessage.message_sequence.asc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_public_message_for_visitor(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
    ) -> ConversationMessage | None:
        return await self.session.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.id == message_id,
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.visibility == "public",
            )
            .limit(1)
        )

    async def resolve_agent_display_names(self, user_ids: set[UUID]) -> dict[UUID, str]:
        if not user_ids:
            return {}
        rows = list(
            (await self.session.scalars(select(User).where(User.id.in_(list(user_ids))))).all()
        )
        return {u.id: (u.full_name.strip() or "Support Agent") for u in rows}

    async def get_linked_ticket_reference_map(
        self,
        *,
        organization_id: UUID,
        conversation_ids: list[UUID],
    ) -> dict[UUID, str]:
        if not conversation_ids:
            return {}
        stmt = (
            select(TicketConversationLink.conversation_id, Ticket.reference_code)
            .join(Ticket, Ticket.id == TicketConversationLink.ticket_id)
            .where(
                TicketConversationLink.organization_id == organization_id,
                Ticket.organization_id == organization_id,
                TicketConversationLink.conversation_id.in_(conversation_ids),
            )
            .order_by(TicketConversationLink.created_at.desc())
        )
        rows = (await self.session.execute(stmt)).all()
        result: dict[UUID, str] = {}
        for conv_id, ref_code in rows:
            if conv_id not in result and ref_code:
                result[conv_id] = ref_code
        return result

    async def find_ticket_linked_to_conversation(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
    ) -> Ticket | None:
        stmt = (
            select(Ticket)
            .join(TicketConversationLink, TicketConversationLink.ticket_id == Ticket.id)
            .where(
                Ticket.organization_id == organization_id,
                TicketConversationLink.organization_id == organization_id,
                TicketConversationLink.conversation_id == conversation_id,
            )
            .order_by(Ticket.created_at.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def touch_visitor_session(
        self,
        visitor_session: WidgetVisitorSession,
        *,
        now: datetime,
        origin_domain: str | None = None,
        last_conversation_id: UUID | None = None,
    ) -> None:
        visitor_session.last_seen_at = now
        if origin_domain and not visitor_session.origin_domain:
            visitor_session.origin_domain = origin_domain
        if last_conversation_id is not None:
            visitor_session.last_conversation_id = last_conversation_id
        await self.session.flush()
