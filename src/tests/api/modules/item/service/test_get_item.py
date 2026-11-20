import uuid

import pytest

from erp.api.modules.item.exceptions import ItemNotFoundError
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_get_item_success(
    db_session,
    seed_workspace,
    active_item,
):
    """Fetches an active item by ID."""
    service = ItemService(db_session)

    item = await service.get_item(seed_workspace, active_item.id)

    assert item.id == active_item.id
    assert item.workspace_id == seed_workspace
    assert item.sku == active_item.sku


@pytest.mark.asyncio
async def test_get_item_not_found(
    db_session,
    seed_workspace,
):
    """Raises ItemNotFoundError for a missing item."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.get_item(seed_workspace, uuid.uuid4())


@pytest.mark.asyncio
async def test_get_item_tenant_isolation(
    db_session,
    alt_workspace,
    active_item,
):
    """An item cannot be retrieved from another workspace."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.get_item(alt_workspace, active_item.id)


@pytest.mark.asyncio
async def test_get_item_soft_deleted_not_found(
    db_session,
    seed_workspace,
    active_item,
):
    """Soft-deleted items are not returned by get_item."""
    service = ItemService(db_session)

    await service.delete_item(seed_workspace, active_item.id)

    with pytest.raises(ItemNotFoundError):
        await service.get_item(seed_workspace, active_item.id)
