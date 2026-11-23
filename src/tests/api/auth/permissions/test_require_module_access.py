import pytest

from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.auth.permissions import (
    ELIGIBLE_ROUTES_EVEN_IF_READ_ONLY,
    require_module_access,
)
from erp.api.workspace_user.enums import (
    WorkspaceModuleEnum,
    WorkspacePermissionEnum,
    WorkspaceRoleEnum,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"],
)
async def test_full_admin_can_access_all_supported_methods(
    request_factory,
    workspace_user_factory,
    method,
):
    request = request_factory(method=method)
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.FULL_ADMIN,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH"],
)
async def test_edit_only_can_read_create_and_update(
    request_factory,
    workspace_user_factory,
    method,
):
    request = request_factory(method=method)
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.EDIT_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
async def test_edit_only_cannot_delete(
    request_factory,
    workspace_user_factory,
):
    request = request_factory(method="DELETE")
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.EDIT_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "HEAD", "OPTIONS"],
)
async def test_read_only_can_read(
    request_factory,
    workspace_user_factory,
    method,
):
    request = request_factory(method=method)
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.READ_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "endpoint_name"),
    [
        ("POST", "create_note"),
        ("PUT", "update_note"),
        ("PATCH", "update_note"),
        ("PATCH", "update_me"),
    ],
)
async def test_read_only_can_access_explicitly_eligible_routes(
    request_factory,
    workspace_user_factory,
    method,
    endpoint_name,
):
    request = request_factory(
        method=method,
        endpoint_name=endpoint_name,
    )
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.READ_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
async def test_read_only_eligible_routes_are_explicitly_defined():
    assert {
        "create_note",
        "update_note",
        "update_me",
    } == ELIGIBLE_ROUTES_EVEN_IF_READ_ONLY


@pytest.mark.asyncio
async def test_read_only_cannot_update_unlisted_routes(
    request_factory,
    workspace_user_factory,
):
    request = request_factory(
        method="PATCH",
        endpoint_name="update_inventory",
    )
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.READ_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["POST", "PUT", "PATCH", "DELETE"],
)
async def test_read_only_cannot_modify_or_delete(
    request_factory,
    workspace_user_factory,
    method,
):
    request = request_factory(method=method)
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.READ_ONLY,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "POST", "PUT", "PATCH", "DELETE"],
)
async def test_mixed_without_module_permission_has_no_access(
    request_factory,
    workspace_user_factory,
    method,
):
    request = request_factory(method=method)
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
async def test_mixed_permission_for_another_module_does_not_grant_access(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
):
    request = request_factory(method="GET")

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.ITEMS,
                permission=WorkspacePermissionEnum.UPDATE,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "POST", "PUT", "PATCH", "DELETE"],
)
async def test_mixed_no_access_permission_denies_everything(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
    method,
):
    request = request_factory(method=method)

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.NO_ACCESS,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "HEAD", "OPTIONS"],
)
async def test_mixed_read_permission_allows_read_methods(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
    method,
):
    request = request_factory(method=method)

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.READ,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["POST", "PUT", "PATCH", "DELETE"],
)
async def test_mixed_read_permission_cannot_modify(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
    method,
):
    request = request_factory(method=method)

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.READ,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method",
    ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH"],
)
async def test_mixed_update_permission_allows_read_and_update(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
    method,
):
    request = request_factory(method=method)

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.UPDATE,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    result = await dependency(request, workspace_user)

    assert result is None


@pytest.mark.asyncio
async def test_mixed_update_permission_cannot_delete(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
):
    request = request_factory(method="DELETE")

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.UPDATE,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
async def test_deleted_module_permission_does_not_grant_access(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
):
    request = request_factory(method="GET")

    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.UPDATE,
                is_deleted=True,
            )
        ],
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    ["UNKNOWN", "unknown", None],
)
async def test_unknown_role_is_denied(
    request_factory,
    workspace_user_factory,
    role,
):
    request = request_factory(method="GET")
    workspace_user = workspace_user_factory(role=role)

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [
        WorkspaceRoleEnum.FULL_ADMIN,
        WorkspaceRoleEnum.EDIT_ONLY,
        WorkspaceRoleEnum.READ_ONLY,
        WorkspaceRoleEnum.MIXED,
        "UNKNOWN",
    ],
)
async def test_unsupported_http_method_is_denied(
    request_factory,
    workspace_user_factory,
    module_permission_factory,
    role,
):
    request = request_factory(method="TRACE")

    permissions = []
    if role == WorkspaceRoleEnum.MIXED:
        permissions = [
            module_permission_factory(
                module=WorkspaceModuleEnum.INVENTORY,
                permission=WorkspacePermissionEnum.UPDATE,
            )
        ]

    workspace_user = workspace_user_factory(
        role=role,
        permissions=permissions,
    )

    dependency = require_module_access(WorkspaceModuleEnum.INVENTORY)

    with pytest.raises(InsufficientPermissionsError):
        await dependency(request, workspace_user)
