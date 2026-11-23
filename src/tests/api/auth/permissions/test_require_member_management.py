import pytest

from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.auth.permissions import require_member_management
from erp.api.workspace_user.enums import WorkspaceRoleEnum


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [
        WorkspaceRoleEnum.FULL_ADMIN,
        WorkspaceRoleEnum.EDIT_ONLY,
    ],
)
async def test_allowed_roles_can_manage_members(
    workspace_user_factory,
    role,
):
    workspace_user = workspace_user_factory(role=role)

    result = await require_member_management(workspace_user)

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [
        WorkspaceRoleEnum.READ_ONLY,
        WorkspaceRoleEnum.MIXED,
        "UNKNOWN",
        "unknown",
        None,
    ],
)
async def test_disallowed_roles_cannot_manage_members(
    workspace_user_factory,
    role,
):
    workspace_user = workspace_user_factory(role=role)

    with pytest.raises(InsufficientPermissionsError):
        await require_member_management(workspace_user)
