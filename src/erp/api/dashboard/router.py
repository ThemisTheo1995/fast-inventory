from fastapi import APIRouter, Depends

from erp.api.auth.permissions import require_module_access
from erp.api.pricing.dependencies import log_usage
from erp.api.workspace_user.enums import WorkspaceModuleEnum

from .views import router as dashboard_router

router = APIRouter()

router.include_router(
    dashboard_router,
    prefix="/{workspace_id}",
    tags=["Dashboard"],
    dependencies=[
        Depends(require_module_access(WorkspaceModuleEnum.DASHBOARD)),
        Depends(log_usage),
    ],
)
