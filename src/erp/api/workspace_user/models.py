import uuid

from sqlalchemy import Enum as SQLAlchemyEnum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from erp.api.base.models import BaseModel
from erp.api.workspace_user.enums import (
    InvitationStatusEnum,
    WorkspaceModuleEnum,
    WorkspacePermissionEnum,
    WorkspaceRoleEnum,
)


class WorkspaceUser(BaseModel):
    """
    Represents a tenant (workspace/user).
    """

    __tablename__ = "workspace_users"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String, default=WorkspaceRoleEnum.READ_ONLY.value, server_default="read_only", nullable=False
    )

    status: Mapped[str] = mapped_column(
        String, default=InvitationStatusEnum.PENDING.value, server_default="pending", nullable=False
    )

    __table_args__ = (UniqueConstraint("user_id", "workspace_id", name="uq_workspace_and_user"),)

    user: Mapped["User"] = relationship("User", back_populates="workspaces")
    workspace: Mapped["Workspace"] = relationship("Workspace", back_populates="workspace_users")
    permissions: Mapped[list["WorkspaceUserPermission"]] = relationship(
        "WorkspaceUserPermission",
        back_populates="workspace_user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    notes: Mapped[list["WorkspaceUserNote"]] = relationship("WorkspaceUserNote", back_populates="workspace_user")


class WorkspaceUserPermission(BaseModel):
    __tablename__ = "workspace_user_permissions"

    workspace_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    permission: Mapped[WorkspacePermissionEnum] = mapped_column(
        SQLAlchemyEnum(
            WorkspacePermissionEnum,
            native_enum=False,
            length=20,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=WorkspacePermissionEnum.NO_ACCESS,
        server_default=WorkspacePermissionEnum.NO_ACCESS.value,
        nullable=False,
    )

    module: Mapped[WorkspaceModuleEnum] = mapped_column(
        SQLAlchemyEnum(
            WorkspaceModuleEnum,
            native_enum=False,
            length=50,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )

    workspace_user: Mapped["WorkspaceUser"] = relationship(
        "WorkspaceUser",
        back_populates="permissions",
    )

    __table_args__ = (
        UniqueConstraint(
            "workspace_user_id",
            "module",
            name="uq_workspace_user_module_permission",
        ),
    )
