from uuid import UUID

import pytest
from pydantic import ValidationError

from erp.api.workspace_user.enums import (
    InvitationStatusEnum,
    WorkspaceModuleEnum,
    WorkspacePermissionEnum,
    WorkspaceRoleEnum,
)
from erp.api.workspace_user.exceptions import (
    InvalidNameError,
    NameTooShortError,
)
from erp.api.workspace_user.schemas import (
    UserResponse,
    UserUpdateRequest,
    WorkspaceUserInviteRequest,
    WorkspaceUserPermissionSchema,
    WorkspaceUserResponse,
    WorkspaceUserUpdateRequest,
)

# ============================================================================
# SHARED TEST DATA
# ============================================================================

VALID_EMAIL = "person@example.com"

VALID_UUID = "12345678-1234-5678-1234-567812345678"


def permission_payload(
    module=WorkspaceModuleEnum.INVENTORY,
    permission=WorkspacePermissionEnum.READ,
):
    return {
        "module": module,
        "permission": permission,
    }


# ============================================================================
# WorkspaceUserPermissionSchema
# ============================================================================


def test_workspace_user_permission_schema_valid():
    result = WorkspaceUserPermissionSchema(
        module=WorkspaceModuleEnum.INVENTORY,
        permission=WorkspacePermissionEnum.UPDATE,
    )

    assert result.module == WorkspaceModuleEnum.INVENTORY
    assert result.permission == WorkspacePermissionEnum.UPDATE


@pytest.mark.parametrize("module", list(WorkspaceModuleEnum))
def test_workspace_user_permission_schema_accepts_all_modules(module):
    result = WorkspaceUserPermissionSchema(
        module=module,
        permission=WorkspacePermissionEnum.READ,
    )

    assert result.module == module


@pytest.mark.parametrize("permission", list(WorkspacePermissionEnum))
def test_workspace_user_permission_schema_accepts_all_permission_levels(permission):
    result = WorkspaceUserPermissionSchema(
        module=WorkspaceModuleEnum.INVENTORY,
        permission=permission,
    )

    assert result.permission == permission


@pytest.mark.parametrize(
    "payload",
    [
        {"module": "invalid_module", "permission": "read"},
        {"module": "inventory", "permission": "invalid_permission"},
        {"module": "invalid_module", "permission": "invalid_permission"},
        {"module": "inventory"},
        {"permission": "read"},
        {},
    ],
)
def test_workspace_user_permission_schema_rejects_invalid_payloads(payload):
    with pytest.raises(ValidationError):
        WorkspaceUserPermissionSchema(**payload)


# ============================================================================
# WorkspaceUserInviteRequest
# ============================================================================


def test_workspace_user_invite_request_valid():
    result = WorkspaceUserInviteRequest(
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.EDIT_ONLY,
    )

    assert result.email == VALID_EMAIL
    assert result.role == WorkspaceRoleEnum.EDIT_ONLY
    assert result.permissions == []


@pytest.mark.parametrize("role", list(WorkspaceRoleEnum))
def test_workspace_user_invite_request_accepts_all_roles_without_permissions(role):
    result = WorkspaceUserInviteRequest(
        email=VALID_EMAIL,
        role=role,
    )

    assert result.role == role
    assert result.permissions == []


def test_workspace_user_invite_request_accepts_mixed_role_with_permissions():
    permissions = [
        permission_payload(
            WorkspaceModuleEnum.INVENTORY,
            WorkspacePermissionEnum.UPDATE,
        ),
        permission_payload(
            WorkspaceModuleEnum.CUSTOMERS,
            WorkspacePermissionEnum.READ,
        ),
    ]

    result = WorkspaceUserInviteRequest(
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.MIXED,
        permissions=permissions,
    )

    assert result.role == WorkspaceRoleEnum.MIXED
    assert len(result.permissions) == 2
    assert result.permissions[0].module == WorkspaceModuleEnum.INVENTORY
    assert result.permissions[0].permission == WorkspacePermissionEnum.UPDATE
    assert result.permissions[1].module == WorkspaceModuleEnum.CUSTOMERS
    assert result.permissions[1].permission == WorkspacePermissionEnum.READ


