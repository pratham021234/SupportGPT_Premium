"""Idempotent RBAC system permission and role template seeder."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import (
    ORGANIZATION_PERMISSIONS,
    OWNER_ROLE_SLUG,
    PLATFORM_PERMISSIONS,
    PLATFORM_ROLE_TEMPLATES,
    SYSTEM_ROLE_TEMPLATES,
    deterministic_rbac_id,
)
from app.models.permission import Permission
from app.models.platform_rbac import (
    PlatformPermission,
    PlatformRole,
    PlatformRolePermission,
)
from app.models.role import Role
from app.models.role_permission import RolePermission


async def ensure_rbac_seeded(session: AsyncSession) -> Role:
    """Ensure all canonical permissions and system role templates exist in the DB.

    Returns the canonical `Organization Owner` system role template.
    """
    # 1. Ensure all organization permissions exist (supports additive upgrades)
    existing_perms = list((await session.scalars(select(Permission))).all())
    perm_id_by_key: dict[str, Permission] = {perm.key: perm for perm in existing_perms}
    added_any_perm = False

    for pdef in ORGANIZATION_PERMISSIONS:
        if pdef.key not in perm_id_by_key:
            perm = Permission(
                id=deterministic_rbac_id("perm", pdef.key),
                key=pdef.key,
                resource=pdef.resource,
                action=pdef.action,
                access_level=pdef.access_level,
                description=pdef.description,
            )
            session.add(perm)
            perm_id_by_key[pdef.key] = perm
            added_any_perm = True

    if added_any_perm:
        await session.flush()

    # 2. Ensure system organization role templates and their canonical permissions
    existing_system_roles = {
        r.slug: r
        for r in (
            await session.scalars(
                select(Role).where(Role.is_system.is_(True), Role.organization_id.is_(None))
            )
        ).all()
    }

    for rdef in SYSTEM_ROLE_TEMPLATES:
        role = existing_system_roles.get(rdef.slug)
        if role is None:
            role = Role(
                id=deterministic_rbac_id("role", rdef.slug),
                organization_id=None,
                slug=rdef.slug,
                name=rdef.name,
                description=rdef.description,
                is_system=True,
            )
            session.add(role)
            existing_system_roles[rdef.slug] = role
            await session.flush()

        existing_rp_ids = set(
            (
                await session.scalars(
                    select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
                )
            ).all()
        )
        for perm_key in sorted(rdef.permissions):
            perm = perm_id_by_key[perm_key]
            if perm.id not in existing_rp_ids:
                session.add(
                    RolePermission(
                        id=deterministic_rbac_id("role_perm", f"{rdef.slug}:{perm_key}"),
                        role_id=role.id,
                        permission_id=perm.id,
                    )
                )
                existing_rp_ids.add(perm.id)

    # 3. Seed platform permissions and roles
    existing_plat_perms = {
        p.key: p for p in (await session.scalars(select(PlatformPermission))).all()
    }
    for ppdef in PLATFORM_PERMISSIONS:
        if ppdef.key not in existing_plat_perms:
            pp = PlatformPermission(
                id=deterministic_rbac_id("plat_perm", ppdef.key),
                key=ppdef.key,
                resource=ppdef.resource,
                action=ppdef.action,
                description=ppdef.description,
            )
            session.add(pp)
            existing_plat_perms[ppdef.key] = pp

    await session.flush()

    existing_plat_roles = {r.slug: r for r in (await session.scalars(select(PlatformRole))).all()}
    for prdef in PLATFORM_ROLE_TEMPLATES:
        prole = existing_plat_roles.get(prdef.slug)
        if prole is None:
            prole = PlatformRole(
                id=deterministic_rbac_id("plat_role", prdef.slug),
                slug=prdef.slug,
                name=prdef.name,
                description=prdef.description,
                is_system=True,
            )
            session.add(prole)
            await session.flush()
            for perm_key in sorted(prdef.permissions):
                pp = existing_plat_perms[perm_key]
                session.add(
                    PlatformRolePermission(
                        id=deterministic_rbac_id("plat_role_perm", f"{prdef.slug}:{perm_key}"),
                        platform_role_id=prole.id,
                        platform_permission_id=pp.id,
                    )
                )

    await session.flush()
    return existing_system_roles[OWNER_ROLE_SLUG]
