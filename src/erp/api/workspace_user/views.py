from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from erp.api.auth.permissions import (
    require_member_management,
)
from erp.api.workspace_user.schemas import (
    UserResponse,
    UserUpdateRequest,
    WorkspaceUserInviteRequest,
    WorkspaceUserResponse,
    WorkspaceUserUpdateRequest,
)
from erp.api.workspace_user.service import WorkspaceUserService
from erp.database.base import get_db

router = APIRouter()


@router.get("/me")
async def me(request: Request) -> dict:
    workspace_user = request.state.workspace_user
    current_user = workspace_user.user

    permissions = [
        {
            "module": permission.module.value,
            "permission": permission.permission.value,
        }
        for permission in workspace_user.permissions
        if not permission.is_deleted
    ]

    return {
        "id": current_user.id,
        "workspace_user_id": workspace_user.id,
        "email": current_user.email,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "workspace_id": workspace_user.workspace_id,
        "role": workspace_user.role,
        "status": workspace_user.status,
        "permissions": permissions,
    }


@router.patch("/me", response_model=UserResponse)
async def update_me(
    request: Request, data: UserUpdateRequest, db: Annotated[AsyncSession, Depends(get_db)]
) -> UserResponse:
    workspace_user = request.state.workspace_user
    current_user = workspace_user.user

    updated_user = await WorkspaceUserService(db).update_user(
        current_user,
        data,
    )
    return UserResponse.model_validate(updated_user)


@router.get("/workspace-users", response_model=list[WorkspaceUserResponse])
async def get_workspace_users(
    workspace_id: UUID, db: Annotated[AsyncSession, Depends(get_db)]
) -> list[WorkspaceUserResponse]:
    service = WorkspaceUserService(db)
    return await service.get_workspace_users(workspace_id)


@router.get("/workspace-users/{workspace_user_id}", response_model=WorkspaceUserResponse)
async def get_workspace_user(
    workspace_id: UUID, workspace_user_id: UUID, db: Annotated[AsyncSession, Depends(get_db)]
) -> WorkspaceUserResponse:

    print(
        await WorkspaceUserService(db).get_workspace_user(
            workspace_id=workspace_id,
            workspace_user_id=workspace_user_id,
        )
    )

    return await WorkspaceUserService(db).get_workspace_user(
        workspace_id=workspace_id,
        workspace_user_id=workspace_user_id,
    )


@router.post(
    "/workspace-users/invite",
    response_model=WorkspaceUserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_workspace_user(
    request: Request,
    data: WorkspaceUserInviteRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[None, Depends(require_member_management)],
) -> WorkspaceUserResponse:

    workspace_user = request.state.workspace_user

    service = WorkspaceUserService(db)

    return await service.invite_workspace_user(data, actor=workspace_user, background_tasks=background_tasks)


@router.patch(
    "/workspace-users/{workspace_user_id}",
    response_model=WorkspaceUserResponse,
    status_code=status.HTTP_200_OK,
)
async def update_workspace_user(
    request: Request,
    workspace_user_id: UUID,
    data: WorkspaceUserUpdateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[None, Depends(require_member_management)],
) -> WorkspaceUserResponse:

    workspace_user = request.state.workspace_user

    service = WorkspaceUserService(db)

    return await service.update_workspace_user(data=data, target_id=workspace_user_id, actor=workspace_user)
