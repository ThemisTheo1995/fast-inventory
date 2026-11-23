import unicodedata
from typing import Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from erp.api.workspace_user.enums import (
    InvitationStatusEnum,
    WorkspaceModuleEnum,
    WorkspacePermissionEnum,
    WorkspaceRoleEnum,
)
from erp.api.workspace_user.exceptions import (
    InvalidNameError,
    NameTooLongError,
    NameTooShortError,
)


class WorkspaceUserPermissionSchema(BaseModel):
    module: WorkspaceModuleEnum
    permission: WorkspacePermissionEnum


class WorkspaceUserInviteRequest(BaseModel):
    email: EmailStr
    role: WorkspaceRoleEnum
    permissions: list[WorkspaceUserPermissionSchema] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_permissions(self) -> Self:
        modules = [permission.module for permission in self.permissions]

        if len(modules) != len(set(modules)):
            msg = "A module can only have one permission."
            raise ValueError(msg)

        if self.role != WorkspaceRoleEnum.MIXED and self.permissions:
            msg = "Module permissions are only supported for MIXED members."
            raise ValueError(msg)

        return self


class WorkspaceUserUpdateRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    is_deleted: bool | None = None
    role: WorkspaceRoleEnum | None = None
    status: InvitationStatusEnum | None = None
    permissions: list[WorkspaceUserPermissionSchema] | None = None

    @model_validator(mode="after")
    def validate_permissions(self) -> Self:
        if self.role == WorkspaceRoleEnum.MIXED and self.permissions is None:
            msg = "Permissions must be provided when changing a member to MIXED."
            raise ValueError(msg)

        modules = [permission.module for permission in (self.permissions or [])]

        if len(modules) != len(set(modules)):
            msg = "A module can only have one permission."
            raise ValueError(msg)

        if self.role is not None and self.role != WorkspaceRoleEnum.MIXED and self.permissions:
            msg = "Module permissions are only supported for MIXED members."
            raise ValueError(msg)

        return self


class WorkspaceUserResponse(BaseModel):
    id: UUID | None = None
    name: str | None = None
    email: EmailStr
    role: WorkspaceRoleEnum
    status: InvitationStatusEnum
    permissions: list[WorkspaceUserPermissionSchema] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class UserUpdateRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=2, max_length=50)
    last_name: str | None = Field(default=None, min_length=2, max_length=50)
    email: EmailStr | None = None

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = value.strip()

        if len(value) < 2:
            raise NameTooShortError()

        if len(value) > 50:
            raise NameTooLongError()

        if not all(unicodedata.category(char).startswith("L") or char in " -'" or char == "\u2019" for char in value):
            raise InvalidNameError()

        if not any(unicodedata.category(char).startswith("L") for char in value):
            raise NameTooShortError()

        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    first_name: str | None
    last_name: str | None
