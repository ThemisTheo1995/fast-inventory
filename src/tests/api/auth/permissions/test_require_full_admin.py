import pytest

from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.auth.permissions import require_full_admin
from erp.api.workspace_user.enums import WorkspaceRoleEnum


@pytest.mark.asyncio
async def test_full_admin_can_perform_administration_actions(
    workspace_user_factory,
):
    workspace_user = workspace_user_factory(
        role=WorkspaceRoleEnum.FULL_ADMIN,
    )

    result = await require_full_admin(workspace_user)

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [
        WorkspaceRoleEnum.EDIT_ONLY,
        WorkspaceRoleEnum.READ_ONLY,
        WorkspaceRoleEnum.MIXED,
        "UNKNOWN",
        "unknown",
        None,
    ],
)
async def test_non_full_admin_cannot_perform_administration_actions(
    workspace_user_factory,
    role,
):
    workspace_user = workspace_user_factory(role=role)

    with pytest.raises(InsufficientPermissionsError):
        await require_full_admin(workspace_user)
