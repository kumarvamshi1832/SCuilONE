"""Single definition of the tenant (customer CRM) roles and who may assign them.

The `roles` table is shared by every kind of account (platform staff, industry teams, tenant users), so a role being
present in the table does not make it assignable to a tenant user. These seven names are the only roles a tenant
may give to its own users; they match the seeded names in app.database.seed_role_permissions.
"""
from __future__ import annotations

from fastapi import HTTPException, status

TENANT_OWNER = "Tenant Owner"

TENANT_ROLE_NAMES: tuple[str, ...] = (
    "Tenant Owner",
    "Tenant Admin",
    "Manager",
    "Sales User",
    "Operations User",
    "Support User",
    "Read-only / Auditor",
)

# actor role -> roles that actor may assign. Any other actor role (Manager, Sales, Operations, Support, Auditor,
# platform roles, or no role) may not assign tenant roles at all. Only the Tenant Owner can hand out Tenant Owner.
ASSIGNABLE_ROLES_BY_ACTOR: dict[str, tuple[str, ...]] = {
    "Tenant Owner": TENANT_ROLE_NAMES,
    "Tenant Admin": tuple(name for name in TENANT_ROLE_NAMES if name != TENANT_OWNER),
}


def is_tenant_role(role_name: str | None) -> bool:
    return role_name in TENANT_ROLE_NAMES


def assignable_role_names(actor_role: str | None) -> tuple[str, ...]:
    return ASSIGNABLE_ROLES_BY_ACTOR.get(actor_role or "", ())


def ensure_can_assign_tenant_role(actor_role: str | None, target_role: str) -> None:
    """Raise 400 for a role outside the seven tenant roles and 403 when the actor may not assign it."""
    if not is_tenant_role(target_role):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid role. Choose one of the tenant roles.",
        )
    if target_role not in assignable_role_names(actor_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You are not allowed to assign the '{target_role}' role.",
        )