def test_workspace_user_invite_request_accepts_mixed_role_without_permissions():
    result = WorkspaceUserInviteRequest(
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.MIXED,
    )

    assert result.role == WorkspaceRoleEnum.MIXED
    assert result.permissions == []


def test_workspace_user_invite_request_rejects_permissions_for_full_admin():
    with pytest.raises(ValidationError, match="Module permissions are only supported"):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.FULL_ADMIN,
            permissions=[
                permission_payload(),
            ],
        )


def test_workspace_user_invite_request_rejects_permissions_for_edit_only():
    with pytest.raises(ValidationError, match="Module permissions are only supported"):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.EDIT_ONLY,
            permissions=[
                permission_payload(),
            ],
        )


def test_workspace_user_invite_request_rejects_permissions_for_read_only():
    with pytest.raises(ValidationError, match="Module permissions are only supported"):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.READ_ONLY,
            permissions=[
                permission_payload(),
            ],
        )


def test_workspace_user_invite_request_rejects_duplicate_modules():
    with pytest.raises(ValidationError, match="A module can only have one permission"):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.MIXED,
            permissions=[
                permission_payload(
                    WorkspaceModuleEnum.INVENTORY,
                    WorkspacePermissionEnum.READ,
                ),
                permission_payload(
                    WorkspaceModuleEnum.INVENTORY,
                    WorkspacePermissionEnum.UPDATE,
                ),
            ],
        )


def test_workspace_user_invite_request_allows_different_permissions_for_different_modules():
    result = WorkspaceUserInviteRequest(
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            permission_payload(
                WorkspaceModuleEnum.INVENTORY,
                WorkspacePermissionEnum.READ,
            ),
            permission_payload(
                WorkspaceModuleEnum.CUSTOMERS,
                WorkspacePermissionEnum.UPDATE,
            ),
        ],
    )

    assert len(result.permissions) == 2


def test_workspace_user_invite_request_rejects_invalid_email():
    with pytest.raises(ValidationError):
        WorkspaceUserInviteRequest(
            email="not-an-email",
            role=WorkspaceRoleEnum.EDIT_ONLY,
        )


def test_workspace_user_invite_request_requires_email():
    with pytest.raises(ValidationError):
        WorkspaceUserInviteRequest(
            role=WorkspaceRoleEnum.EDIT_ONLY,
        )


def test_workspace_user_invite_request_requires_role():
    with pytest.raises(ValidationError):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
        )


def test_workspace_user_invite_request_rejects_invalid_role():
    with pytest.raises(ValidationError):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role="MEMBER",
        )


def test_workspace_user_invite_request_rejects_invalid_permission_payload():
    with pytest.raises(ValidationError):
        WorkspaceUserInviteRequest(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.MIXED,
            permissions=[
                {
                    "module": "invalid_module",
                    "permission": "read",
                },
            ],
        )


def test_workspace_user_invite_request_uses_independent_default_permissions():
    first = WorkspaceUserInviteRequest(
        email="first@example.com",
        role=WorkspaceRoleEnum.MIXED,
    )
    second = WorkspaceUserInviteRequest(
        email="second@example.com",
        role=WorkspaceRoleEnum.MIXED,
    )

    first.permissions.append(
        WorkspaceUserPermissionSchema(
            module=WorkspaceModuleEnum.INVENTORY,
            permission=WorkspacePermissionEnum.READ,
        )
    )

    assert second.permissions == []


# ============================================================================
# WorkspaceUserUpdateRequest
# ============================================================================


def test_workspace_user_update_request_valid():
    result = WorkspaceUserUpdateRequest(
        is_deleted=True,
        role=WorkspaceRoleEnum.FULL_ADMIN,
        status=InvitationStatusEnum.PENDING.value,
    )

    assert result.is_deleted is True
    assert result.role == WorkspaceRoleEnum.FULL_ADMIN
    assert result.status == InvitationStatusEnum.PENDING.value


def test_workspace_user_update_request_allows_omitted_fields():
    result = WorkspaceUserUpdateRequest()

    assert result.is_deleted is None
    assert result.role is None
    assert result.status is None
    assert result.permissions is None


