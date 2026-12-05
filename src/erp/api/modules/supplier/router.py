from fastapi import APIRouter, Depends

from erp.api.auth.permissions import require_module_access
from erp.api.pricing.dependencies import log_usage
from erp.api.workspace_user.enums import WorkspaceModuleEnum

from .views import router as supplier_router

router = APIRouter()
router.include_router(
    supplier_router,
    prefix="/{workspace_id}",
    tags=["Supplier"],
    dependencies=[Depends(require_module_access(WorkspaceModuleEnum.SUPPLIERS)), Depends(log_usage)],
)
