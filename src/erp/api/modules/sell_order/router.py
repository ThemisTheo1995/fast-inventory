from fastapi import APIRouter, Depends

from erp.api.auth.permissions import require_module_access
from erp.api.pricing.dependencies import log_usage
from erp.api.workspace_user.enums import WorkspaceModuleEnum

from .views import router as item_router

router = APIRouter()
router.include_router(
    item_router,
    prefix="/{workspace_id}",
    tags=["Sell-Order"],
    dependencies=[Depends(require_module_access(WorkspaceModuleEnum.SELL_ORDERS)), Depends(log_usage)],
)
