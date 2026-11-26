"""Async SQLAlchemy repository for tenant-scoped RBAC and isolated platform RBAC."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.organization_membership import OrganizationMembership
from app.models.permission import Permission
from app.models.platform_rbac import (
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


class RbacRepository:
    """Data-access layer strictly separating tenant RBAC queries from platform RBAC."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all_permissions(self) -> list[Permission]:
        stmt = select(Permission).order_by(Permission.resource.asc(), Permission.key.asc())
        return list((await self.session.scalars(stmt)).all())

    async def get_permissions_by_keys(self, keys: Collection[str]) -> list[Permission]:
        if not keys:
            return []
        stmt = select(Permission).where(Permission.key.in_(list(keys)))
        return list((await self.session.scalars(stmt)).all())

    async def list_roles_for_organization(self, organization_id: UUID) -> list[Role]:
        stmt = (
            select(Role)
            .where(
                or_(
                    Role.organization_id == organization_id,
                    (Role.organization_id.is_(None) & Role.is_system.is_(True)),
                )
            )
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
            .order_by(Role.is_system.desc(), Role.name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_role_member_counts(self, organization_id: UUID) -> dict[UUID, int]:
        stmt = (
            select(
                UserRoleAssignment.role_id,
                func.count(func.distinct(UserRoleAssignment.membership_id)),
            )
            .join(
                OrganizationMembership,
                OrganizationMembership.id == UserRoleAssignment.membership_id,
            )
            .where(OrganizationMembership.organization_id == organization_id)
            .group_by(UserRoleAssignment.role_id)
        )
        rows = (await self.session.execute(stmt)).all()
        return {role_id: int(count) for role_id, count in rows}

    async def get_role_for_organization(
        self,
        role_id: UUID,
        organization_id: UUID,
    ) -> Role | None:
        stmt = (
            select(Role)
            .where(
                Role.id == role_id,
                or_(
                    Role.organization_id == organization_id,
                    (Role.organization_id.is_(None) & Role.is_system.is_(True)),
                ),
            )
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_roles_for_organization_by_ids(
        self,
        role_ids: Sequence[UUID],
        organization_id: UUID,
    ) -> list[Role]:
        if not role_ids:
            return []
        stmt = (
            select(Role)
            .where(
                Role.id.in_(list(role_ids)),
                or_(
                    Role.organization_id == organization_id,
                    (Role.organization_id.is_(None) & Role.is_system.is_(True)),
                ),
            )
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_role_by_slug_in_organization(
        self,
        slug: str,
        organization_id: UUID,
    ) -> Role | None:
        stmt = (
            select(Role)
            .where(
                Role.slug == slug,
                or_(
                    Role.organization_id == organization_id,
                    (Role.organization_id.is_(None) & Role.is_system.is_(True)),
                ),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def create_custom_role(
        self,
        *,
        organization_id: UUID,
        slug: str,
        name: str,
        description: str,
        permission_ids: Sequence[UUID],
        created_by_user_id: UUID,
    ) -> Role:
        role = Role(
            organization_id=organization_id,
            slug=slug,
            name=name,
            description=description,
            is_system=False,
            created_by_user_id=created_by_user_id,
            updated_by_user_id=created_by_user_id,
        )
        self.session.add(role)
        await self.session.flush()

        for perm_id in permission_ids:
            self.session.add(RolePermission(role_id=role.id, permission_id=perm_id))
        await self.session.flush()

        loaded = await self.get_role_for_organization(role.id, organization_id)
        if loaded is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("Newly created role could not be reloaded.")
        return loaded

    async def update_custom_role(
        self,
        role: Role,
        *,
        organization_id: UUID,
        name: str | None,
        description: str | None,
        permission_ids: Sequence[UUID] | None,
        updated_by_user_id: UUID,
    ) -> Role:
        if name is not None:
            role.name = name
        if description is not None:
            role.description = description
        role.updated_by_user_id = updated_by_user_id

        if permission_ids is not None:
            target_set = set(permission_ids)
            current_by_perm = {rp.permission_id: rp for rp in list(role.role_permissions)}
            for perm_id, rp in current_by_perm.items():
                if perm_id not in target_set:
                    await self.session.delete(rp)
            await self.session.flush()

            for perm_id in permission_ids:
                if perm_id not in current_by_perm:
                    self.session.add(RolePermission(role_id=role.id, permission_id=perm_id))

        await self.session.flush()
        self.session.expire(role, ["role_permissions"])
        loaded = await self.get_role_for_organization(role.id, organization_id)
        if loaded is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("Updated role could not be reloaded.")
        return loaded

    async def delete_custom_role(self, role: Role) -> None:
        await self.session.delete(role)
        await self.session.flush()

    async def count_assignments_for_role(self, role_id: UUID, organization_id: UUID) -> int:
        stmt = (
            select(func.count(UserRoleAssignment.id))
            .join(
                OrganizationMembership,
                OrganizationMembership.id == UserRoleAssignment.membership_id,
            )
            .where(
                UserRoleAssignment.role_id == role_id,
                OrganizationMembership.organization_id == organization_id,
            )
        )
        return int((await self.session.scalar(stmt)) or 0)

    async def list_organization_members(
        self,
        organization_id: UUID,
        *,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> list[OrganizationMembership]:
        stmt = (
            select(OrganizationMembership)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(OrganizationMembership.organization_id == organization_id)
            .options(
                selectinload(OrganizationMembership.user),
                selectinload(OrganizationMembership.organization),
                selectinload(OrganizationMembership.role_assignments)
                .selectinload(UserRoleAssignment.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            )
            .order_by(OrganizationMembership.created_at.asc())
        )
        if status_filter:
            stmt = stmt.where(OrganizationMembership.status == status_filter)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
        return list((await self.session.scalars(stmt)).all())

    async def get_membership_for_organization(
        self,
        membership_id: UUID,
        organization_id: UUID,
    ) -> OrganizationMembership | None:
        stmt = (
            select(OrganizationMembership)
            .where(
                OrganizationMembership.id == membership_id,
                OrganizationMembership.organization_id == organization_id,
            )
            .options(
                selectinload(OrganizationMembership.user),
                selectinload(OrganizationMembership.organization),
                selectinload(OrganizationMembership.role_assignments)
                .selectinload(UserRoleAssignment.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_membership_for_user_in_organization(
        self,
        user_id: UUID,
        organization_id: UUID,
    ) -> OrganizationMembership | None:
        stmt = (
            select(OrganizationMembership)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.organization_id == organization_id,
            )
            .options(
                selectinload(OrganizationMembership.user),
                selectinload(OrganizationMembership.organization),
                selectinload(OrganizationMembership.role_assignments)
                .selectinload(UserRoleAssignment.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def count_active_memberships_with_role_slug(
        self,
        organization_id: UUID,
        role_slug: str,
        *,
        exclude_membership_id: UUID | None = None,
    ) -> int:
        stmt = (
            select(func.count(func.distinct(OrganizationMembership.id)))
            .join(
                UserRoleAssignment,
                UserRoleAssignment.membership_id == OrganizationMembership.id,
            )
            .join(Role, Role.id == UserRoleAssignment.role_id)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                Role.slug == role_slug,
            )
        )
        if exclude_membership_id is not None:
            stmt = stmt.where(OrganizationMembership.id != exclude_membership_id)
        return int((await self.session.scalar(stmt)) or 0)

    async def replace_membership_roles(
        self,
        membership: OrganizationMembership,
        *,
        role_ids: Sequence[UUID],
        primary_role_slug: str,
        assigned_by_user_id: UUID,
    ) -> OrganizationMembership:
        target_set = set(role_ids)
        existing_by_role = {ra.role_id: ra for ra in list(membership.role_assignments)}

        for role_id, assignment in existing_by_role.items():
            if role_id not in target_set:
                await self.session.delete(assignment)
        await self.session.flush()

        for role_id in role_ids:
            if role_id not in existing_by_role:
                self.session.add(
                    UserRoleAssignment(
                        membership_id=membership.id,
                        role_id=role_id,
                        assigned_by_user_id=assigned_by_user_id,
                    )
                )

        membership.role = primary_role_slug
        await self.session.flush()
        self.session.expire(membership, ["role_assignments"])
        reloaded = await self.get_membership_for_organization(
            membership.id, membership.organization_id
        )
        if reloaded is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("Updated membership could not be reloaded.")
        return reloaded

    async def add_membership_roles(
        self,
        membership: OrganizationMembership,
        *,
        role_ids: Sequence[UUID],
        primary_role_slug: str | None,
        assigned_by_user_id: UUID,
    ) -> OrganizationMembership:
        for role_id in role_ids:
            self.session.add(
                UserRoleAssignment(
                    membership_id=membership.id,
                    role_id=role_id,
                    assigned_by_user_id=assigned_by_user_id,
                )
            )
        if primary_role_slug:
            membership.role = primary_role_slug
        await self.session.flush()
        self.session.expire(membership, ["role_assignments"])
        reloaded = await self.get_membership_for_organization(
            membership.id, membership.organization_id
        )
        if reloaded is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("Updated membership could not be reloaded.")
        return reloaded

    async def remove_membership_role(
        self,
        membership: OrganizationMembership,
        *,
        role_id: UUID,
        fallback_primary_slug: str,
    ) -> OrganizationMembership:
        for assignment in list(membership.role_assignments):
            if assignment.role_id == role_id:
                await self.session.delete(assignment)
                break
        membership.role = fallback_primary_slug
        await self.session.flush()
        self.session.expire(membership, ["role_assignments"])
        reloaded = await self.get_membership_for_organization(
            membership.id, membership.organization_id
        )
        if reloaded is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("Updated membership could not be reloaded.")
        return reloaded

    async def update_membership_status(
        self,
        membership: OrganizationMembership,
        status_value: str,
    ) -> OrganizationMembership:
        membership.status = status_value
        await self.session.flush()
        return membership

    async def list_active_policies(
        self,
        organization_id: UUID,
        *,
        resource_type: str | None = None,
        action: str | None = None,
    ) -> list[ResourceAccessPolicy]:
        stmt = select(ResourceAccessPolicy).where(
            ResourceAccessPolicy.organization_id == organization_id,
            ResourceAccessPolicy.is_active.is_(True),
        )
        if resource_type is not None:
            stmt = stmt.where(ResourceAccessPolicy.resource_type == resource_type)
        if action is not None:
            stmt = stmt.where(ResourceAccessPolicy.action == action)
        stmt = stmt.order_by(ResourceAccessPolicy.created_at.asc())
        return list((await self.session.scalars(stmt)).all())

    async def create_resource_access_policy(
        self,
        *,
        organization_id: UUID,
        resource_type: str,
        action: str,
        effect: str,
        scope: str,
        subject_type: str,
        subject_id: UUID,
        conditions: dict[str, Any] | None,
        created_by_user_id: UUID,
    ) -> ResourceAccessPolicy:
        policy = ResourceAccessPolicy(
            organization_id=organization_id,
            resource_type=resource_type,
            action=action,
            effect=effect,
            scope=scope,
            subject_type=subject_type,
            subject_id=subject_id,
            conditions=conditions,
            is_active=True,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(policy)
        await self.session.flush()
        return policy

    async def create_audit_event(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        target_type: str,
        target_id: UUID | None,
        request_id: str | None,
        event_metadata: dict[str, Any] | None = None,
    ) -> RbacAuditEvent:
        event = RbacAuditEvent(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            request_id=request_id,
            event_metadata=event_metadata,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_audit_events(
        self,
        organization_id: UUID,
        *,
        limit: int = 100,
    ) -> list[RbacAuditEvent]:
        stmt = (
            select(RbacAuditEvent)
            .where(RbacAuditEvent.organization_id == organization_id)
            .order_by(RbacAuditEvent.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    # ------------------------------------------------------------------
    # Isolated Platform RBAC domain (Super Admin)
    # ------------------------------------------------------------------

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        return await self.session.scalar(select(User).where(User.id == user_id).limit(1))

    async def list_active_platform_assignments_for_user(
        self,
        user_id: UUID,
    ) -> list[PlatformRoleAssignment]:
        stmt = (
            select(PlatformRoleAssignment)
            .where(
                PlatformRoleAssignment.user_id == user_id,
                PlatformRoleAssignment.revoked_at.is_(None),
            )
            .options(
                selectinload(PlatformRoleAssignment.platform_role)
                .selectinload(PlatformRole.role_permissions)
                .selectinload(PlatformRolePermission.platform_permission)
            )
        )
        assignments = list((await self.session.scalars(stmt)).all())
        now = datetime.now(UTC)
        active: list[PlatformRoleAssignment] = []
        for assignment in assignments:
            exp = assignment.expires_at
            if exp is not None:
                exp_utc = exp.replace(tzinfo=UTC) if exp.tzinfo is None else exp
                if exp_utc <= now:
                    continue
            active.append(assignment)
        return active

    async def list_platform_roles(self) -> list[PlatformRole]:
        stmt = (
            select(PlatformRole)
            .options(
                selectinload(PlatformRole.role_permissions).selectinload(
                    PlatformRolePermission.platform_permission
                )
            )
            .order_by(PlatformRole.name.asc())
        )
        return list((await self.session.scalars(stmt)).all())

    async def get_platform_role_by_slug(self, slug: str) -> PlatformRole | None:
        stmt = (
            select(PlatformRole)
            .where(PlatformRole.slug == slug)
            .options(
                selectinload(PlatformRole.role_permissions).selectinload(
                    PlatformRolePermission.platform_permission
                )
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def upsert_platform_role_assignment(
        self,
        *,
        user_id: UUID,
        platform_role_id: UUID,
        granted_by_user_id: UUID,
        justification: str,
        expires_at: datetime | None,
    ) -> PlatformRoleAssignment:
        existing = await self.session.scalar(
            select(PlatformRoleAssignment)
            .where(
                PlatformRoleAssignment.user_id == user_id,
                PlatformRoleAssignment.platform_role_id == platform_role_id,
            )
            .limit(1)
        )
        if existing is not None:
            existing.revoked_at = None
            existing.granted_by_user_id = granted_by_user_id
            existing.justification = justification
            existing.expires_at = expires_at
            await self.session.flush()
            return existing

        assignment = PlatformRoleAssignment(
            user_id=user_id,
            platform_role_id=platform_role_id,
            granted_by_user_id=granted_by_user_id,
            justification=justification,
            expires_at=expires_at,
        )
        self.session.add(assignment)
        await self.session.flush()
        return assignment

    async def create_platform_audit_event(
        self,
        *,
        actor_user_id: UUID | None,
        action: str,
        target_type: str,
        target_id: UUID | None,
        organization_id: UUID | None = None,
        justification: str | None = None,
        request_id: str | None = None,
        event_metadata: dict[str, Any] | None = None,
    ) -> PlatformAuditEvent:
        event = PlatformAuditEvent(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            organization_id=organization_id,
            justification=justification,
            request_id=request_id,
            event_metadata=event_metadata,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_platform_audit_events(self, *, limit: int = 100) -> list[PlatformAuditEvent]:
        stmt = (
            select(PlatformAuditEvent).order_by(PlatformAuditEvent.created_at.desc()).limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())
