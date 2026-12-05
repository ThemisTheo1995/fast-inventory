import uuid

import pytest

from erp.api.modules.item.exceptions import ItemNotFoundError
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_delete_item_success(
    db_session,
    seed_workspace,
    active_item,
):
    """Soft-deletes an item."""
    service = ItemService(db_session)

    await service.delete_item(seed_workspace, active_item.id)

    await db_session.refresh(active_item)

    assert active_item.is_deleted is True

    with pytest.raises(ItemNotFoundError):
        await service.get_item(seed_workspace, active_item.id)


@pytest.mark.asyncio
async def test_delete_item_not_found(
    db_session,
    seed_workspace,
):
    """Deleting a nonexistent item raises ItemNotFoundError."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.delete_item(seed_workspace, uuid.uuid4())


@pytest.mark.asyncio
async def test_delete_item_tenant_isolation(
    db_session,
    alt_workspace,
    active_item,
):
    """A workspace cannot delete another workspace's item."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.delete_item(alt_workspace, active_item.id)

    await db_session.refresh(active_item)
    assert active_item.is_deleted is False
