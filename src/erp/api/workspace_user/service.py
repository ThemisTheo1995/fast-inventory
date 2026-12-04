
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.auth.models import User
from erp.api.workspace.models import Workspace
from erp.api.workspace_user.enums import (
    InvitationStatusEnum,
    WorkspaceRoleEnum,
)
from erp.api.workspace_user.exceptions import (
    WorkspaceUserAlreadyInWorkspaceError,
    WorkspaceUserNotFoundError,
)
from erp.api.workspace_user.models import WorkspaceUser, WorkspaceUserPermission
from erp.api.workspace_user.schemas import (
    UserUpdateRequest,
    WorkspaceUserInviteRequest,
    WorkspaceUserPermissionSchema,
    WorkspaceUserResponse,
    WorkspaceUserUpdateRequest,
)
from erp.api.workspace_user.utils import (
    guard_against_self_action,
    guard_full_admin_action,
    guard_member_management,
    guard_privilege_escalation,
    guard_rank_immunity,
)
from erp.core.config import get_settings
from erp.services.emails.builder import build_invite_email
from erp.services.emails.factory import get_email_provider


class WorkspaceUserService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _get_active_workspace_user(
        self,
        workspace_id: UUID,
        workspace_user_id: UUID,
    ) -> WorkspaceUser:
        stmt = (
            select(WorkspaceUser)
            .options(
                selectinload(WorkspaceUser.user),
                selectinload(WorkspaceUser.permissions),
            )
            .where(
                WorkspaceUser.workspace_id == workspace_id,
                WorkspaceUser.id == workspace_user_id,
                WorkspaceUser.is_deleted.is_(False),
            )
            .with_for_update()
        )

        result = await self.db.execute(stmt)
        workspace_user = result.scalar_one_or_none()

        if not workspace_user:
            raise WorkspaceUserNotFoundError()

        return workspace_user

    @staticmethod
    async def _replace_permissions(
        db: AsyncSession,
        target: WorkspaceUser,
        permissions: list[WorkspaceUserPermissionSchema],
    ) -> None:
        """Replace the complete module permission configuration."""
        target.permissions.clear()

        await db.flush()

        target.permissions = [
            WorkspaceUserPermission(
                module=permission.module,
                permission=permission.permission,
            )
            for permission in permissions
        ]

    @staticmethod
    def _clear_permissions(target: WorkspaceUser) -> None:
        """Remove module overrides for non-MIXED roles."""
        target.permissions.clear()

    @staticmethod
    def _build_response(
        workspace_user: WorkspaceUser,
        user: User,
    ) -> WorkspaceUserResponse:
        full_name = (
            f"{user.first_name} {user.last_name}".strip()
            if user.first_name
            else None
        )

        return WorkspaceUserResponse(
            id=workspace_user.id,
            name=full_name,
            email=user.email,
            role=workspace_user.role,
            status=workspace_user.status,
            permissions=[
                WorkspaceUserPermissionSchema(
                    module=permission.module,
                    permission=permission.permission,
                )
                for permission in workspace_user.permissions
            ],
        )

    async def get_workspace_users(
        self,
        workspace_id: UUID,
    ) -> list[WorkspaceUserResponse]:
        stmt = (
            select(WorkspaceUser, User)
            .options(selectinload(WorkspaceUser.permissions))
            .join(User, WorkspaceUser.user_id == User.id)
            .where(
                WorkspaceUser.workspace_id == workspace_id,
                WorkspaceUser.is_deleted.is_(False),
                User.is_deleted.is_(False),
            )
            .order_by(WorkspaceUser.status.desc())
        )

        result = await self.db.execute(stmt)

        return [
            self._build_response(workspace_user, user)
            for workspace_user, user in result.all()
        ]

    async def get_workspace_user(
        self,
        workspace_id: UUID,
        workspace_user_id: UUID,
    ) -> WorkspaceUserResponse:
        stmt = (
            select(WorkspaceUser, User)
            .options(selectinload(WorkspaceUser.permissions))
            .join(User, WorkspaceUser.user_id == User.id)
            .where(
                WorkspaceUser.id == workspace_user_id,
                WorkspaceUser.workspace_id == workspace_id,
                WorkspaceUser.is_deleted.is_(False),
                User.is_deleted.is_(False),
            )
        )

        result = await self.db.execute(stmt)
        row = result.one_or_none()

        if not row:
            raise WorkspaceUserNotFoundError()

        workspace_user, user = row

        return self._build_response(workspace_user, user)

    async def invite_workspace_user(
        self,
        data: WorkspaceUserInviteRequest,
        actor: WorkspaceUser,
        background_tasks: BackgroundTasks | None = None,
    ) -> WorkspaceUserResponse:
        email = data.email

        guard_member_management(actor.role)
        guard_privilege_escalation(actor.role, data.role)

        # 1. Fetch Workspace and Inviter Details for Email Context
        workspace = await self.db.get(Workspace, actor.workspace_id)
        inviter_user = await self.db.get(User, actor.user_id)
        inviter_name = (
            f"{inviter_user.first_name} {inviter_user.last_name}".strip()
            or "An administrator"
        )

        # 2. Check / Create User
        is_existing_user = True
        user_stmt = select(User).where(User.email == email)
        user_result = await self.db.execute(user_stmt)
        user = user_result.scalar_one_or_none()

        if not user:
            user = User(
                email=email,
                hashed_password="",
                first_name="",
                last_name="",
                is_deleted=False,
            )
            self.db.add(user)
            await self.db.flush()
            is_existing_user = False

        # 3. Check / Create Workspace User
        ws_user_stmt = (
            select(WorkspaceUser)
            .options(selectinload(WorkspaceUser.permissions))
            .where(
                WorkspaceUser.workspace_id == actor.workspace_id,
                WorkspaceUser.user_id == user.id,
            )
        )
        ws_user_result = await self.db.execute(ws_user_stmt)
        workspace_user = ws_user_result.scalar_one_or_none()

        if workspace_user:
            if not workspace_user.is_deleted:
                raise WorkspaceUserAlreadyInWorkspaceError()

            # Reactivate the existing membership without changing its status.
            # In particular, a previously pending invitation must remain pending.
            workspace_user.is_deleted = False
            workspace_user.role = data.role.value
            target_ws_user = workspace_user
        else:
            # Only determine the initial status when creating a new membership.
            workspace_user_status = (
                InvitationStatusEnum.ACTIVE
                if is_existing_user
                else InvitationStatusEnum.PENDING
            )

            target_ws_user = WorkspaceUser(
                workspace_id=actor.workspace_id,
                user_id=user.id,
                role=data.role.value,
                status=workspace_user_status,
                is_deleted=False,
            )
            self.db.add(target_ws_user)

        if data.role == WorkspaceRoleEnum.MIXED:
            await self._replace_permissions(self.db, target_ws_user, data.permissions)
        else:
            self._clear_permissions(target_ws_user)

        await self.db.flush()

        target_workspace_user_id = target_ws_user.id

        await self.db.commit()

        result = await self.db.execute(
            select(WorkspaceUser, User)
            .options(selectinload(WorkspaceUser.permissions))
            .join(User, WorkspaceUser.user_id == User.id)
            .where(WorkspaceUser.id == target_workspace_user_id)
        )
        target_ws_user, user = result.one()

        if background_tasks:
            settings = get_settings()

            # 4. Generate Action URL
            action_url = (
                f"{settings.DOMAIN_URL}/auth/onboard?email={user.email}"
            )

            # 5. Build and Send Email
            invite_message = build_invite_email(
                recipient=user.email,
                workspace_name=(
                    workspace.name if workspace else "an Aegis workspace"
                ),
                inviter_name=inviter_name,
                action_url=action_url,
            )
            email_provider = get_email_provider()

            # Queue email task
            background_tasks.add_task(
                email_provider.send_email,
                invite_message,
            )

        return self._build_response(target_ws_user, user)

    async def update_workspace_user(
        self,
        data: WorkspaceUserUpdateRequest,
        target_id: UUID,
        actor: WorkspaceUser,
    ) -> WorkspaceUserResponse:
        guard_member_management(actor.role)

        target = await self._get_active_workspace_user(
            actor.workspace_id,
            target_id,
        )

        guard_rank_immunity(actor.role, target.role)

        permissions = data.permissions
        update_data = data.model_dump(exclude_unset=True, exclude={"permissions"})

        if update_data.get("is_deleted") is True:
            guard_against_self_action(
                actor.id,
                target.id,
                is_eviction=True,
            )
            guard_full_admin_action(actor.role)

        if "role" in update_data:
            guard_against_self_action(actor.id, target.id)
            guard_privilege_escalation(actor.role, update_data["role"])

        effective_role = update_data.get("role", target.role)

        if permissions is not None and effective_role != WorkspaceRoleEnum.MIXED:
            raise InsufficientPermissionsError()

        for key, value in update_data.items():
            if key == "role":
                value = value.value

            setattr(target, key, value)

        if effective_role != WorkspaceRoleEnum.MIXED:
            self._clear_permissions(target)
        elif permissions is not None:
            await self._replace_permissions(self.db, target, permissions)

        updated_workspace_user_id = target.id

        await self.db.commit()

        result = await self.db.execute(
            select(WorkspaceUser, User)
            .options(selectinload(WorkspaceUser.permissions))
            .join(User, WorkspaceUser.user_id == User.id)
            .where(
                WorkspaceUser.id == updated_workspace_user_id,
                WorkspaceUser.workspace_id == actor.workspace_id,
            )
        )

        updated_target, user = result.one()

        return self._build_response(updated_target, user)

    async def update_user(
        self,
        user: User,
        data: UserUpdateRequest,
    ) -> User:
        update_data = data.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(user, key, value)

        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)

        return user