def test_workspace_user_update_request_allows_partial_is_deleted_update():
    result = WorkspaceUserUpdateRequest(is_deleted=True)

    assert result.is_deleted is True
    assert result.role is None
    assert result.status is None
    assert result.permissions is None


def test_workspace_user_update_request_allows_partial_status_update():
    result = WorkspaceUserUpdateRequest(
        status=InvitationStatusEnum.PENDING.value,
    )

    assert result.status == InvitationStatusEnum.PENDING.value
    assert result.role is None
    assert result.is_deleted is None


@pytest.mark.parametrize("role", list(WorkspaceRoleEnum))
def test_workspace_user_update_request_accepts_all_roles_without_permissions(role):
    if role == WorkspaceRoleEnum.MIXED:
        result = WorkspaceUserUpdateRequest(
            role=role,
            permissions=[],
        )
    else:
        result = WorkspaceUserUpdateRequest(role=role)

    assert result.role == role


def test_workspace_user_update_request_accepts_mixed_role_with_empty_permissions():
    result = WorkspaceUserUpdateRequest(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[],
    )

    assert result.role == WorkspaceRoleEnum.MIXED
    assert result.permissions == []


def test_workspace_user_update_request_accepts_mixed_role_with_permissions():
    result = WorkspaceUserUpdateRequest(
        role=WorkspaceRoleEnum.MIXED,
        permissions=[
            permission_payload(
                WorkspaceModuleEnum.INVENTORY,
                WorkspacePermissionEnum.UPDATE,
            ),
            permission_payload(
                WorkspaceModuleEnum.CUSTOMERS,
                WorkspacePermissionEnum.READ,
            ),
        ],
    )

    assert result.role == WorkspaceRoleEnum.MIXED
    assert len(result.permissions) == 2


def test_workspace_user_update_request_requires_permissions_when_changing_to_mixed():
    with pytest.raises(ValidationError, match="Permissions must be provided"):
        WorkspaceUserUpdateRequest(
            role=WorkspaceRoleEnum.MIXED,
        )


def test_workspace_user_update_request_rejects_duplicate_modules():
    with pytest.raises(ValidationError, match="A module can only have one permission"):
        WorkspaceUserUpdateRequest(
            role=WorkspaceRoleEnum.MIXED,
            permissions=[
                permission_payload(
                    WorkspaceModuleEnum.INVENTORY,
                    WorkspacePermissionEnum.READ,
                ),
                permission_payload(
                    WorkspaceModuleEnum.INVENTORY,
                    WorkspacePermissionEnum.UPDATE,
                ),
            ],
        )


@pytest.mark.parametrize(
    "role",
    [
        WorkspaceRoleEnum.FULL_ADMIN,
        WorkspaceRoleEnum.EDIT_ONLY,
        WorkspaceRoleEnum.READ_ONLY,
    ],
)
def test_workspace_user_update_request_rejects_permissions_for_non_mixed_roles(role):
    with pytest.raises(ValidationError, match="Module permissions are only supported"):
        WorkspaceUserUpdateRequest(
            role=role,
            permissions=[
                permission_payload(),
            ],
        )


def test_workspace_user_update_request_allows_empty_permissions_for_non_mixed_role():
    result = WorkspaceUserUpdateRequest(
        role=WorkspaceRoleEnum.EDIT_ONLY,
        permissions=[],
    )

    assert result.role == WorkspaceRoleEnum.EDIT_ONLY
    assert result.permissions == []


def test_workspace_user_update_request_allows_permissions_without_role():
    """The service validates permissions against the member's effective role."""
    result = WorkspaceUserUpdateRequest(
        permissions=[
            permission_payload(),
        ],
    )

    assert result.role is None
    assert len(result.permissions) == 1


def test_workspace_user_update_request_allows_explicit_none_permissions_without_role():
    result = WorkspaceUserUpdateRequest(
        permissions=None,
    )

    assert result.permissions is None


def test_workspace_user_update_request_rejects_invalid_role():
    with pytest.raises(ValidationError):
        WorkspaceUserUpdateRequest(
            role="NOT_A_VALID_ROLE",
        )


def test_workspace_user_update_request_rejects_invalid_permission_payload():
    with pytest.raises(ValidationError):
        WorkspaceUserUpdateRequest(
            role=WorkspaceRoleEnum.MIXED,
            permissions=[
                {
                    "module": "invalid_module",
                    "permission": "read",
                },
            ],
        )


