from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp.api.auth.dependencies import get_current_workspace_user
from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.pricing.exceptions import ActiveSubscriptionNotFoundError
from erp.api.pricing.models import PricingSubscription
from erp.api.workspace_user.enums import (
    WorkspaceModuleEnum,
    WorkspacePermissionEnum,
    WorkspaceRoleEnum,
)
from erp.api.workspace_user.models import WorkspaceUser
from erp.database.base import get_db

READ_METHODS = {"GET", "HEAD", "OPTIONS"}
UPDATE_METHODS = {"POST", "PUT", "PATCH"}


ELIGIBLE_ROUTES_EVEN_IF_READ_ONLY = {
    "create_note",
    "update_note",
    "update_me",
}


def _enum_value(value: object) -> str:
    return str(getattr(value, "value", value))


async def verify_workspace_access(
    request: Request,
    workspace_id: UUID,
    workspace_user: Annotated[
        WorkspaceUser,
        Depends(get_current_workspace_user),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WorkspaceUser:
    """
    Verify authentication, active workspace membership and subscription.

    Module permissions are deliberately handled separately.
    """
    subscription_query = select(PricingSubscription.plan_id).where(
        PricingSubscription.workspace_id == workspace_id,
        PricingSubscription.is_active.is_(True),
    )

    result = await db.execute(subscription_query)
    subscription_id = result.scalar_one_or_none()

    if subscription_id is None:
        raise ActiveSubscriptionNotFoundError()

    request.state.workspace_user = workspace_user
    request.state.subscription_id = subscription_id

    return workspace_user


def require_module_access(module: WorkspaceModuleEnum) -> Callable[[Request, WorkspaceUser], Awaitable[None]]:
    """
    Enforce access to a specific ERP module.

    FULL_ADMIN: all operations.
    EDIT_ONLY: read/create/update.
    READ_ONLY: read only.
    MIXED: use the configured module permission.

    DELETE is exclusively reserved for FULL_ADMIN.
    """

    async def dependency(
        request: Request,
        workspace_user: Annotated[
            WorkspaceUser,
            Depends(verify_workspace_access),
        ],
    ) -> None:
        role = _enum_value(workspace_user.role)
        method = request.method.upper()
        endpoint = request.scope.get("endpoint")
        route_name = getattr(endpoint, "__name__", "")

        if method == "DELETE":
            if role == WorkspaceRoleEnum.FULL_ADMIN.value:
                return
            raise InsufficientPermissionsError()

        if method in READ_METHODS:
            required_permission = WorkspacePermissionEnum.READ
        elif method in UPDATE_METHODS:
            required_permission = WorkspacePermissionEnum.UPDATE
        else:
            raise InsufficientPermissionsError()

        if role == WorkspaceRoleEnum.FULL_ADMIN.value:
            return

        if role == WorkspaceRoleEnum.EDIT_ONLY.value:
            return

        if role == WorkspaceRoleEnum.READ_ONLY.value:
            if required_permission == WorkspacePermissionEnum.READ:
                return

            if route_name in ELIGIBLE_ROUTES_EVEN_IF_READ_ONLY:
                return

            raise InsufficientPermissionsError()

        if role == WorkspaceRoleEnum.MIXED.value:
            module_permission = next(
                (
                    permission.permission
                    for permission in workspace_user.permissions
                    if (not permission.is_deleted and _enum_value(permission.module) == module.value)
                ),
                WorkspacePermissionEnum.NO_ACCESS,
            )

            permission_value = _enum_value(module_permission)

            if permission_value == WorkspacePermissionEnum.NO_ACCESS.value:
                raise InsufficientPermissionsError()

            if required_permission == WorkspacePermissionEnum.READ and permission_value in {
                WorkspacePermissionEnum.READ.value,
                WorkspacePermissionEnum.UPDATE.value,
            }:
                return

            if (
                required_permission == WorkspacePermissionEnum.UPDATE
                and permission_value == WorkspacePermissionEnum.UPDATE.value
            ):
                return

            raise InsufficientPermissionsError()

        raise InsufficientPermissionsError()

    return dependency


async def require_member_management(
    workspace_user: Annotated[
        WorkspaceUser,
        Depends(verify_workspace_access),
    ],
) -> None:
    """Only FULL_ADMIN and EDIT_ONLY can manage workspace members."""
    role = _enum_value(workspace_user.role)

    if role not in {
        WorkspaceRoleEnum.FULL_ADMIN.value,
        WorkspaceRoleEnum.EDIT_ONLY.value,
    }:
        raise InsufficientPermissionsError()


async def require_full_admin(
    workspace_user: Annotated[
        WorkspaceUser,
        Depends(verify_workspace_access),
    ],
) -> None:
    """Only FULL_ADMIN can perform workspace administration actions."""
    if _enum_value(workspace_user.role) != WorkspaceRoleEnum.FULL_ADMIN.value:
        raise InsufficientPermissionsError()
