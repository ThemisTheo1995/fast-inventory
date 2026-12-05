import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from erp.api.modules.item.filters.item import ItemFilter
from erp.api.modules.item.schemas import (
    ItemCreate,
    ItemPaginatedResponse,
    ItemResponse,
    ItemUpdate,
)
from erp.api.modules.item.service import ItemService
from erp.database.base import get_db

router = APIRouter()

MAX_CSV_SIZE = 20 * 1024 * 1024  # 20 MB


@router.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item(
    workspace_id: UUID,
    data: ItemCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ItemResponse:

    service = ItemService(db)
    return await service.create_item(workspace_id, data)


@router.post("/items/bulk-upload")
async def bulk_upload_items(
    workspace_id: UUID,
    file: Annotated[UploadFile, File()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    """Bulk imports items from a CSV file with streaming results."""

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only CSV files are supported.",
        )

    if file.size is not None and file.size > MAX_CSV_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="CSV file exceeds the 20 MB limit.",
        )

    service = ItemService(db)

    async def generate() -> AsyncIterator[str]:
        try:
            async for result in service.bulk_create_items(
                workspace_id=workspace_id,
                file=file,
            ):
                yield (
                    json.dumps(
                        result,
                        ensure_ascii=False,
                        default=str,
                    )
                    + "\n"
                )
        finally:
            await file.close()

    return StreamingResponse(
        generate(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Content-Type-Options": "nosniff",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/items", response_model=ItemPaginatedResponse)
async def get_items(
    workspace_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    filters: Annotated[ItemFilter, Depends()],
    search: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> ItemPaginatedResponse:

    service = ItemService(db)

    return await service.get_items(workspace_id, filters, search, page, limit)


@router.get("/items/{item_id}", response_model=ItemResponse)
async def get_item(
    workspace_id: UUID,
    item_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ItemResponse:

    service = ItemService(db)
    return await service.get_item(workspace_id, item_id)


@router.patch("/items/{item_id}", response_model=ItemResponse)
async def update_item(
    workspace_id: UUID,
    item_id: UUID,
    data: ItemUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ItemResponse:

    service = ItemService(db)
    return await service.update_item(workspace_id, item_id, data)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    workspace_id: UUID,
    item_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:

    service = ItemService(db)
    await service.delete_item(workspace_id, item_id)