# ============================================================================
# WorkspaceUserResponse
# ============================================================================


def test_workspace_user_response_valid():
    result = WorkspaceUserResponse(
        id=VALID_UUID,
        name="Test Workspace",
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.FULL_ADMIN,
        status=InvitationStatusEnum.ACTIVE.value,
    )

    assert result.id == UUID(VALID_UUID)
    assert result.name == "Test Workspace"
    assert result.email == VALID_EMAIL
    assert result.role == WorkspaceRoleEnum.FULL_ADMIN
    assert result.status == InvitationStatusEnum.ACTIVE.value
    assert result.permissions == []


def test_workspace_user_response_allows_optional_id_and_name():
    result = WorkspaceUserResponse(
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.FULL_ADMIN,
        status=InvitationStatusEnum.ACTIVE.value,
    )

    assert result.id is None
    assert result.name is None


def test_workspace_user_response_accepts_permissions():
    result = WorkspaceUserResponse(
        id=VALID_UUID,
        name="Test User",
        email=VALID_EMAIL,
        role=WorkspaceRoleEnum.MIXED,
        status=InvitationStatusEnum.ACTIVE.value,
        permissions=[
            permission_payload(
                WorkspaceModuleEnum.INVENTORY,
                WorkspacePermissionEnum.UPDATE,
            ),
        ],
    )

    assert len(result.permissions) == 1
    assert result.permissions[0].module == WorkspaceModuleEnum.INVENTORY
    assert result.permissions[0].permission == WorkspacePermissionEnum.UPDATE


def test_workspace_user_response_rejects_invalid_email():
    with pytest.raises(ValidationError):
        WorkspaceUserResponse(
            email="invalid-email",
            role=WorkspaceRoleEnum.FULL_ADMIN,
            status=InvitationStatusEnum.ACTIVE.value,
        )


def test_workspace_user_response_rejects_invalid_role():
    with pytest.raises(ValidationError):
        WorkspaceUserResponse(
            email=VALID_EMAIL,
            role="INVALID_ROLE",
            status=InvitationStatusEnum.ACTIVE.value,
        )


def test_workspace_user_response_rejects_invalid_uuid():
    with pytest.raises(ValidationError):
        WorkspaceUserResponse(
            id="not-a-uuid",
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.FULL_ADMIN,
            status=InvitationStatusEnum.ACTIVE.value,
        )


def test_workspace_user_response_rejects_invalid_permissions():
    with pytest.raises(ValidationError):
        WorkspaceUserResponse(
            email=VALID_EMAIL,
            role=WorkspaceRoleEnum.MIXED,
            status=InvitationStatusEnum.ACTIVE.value,
            permissions=[
                {
                    "module": "invalid_module",
                    "permission": "read",
                },
            ],
        )


def test_workspace_user_response_uses_independent_default_permissions():
    first = WorkspaceUserResponse(
        email="first@example.com",
        role=WorkspaceRoleEnum.FULL_ADMIN,
        status=InvitationStatusEnum.ACTIVE.value,
    )
    second = WorkspaceUserResponse(
        email="second@example.com",
        role=WorkspaceRoleEnum.FULL_ADMIN,
        status=InvitationStatusEnum.ACTIVE.value,
    )

    first.permissions.append(
        WorkspaceUserPermissionSchema(
            module=WorkspaceModuleEnum.INVENTORY,
            permission=WorkspacePermissionEnum.READ,
        )
    )

    assert second.permissions == []


# ============================================================================
# UserUpdateRequest
# ============================================================================


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_accepts_valid_name(field):
    result = UserUpdateRequest(**{field: "John"})

    assert getattr(result, field) == "John"


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_strips_name_whitespace(field):
    result = UserUpdateRequest(**{field: "  John Smith  "})

    assert getattr(result, field) == "John Smith"


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_allows_none(field):
    result = UserUpdateRequest(**{field: None})

    assert getattr(result, field) is None


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_rejects_single_character_name(field):
    with pytest.raises(ValidationError):
        UserUpdateRequest(**{field: "J"})


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_rejects_name_that_becomes_too_short_after_stripping(field):
    with pytest.raises(NameTooShortError):
        UserUpdateRequest(**{field: " A "})


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_user_update_request_rejects_name_without_letters(field):
    with pytest.raises(NameTooShortError):
        UserUpdateRequest(**{field: " -' "})


