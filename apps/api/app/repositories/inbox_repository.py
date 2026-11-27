"""Tenant-isolated SQLAlchemy repository for Customer CRM, Conversations, Messages & Tags."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError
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
from app.models.organization_membership import OrganizationMembership
from app.models.role import Role
from app.models.user import User


class InboxRepository:
    """Single-tenant repository layer eliminating N+1 queries for Inbox & Customer CRM."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Sequence & ID Resolution Helpers
    # ------------------------------------------------------------------

    async def next_conversation_sequence(self, organization_id: UUID) -> tuple[int, str]:
        """Atomically allocate the next monotonic conversation number within an organization."""
        seq = await self.session.scalar(
            select(ConversationSequence)
            .where(ConversationSequence.organization_id == organization_id)
            .with_for_update()
            .limit(1)
        )
        if seq is None:
            seq = ConversationSequence(organization_id=organization_id, next_number=1)
            self.session.add(seq)
            await self.session.flush()
        num = seq.next_number
        seq.next_number = num + 1
        await self.session.flush()
        return num, f"CONV-{num:04d}"

    async def next_message_sequence(self, conversation_id: UUID) -> int:
        max_seq = await self.session.scalar(
            select(func.coalesce(func.max(ConversationMessage.message_sequence), 0)).where(
                ConversationMessage.conversation_id == conversation_id
            )
        )
        return int(max_seq or 0) + 1

    async def resolve_users_map(self, user_ids: set[UUID]) -> dict[UUID, User]:
        if not user_ids:
            return {}
        rows = list(
            (await self.session.scalars(select(User).where(User.id.in_(list(user_ids))))).all()
        )
        return {u.id: u for u in rows}

    async def resolve_roles_map(self, role_ids: set[UUID]) -> dict[UUID, Role]:
        if not role_ids:
            return {}
        rows = list(
            (await self.session.scalars(select(Role).where(Role.id.in_(list(role_ids))))).all()
        )
        return {r.id: r for r in rows}

    async def get_active_org_member_user(self, organization_id: UUID, user_id: UUID) -> User | None:
        stmt = (
            select(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                User.id == user_id,
                User.status == "active",
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def list_active_org_agents(self, organization_id: UUID) -> list[User]:
        stmt = (
            select(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                User.status == "active",
            )
            .order_by(User.full_name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def list_assignable_org_roles(self, organization_id: UUID) -> list[Role]:
        stmt = (
            select(Role)
            .where(
                or_(
                    Role.organization_id == organization_id,
                    and_(Role.organization_id.is_(None), Role.is_system.is_(True)),
                )
            )
            .order_by(Role.name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_role_for_org(self, organization_id: UUID, role_id: UUID) -> Role | None:
        return await self.session.scalar(
            select(Role)
            .where(
                Role.id == role_id,
                or_(
                    Role.organization_id == organization_id,
                    and_(Role.organization_id.is_(None), Role.is_system.is_(True)),
                ),
            )
            .limit(1)
        )

    # ------------------------------------------------------------------
    # Customer CRM Repository
    # ------------------------------------------------------------------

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

    async def find_customer_by_email(self, organization_id: UUID, email: str) -> Customer | None:
        return await self.session.scalar(
            select(Customer)
            .where(
                Customer.organization_id == organization_id,
                Customer.email == email.strip().lower(),
                Customer.archived_at.is_(None),
            )
            .limit(1)
        )

    async def find_customer_by_external_id(
        self, organization_id: UUID, external_id: str
    ) -> Customer | None:
        return await self.session.scalar(
            select(Customer)
            .where(
                Customer.organization_id == organization_id,
                Customer.external_id == external_id.strip(),
                Customer.archived_at.is_(None),
            )
            .limit(1)
        )

    async def resolve_or_create_customer(
        self,
        *,
        organization_id: UUID,
        now: datetime,
        display_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        external_id: str | None = None,
        avatar_url: str | None = None,
        preferred_language: str | None = None,
        company_name: str | None = None,
        is_anonymous: bool = False,
        custom_attributes: dict[str, Any] | None = None,
    ) -> tuple[Customer, bool]:
        """Safely resolve existing customer by verified identifiers without unsafe merging."""
        clean_email = email.strip().lower() if email and email.strip() else None
        clean_ext = external_id.strip() if external_id and external_id.strip() else None
        clean_phone = phone.strip() if phone and phone.strip() else None

        by_ext = (
            await self.find_customer_by_external_id(organization_id, clean_ext)
            if clean_ext
            else None
        )
        by_email = (
            await self.find_customer_by_email(organization_id, clean_email) if clean_email else None
        )

        if by_ext is not None and by_email is not None and by_ext.id != by_email.id:
            raise ConflictError(
                "Provided external_id and email belong to two separate customer records.",
                code="customer_identity_conflict",
            )

        matched = by_ext or by_email
        if matched is not None:
            if clean_email and matched.email and matched.email != clean_email:
                raise ConflictError(
                    "Provided email conflicts with existing customer email for external_id.",
                    code="customer_identity_conflict",
                )
            if clean_ext and matched.external_id and matched.external_id != clean_ext:
                raise ConflictError(
                    "Provided external_id conflicts with existing customer external_id for email.",
                    code="customer_identity_conflict",
                )
            # Enrich missing fields safely without overwriting established identities
            if clean_email and matched.email is None:
                matched.email = clean_email
                matched.is_anonymous = False
            if clean_ext and matched.external_id is None:
                matched.external_id = clean_ext
                matched.is_anonymous = False
            if clean_phone and matched.phone is None:
                matched.phone = clean_phone
            if company_name and matched.company_name is None:
                matched.company_name = company_name
            matched.last_seen_at = now
            await self.session.flush()
            return matched, False

        anon_flag = is_anonymous or (clean_email is None and clean_ext is None)
        resolved_name = (
            display_name.strip()
            if display_name and display_name.strip()
            else (
                clean_email.split("@", 1)[0] if clean_email else (clean_ext or "Anonymous Visitor")
            )
        )
        customer = Customer(
            organization_id=organization_id,
            display_name=resolved_name[:160],
            email=clean_email,
            phone=clean_phone,
            external_id=clean_ext,
            avatar_url=avatar_url,
            preferred_language=preferred_language,
            company_name=company_name,
            status="active",
            is_anonymous=anon_flag,
            custom_attributes=dict(custom_attributes or {}),
            first_seen_at=now,
            last_seen_at=now,
            version=1,
        )
        self.session.add(customer)
        await self.session.flush()
        return customer, True

    async def get_customer_conversation_counts(
        self, organization_id: UUID, customer_ids: list[UUID]
    ) -> dict[UUID, tuple[int, int]]:
        if not customer_ids:
            return {}
        stmt = (
            select(
                Conversation.customer_id,
                func.count(Conversation.id),
                func.coalesce(
                    func.sum(case((Conversation.status.in_(("open", "pending")), 1), else_=0)),
                    0,
                ),
            )
            .where(
                Conversation.organization_id == organization_id,
                Conversation.customer_id.in_(customer_ids),
            )
            .group_by(Conversation.customer_id)
        )
        rows = (await self.session.execute(stmt)).all()
        return {row[0]: (int(row[1] or 0), int(row[2] or 0)) for row in rows}

    async def list_customers(
        self,
        *,
        organization_id: UUID,
        accessible_customer_ids: list[UUID] | None,
        search: str | None,
        status_filter: str | None,
        sort_by: str,
        limit: int,
        offset: int,
    ) -> tuple[list[Customer], int]:
        filters: list[Any] = [
            Customer.organization_id == organization_id,
            Customer.archived_at.is_(None),
        ]
        if accessible_customer_ids is not None:
            if not accessible_customer_ids:
                return ([], 0)
            filters.append(Customer.id.in_(accessible_customer_ids))
        if status_filter:
            filters.append(Customer.status == status_filter)
        if search:
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    Customer.display_name.ilike(pat),
                    Customer.email.ilike(pat),
                    Customer.phone.ilike(pat),
                    Customer.company_name.ilike(pat),
                    Customer.external_id.ilike(pat),
                )
            )

        count_stmt = select(func.count(Customer.id)).where(*filters)
        total = int((await self.session.scalar(count_stmt)) or 0)

        order_map: dict[str, tuple[Any, ...]] = {
            "last_seen_desc": (Customer.last_seen_at.desc(), Customer.created_at.desc()),
            "last_seen_asc": (Customer.last_seen_at.asc(), Customer.created_at.asc()),
            "name_asc": (Customer.display_name.asc(), Customer.created_at.desc()),
            "created_desc": (Customer.created_at.desc(),),
        }
        order_clauses = order_map.get(sort_by, order_map["last_seen_desc"])
        stmt = select(Customer).where(*filters).order_by(*order_clauses).offset(offset).limit(limit)
        rows = list((await self.session.scalars(stmt)).all())
        return rows, total

    async def list_accessible_customer_ids_for_agent(
        self, organization_id: UUID, actor_user_id: UUID
    ) -> list[UUID]:
        stmt = (
            select(Conversation.customer_id)
            .where(
                Conversation.organization_id == organization_id,
                Conversation.assigned_user_id == actor_user_id,
            )
            .distinct()
        )
        raw_ids = list((await self.session.scalars(stmt)).all())
        return [cid if isinstance(cid, UUID) else UUID(str(cid)) for cid in raw_ids]

    async def agent_has_customer_access(
        self, organization_id: UUID, actor_user_id: UUID, customer_id: UUID
    ) -> bool:
        found = await self.session.scalar(
            select(Conversation.id)
            .where(
                Conversation.organization_id == organization_id,
                Conversation.customer_id == customer_id,
                Conversation.assigned_user_id == actor_user_id,
            )
            .limit(1)
        )
        return found is not None

    def add_customer_activity(
        self,
        *,
        organization_id: UUID,
        customer_id: UUID,
        conversation_id: UUID | None,
        event_type: str,
        summary: str,
        actor_user_id: UUID | None = None,
        event_metadata: dict[str, Any] | None = None,
    ) -> CustomerActivityEvent:
        ev = CustomerActivityEvent(
            organization_id=organization_id,
            customer_id=customer_id,
            conversation_id=conversation_id,
            event_type=event_type,
            summary=summary[:320],
            actor_user_id=actor_user_id,
            event_metadata=event_metadata or {},
        )
        self.session.add(ev)
        return ev

    async def list_customer_activity(
        self,
        *,
        organization_id: UUID,
        customer_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[CustomerActivityEvent], int]:
        total = int(
            (
                await self.session.scalar(
                    select(func.count(CustomerActivityEvent.id)).where(
                        CustomerActivityEvent.organization_id == organization_id,
                        CustomerActivityEvent.customer_id == customer_id,
                    )
                )
            )
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(CustomerActivityEvent)
                    .where(
                        CustomerActivityEvent.organization_id == organization_id,
                        CustomerActivityEvent.customer_id == customer_id,
                    )
                    .order_by(CustomerActivityEvent.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
        )
        return rows, total

    # ------------------------------------------------------------------
    # Conversations, Messages, Tags & Assignment History Repository
    # ------------------------------------------------------------------

    async def get_conversation_for_org(
        self, organization_id: UUID, conversation_id: UUID
    ) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.organization_id == organization_id,
            )
            .options(
                selectinload(Conversation.customer),
                selectinload(Conversation.tag_links).selectinload(ConversationTagLink.tag),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def find_conversation_by_external_thread(
        self, organization_id: UUID, channel: str, external_thread_id: str
    ) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(
                Conversation.organization_id == organization_id,
                Conversation.channel == channel,
                Conversation.external_thread_id == external_thread_id,
            )
            .options(
                selectinload(Conversation.customer),
                selectinload(Conversation.tag_links).selectinload(ConversationTagLink.tag),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def find_message_by_idempotency(
        self, organization_id: UUID, conversation_id: UUID, idempotency_key: str
    ) -> ConversationMessage | None:
        return await self.session.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.idempotency_key == idempotency_key,
            )
            .limit(1)
        )

    async def find_message_by_external_id(
        self, organization_id: UUID, conversation_id: UUID, external_message_id: str
    ) -> ConversationMessage | None:
        return await self.session.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.external_message_id == external_message_id,
            )
            .limit(1)
        )

    async def list_conversations(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        can_read_all: bool,
        queue: str,
        status_filter: str | None,
        priority_filter: str | None,
        channel_filter: str | None,
        assigned_user_filter: str | None,
        tag_id_filter: UUID | None,
        customer_id_filter: UUID | None,
        search: str | None,
        sort_by: str,
        limit: int,
        offset: int,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> tuple[list[Conversation], int]:
        filters: list[Any] = [Conversation.organization_id == organization_id]

        # Enforce backend resource scoping on every list query
        if not can_read_all:
            filters.append(Conversation.assigned_user_id == actor_user_id)

        # Queue filters
        if queue == "unassigned":
            filters.append(Conversation.assigned_user_id.is_(None))
        elif queue == "assigned_to_me":
            filters.append(Conversation.assigned_user_id == actor_user_id)
        elif queue == "open":
            filters.append(Conversation.status == "open")
        elif queue == "pending":
            filters.append(Conversation.status == "pending")
        elif queue == "resolved":
            filters.append(Conversation.status == "resolved")
        elif queue == "closed":
            filters.append(Conversation.status == "closed")
        elif queue == "high_priority":
            filters.append(Conversation.priority.in_(("high", "urgent")))
        elif queue == "escalated":
            filters.append(Conversation.is_escalated.is_(True))
        elif queue == "ai_handled":
            filters.append(
                and_(
                    Conversation.ai_participated.is_(True),
                    Conversation.human_participated.is_(False),
                )
            )

        if status_filter:
            filters.append(Conversation.status == status_filter)
        if priority_filter:
            filters.append(Conversation.priority == priority_filter)
        if channel_filter:
            filters.append(Conversation.channel == channel_filter)
        if customer_id_filter:
            filters.append(Conversation.customer_id == customer_id_filter)
        if date_from is not None:
            filters.append(
                or_(
                    Conversation.last_message_at >= date_from,
                    and_(
                        Conversation.last_message_at.is_(None),
                        Conversation.created_at >= date_from,
                    ),
                )
            )
        if date_to is not None:
            filters.append(
                or_(
                    Conversation.last_message_at <= date_to,
                    and_(
                        Conversation.last_message_at.is_(None),
                        Conversation.created_at <= date_to,
                    ),
                )
            )
        if assigned_user_filter:
            if assigned_user_filter == "unassigned":
                filters.append(Conversation.assigned_user_id.is_(None))
            elif assigned_user_filter == "me":
                filters.append(Conversation.assigned_user_id == actor_user_id)
            else:
                try:
                    filters.append(Conversation.assigned_user_id == UUID(assigned_user_filter))
                except ValueError:
                    return ([], 0)

        if tag_id_filter:
            tag_subq = select(ConversationTagLink.conversation_id).where(
                ConversationTagLink.organization_id == organization_id,
                ConversationTagLink.tag_id == tag_id_filter,
            )
            filters.append(Conversation.id.in_(tag_subq))

        if search:
            pat = f"%{search.strip()}%"
            cust_subq = select(Customer.id).where(
                Customer.organization_id == organization_id,
                or_(
                    Customer.display_name.ilike(pat),
                    Customer.email.ilike(pat),
                    Customer.company_name.ilike(pat),
                ),
            )
            filters.append(
                or_(
                    Conversation.reference_code.ilike(pat),
                    Conversation.subject.ilike(pat),
                    Conversation.last_public_message_preview.ilike(pat),
                    Conversation.customer_id.in_(cust_subq),
                )
            )

        total = int(
            (await self.session.scalar(select(func.count(Conversation.id)).where(*filters))) or 0
        )

        order_map = {
            "last_activity_desc": (
                Conversation.last_message_at.desc(),
                Conversation.created_at.desc(),
            ),
            "last_activity_asc": (
                Conversation.last_message_at.asc(),
                Conversation.created_at.asc(),
            ),
            "created_desc": (Conversation.created_at.desc(),),
            "priority_desc": (
                case(
                    (Conversation.priority == "urgent", 4),
                    (Conversation.priority == "high", 3),
                    (Conversation.priority == "medium", 2),
                    else_=1,
                ).desc(),
                Conversation.last_message_at.desc(),
            ),
        }
        order_clauses = order_map.get(sort_by, order_map["last_activity_desc"])

        stmt = (
            select(Conversation)
            .where(*filters)
            .options(
                selectinload(Conversation.customer),
                selectinload(Conversation.tag_links).selectinload(ConversationTagLink.tag),
            )
            .order_by(*order_clauses)
            .offset(offset)
            .limit(limit)
        )
        rows = list((await self.session.scalars(stmt)).all())
        return rows, total

    async def get_queue_counts(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        can_read_all: bool,
    ) -> dict[str, int]:
        """Compute live inbox queue counts applying identical RBAC scope rules."""
        base_filter = [Conversation.organization_id == organization_id]
        if not can_read_all:
            base_filter.append(Conversation.assigned_user_id == actor_user_id)

        stmt = select(
            func.count(Conversation.id),
            func.coalesce(func.sum(case((Conversation.assigned_user_id.is_(None), 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((Conversation.assigned_user_id == actor_user_id, 1), else_=0)), 0
            ),
            func.coalesce(func.sum(case((Conversation.status == "open", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Conversation.status == "pending", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Conversation.status == "resolved", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Conversation.status == "closed", 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((Conversation.priority.in_(("high", "urgent")), 1), else_=0)), 0
            ),
            func.coalesce(func.sum(case((Conversation.is_escalated.is_(True), 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                Conversation.ai_participated.is_(True),
                                Conversation.human_participated.is_(False),
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(*base_filter)
        row = (await self.session.execute(stmt)).one()
        return {
            "all": int(row[0] or 0),
            "unassigned": int(row[1] or 0) if can_read_all else 0,
            "assigned_to_me": int(row[2] or 0),
            "open": int(row[3] or 0),
            "pending": int(row[4] or 0),
            "resolved": int(row[5] or 0),
            "closed": int(row[6] or 0),
            "high_priority": int(row[7] or 0),
            "escalated": int(row[8] or 0),
            "ai_handled": int(row[9] or 0),
        }

    async def list_messages(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        include_internal: bool,
        limit: int,
        offset: int,
    ) -> tuple[list[ConversationMessage], int]:
        filters: list[Any] = [
            ConversationMessage.organization_id == organization_id,
            ConversationMessage.conversation_id == conversation_id,
        ]
        if not include_internal:
            filters.append(ConversationMessage.visibility == "public")

        total = int(
            (await self.session.scalar(select(func.count(ConversationMessage.id)).where(*filters)))
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(ConversationMessage)
                    .where(*filters)
                    .order_by(ConversationMessage.message_sequence.asc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
        )
        return rows, total

    async def list_assignment_history(
        self, organization_id: UUID, conversation_id: UUID
    ) -> list[ConversationAssignmentHistory]:
        stmt = (
            select(ConversationAssignmentHistory)
            .where(
                ConversationAssignmentHistory.organization_id == organization_id,
                ConversationAssignmentHistory.conversation_id == conversation_id,
            )
            .order_by(ConversationAssignmentHistory.created_at.desc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def list_tags_for_org(self, organization_id: UUID) -> list[ConversationTag]:
        return list(
            (
                await self.session.scalars(
                    select(ConversationTag)
                    .where(ConversationTag.organization_id == organization_id)
                    .order_by(ConversationTag.name.asc())
                )
            ).all()
        )

    async def get_tags_by_ids(
        self, organization_id: UUID, tag_ids: list[UUID]
    ) -> list[ConversationTag]:
        if not tag_ids:
            return []
        return list(
            (
                await self.session.scalars(
                    select(ConversationTag).where(
                        ConversationTag.organization_id == organization_id,
                        ConversationTag.id.in_(tag_ids),
                    )
                )
            ).all()
        )

    # ------------------------------------------------------------------
    # Read Cursor & Unread Tracking (Batch-Loaded)
    # ------------------------------------------------------------------

    async def get_conversation_unread_map(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        conversation_ids: list[UUID],
        include_internal: bool,
    ) -> dict[UUID, tuple[int, int, int | None]]:
        """Return {conversation_id: (unread_count, latest_visible_sequence, last_read_sequence)}."""
        if not conversation_ids:
            return {}

        read_rows = (
            await self.session.execute(
                select(
                    ConversationReadState.conversation_id,
                    ConversationReadState.last_read_sequence,
                ).where(
                    ConversationReadState.organization_id == organization_id,
                    ConversationReadState.user_id == user_id,
                    ConversationReadState.conversation_id.in_(conversation_ids),
                )
            )
        ).all()
        read_seq_map: dict[UUID, int] = {row[0]: int(row[1]) for row in read_rows}

        msg_filters: list[Any] = [
            ConversationMessage.organization_id == organization_id,
            ConversationMessage.conversation_id.in_(conversation_ids),
            ConversationMessage.deleted_at.is_(None),
        ]
        if not include_internal:
            msg_filters.append(ConversationMessage.visibility == "public")

        unread_expr = case(
            (
                and_(
                    ConversationMessage.message_sequence
                    > func.coalesce(ConversationReadState.last_read_sequence, 0),
                    ConversationMessage.sender_type != "system",
                    or_(
                        ConversationMessage.sender_user_id.is_(None),
                        ConversationMessage.sender_user_id != user_id,
                    ),
                ),
                1,
            ),
            else_=0,
        )
        agg_stmt = (
            select(
                ConversationMessage.conversation_id,
                func.coalesce(func.max(ConversationMessage.message_sequence), 0),
                func.coalesce(func.sum(unread_expr), 0),
            )
            .select_from(ConversationMessage)
            .outerjoin(
                ConversationReadState,
                and_(
                    ConversationReadState.conversation_id == ConversationMessage.conversation_id,
                    ConversationReadState.user_id == user_id,
                    ConversationReadState.organization_id == organization_id,
                ),
            )
            .where(*msg_filters)
            .group_by(ConversationMessage.conversation_id)
        )
        agg_rows = (await self.session.execute(agg_stmt)).all()
        out: dict[UUID, tuple[int, int, int | None]] = {}
        for conv_id, max_seq, unread_cnt in agg_rows:
            out[conv_id] = (int(unread_cnt or 0), int(max_seq or 0), read_seq_map.get(conv_id))
        for cid in conversation_ids:
            if cid not in out:
                out[cid] = (0, 0, read_seq_map.get(cid))
        return out

    async def get_latest_visible_sequence(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        include_internal: bool,
    ) -> int:
        filters: list[Any] = [
            ConversationMessage.organization_id == organization_id,
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.deleted_at.is_(None),
        ]
        if not include_internal:
            filters.append(ConversationMessage.visibility == "public")
        val = await self.session.scalar(
            select(func.coalesce(func.max(ConversationMessage.message_sequence), 0)).where(*filters)
        )
        return int(val or 0)

    async def upsert_read_state(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
        last_read_sequence: int,
        now: datetime,
    ) -> bool:
        """Advance actor's read cursor monotonically; return True if DB state changed."""
        existing = await self.session.scalar(
            select(ConversationReadState).where(
                ConversationReadState.organization_id == organization_id,
                ConversationReadState.conversation_id == conversation_id,
                ConversationReadState.user_id == user_id,
            )
        )
        if existing is not None:
            if last_read_sequence <= existing.last_read_sequence:
                return False
            existing.last_read_sequence = last_read_sequence
            existing.last_read_at = now
            return True

        self.session.add(
            ConversationReadState(
                organization_id=organization_id,
                conversation_id=conversation_id,
                user_id=user_id,
                last_read_sequence=last_read_sequence,
                last_read_at=now,
            )
        )
        return True

    # ------------------------------------------------------------------
    # AI Reply Draft Persistence
    # ------------------------------------------------------------------

    async def get_ai_draft_for_org(
        self,
        organization_id: UUID,
        conversation_id: UUID,
        draft_id: UUID,
    ) -> ConversationAIDraft | None:
        return await self.session.scalar(
            select(ConversationAIDraft).where(
                ConversationAIDraft.organization_id == organization_id,
                ConversationAIDraft.conversation_id == conversation_id,
                ConversationAIDraft.id == draft_id,
            )
        )

    async def list_ai_drafts_for_conversation(
        self,
        organization_id: UUID,
        conversation_id: UUID,
        *,
        limit: int = 20,
    ) -> list[ConversationAIDraft]:
        stmt = (
            select(ConversationAIDraft)
            .where(
                ConversationAIDraft.organization_id == organization_id,
                ConversationAIDraft.conversation_id == conversation_id,
            )
            .order_by(ConversationAIDraft.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def list_public_messages_for_ai(
        self,
        organization_id: UUID,
        conversation_id: UUID,
        *,
        limit: int = 12,
    ) -> list[ConversationMessage]:
        """Load recent public conversation turns strictly excluding internal agent notes."""
        stmt = (
            select(ConversationMessage)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.visibility == "public",
                ConversationMessage.sender_type != "system",
                ConversationMessage.deleted_at.is_(None),
            )
            .order_by(ConversationMessage.message_sequence.desc())
            .limit(limit)
        )
        rows = list((await self.session.scalars(stmt)).all())
        rows.reverse()
        return rows