@pytest.mark.parametrize("field", ["first_name", "last_name"])
@pytest.mark.parametrize(
    "value",
    [
        "John123",
        "John@",
        "John_Smith",
        "John.Smith",
        "John!",
        "John#",
        "John/",
        "John\\",
        "John:",
        "John;",
        "John,",
    ],
)
def test_user_update_request_rejects_invalid_name_characters(field, value):
    with pytest.raises(InvalidNameError):
        UserUpdateRequest(**{field: value})


@pytest.mark.parametrize("field", ["first_name", "last_name"])
@pytest.mark.parametrize(
    "value",
    [
        "Jean-Luc",
        "O'Connor",
        "O’Connor",  # noqa: RUF001
        "Mary Jane",
        "D'Arcy Smith",
    ],
)
def test_user_update_request_accepts_allowed_punctuation(field, value):
    result = UserUpdateRequest(**{field: value})

    assert getattr(result, field) == value


def test_user_update_request_accepts_unicode_letters():
    result = UserUpdateRequest(
        first_name="José",
        last_name="Müller",
    )

    assert result.first_name == "José"
    assert result.last_name == "Müller"


def test_user_update_request_accepts_unicode_names_from_different_scripts():
    result = UserUpdateRequest(
        first_name="李明",
        last_name="山田",
    )

    assert result.first_name == "李明"
    assert result.last_name == "山田"


def test_user_update_request_accepts_empty_update():
    result = UserUpdateRequest()

    assert result.first_name is None
    assert result.last_name is None
    assert result.email is None


def test_user_update_request_accepts_valid_email():
    result = UserUpdateRequest(email=VALID_EMAIL)

    assert result.email == VALID_EMAIL


def test_user_update_request_rejects_invalid_email():
    with pytest.raises(ValidationError):
        UserUpdateRequest(email="invalid-email")


def test_user_update_request_rejects_name_exceeding_maximum_length():
    with pytest.raises(ValidationError):
        UserUpdateRequest(first_name="A" * 51)


def test_user_update_request_accepts_name_at_maximum_length():
    name = "A" * 50

    result = UserUpdateRequest(first_name=name)

    assert result.first_name == name


def test_user_update_request_accepts_name_at_minimum_length():
    result = UserUpdateRequest(first_name="Jo")

    assert result.first_name == "Jo"


def test_user_update_request_rejects_empty_name():
    with pytest.raises(ValidationError):
        UserUpdateRequest(first_name="")


# ============================================================================
# UserResponse
# ============================================================================


def test_user_response_valid():
    result = UserResponse(
        id=VALID_UUID,
        email=VALID_EMAIL,
        first_name="John",
        last_name="Smith",
    )

    assert result.id == UUID(VALID_UUID)
    assert result.first_name == "John"
    assert result.last_name == "Smith"
    assert result.email == VALID_EMAIL


def test_user_response_allows_none_names():
    result = UserResponse(
        id=VALID_UUID,
        email=VALID_EMAIL,
        first_name=None,
        last_name=None,
    )

    assert result.first_name is None
    assert result.last_name is None


def test_user_response_rejects_invalid_email():
    with pytest.raises(ValidationError):
        UserResponse(
            id=VALID_UUID,
            email="invalid-email",
            first_name="John",
            last_name="Smith",
        )


def test_user_response_rejects_invalid_uuid():
    with pytest.raises(ValidationError):
        UserResponse(
            id="invalid-uuid",
            email=VALID_EMAIL,
            first_name="John",
            last_name="Smith",
        )


def test_user_response_requires_id():
    with pytest.raises(ValidationError):
        UserResponse(
            email=VALID_EMAIL,
            first_name="John",
            last_name="Smith",
        )


def test_user_response_requires_email():
    with pytest.raises(ValidationError):
        UserResponse(
            id=VALID_UUID,
            first_name="John",
            last_name="Smith",
        )
