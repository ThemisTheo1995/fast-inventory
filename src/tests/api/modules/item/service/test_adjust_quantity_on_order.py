import uuid

import pytest
from sqlalchemy import select

from erp.api.modules.inventory.exceptions import InsufficientInventoryError
from erp.api.modules.item.exceptions import ItemNotFoundError
from erp.api.modules.item.models import Item
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_increases_quantity(
    db_session,
    seed_workspace,
    active_item,
):
    """Increases the item's global incoming quantity."""
    service = ItemService(db_session)

    await service.adjust_quantity_on_order(
        seed_workspace,
        active_item.id,
        10,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_on_order == 10


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_decreases_quantity(
    db_session,
    seed_workspace,
    active_item,
):
    """Decreases the item's global incoming quantity."""
    service = ItemService(db_session)

    await service.adjust_quantity_on_order(
        seed_workspace,
        active_item.id,
        10,
    )

    await service.adjust_quantity_on_order(
        seed_workspace,
        active_item.id,
        -4,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_on_order == 6


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_rejects_negative_result(
    db_session,
    seed_workspace,
    active_item,
):
    """Does not allow incoming quantity to become negative."""
    service = ItemService(db_session)

    with pytest.raises(InsufficientInventoryError):
        await service.adjust_quantity_on_order(
            seed_workspace,
            active_item.id,
            -1,
        )

    await db_session.refresh(active_item)
    assert active_item.quantity_on_order == 0


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_zero_delta(
    db_session,
    seed_workspace,
    active_item,
):
    """A zero adjustment does not change the quantity."""
    service = ItemService(db_session)

    await service.adjust_quantity_on_order(
        seed_workspace,
        active_item.id,
        0,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_on_order == 0


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_zero_delta_does_not_fetch_item(
    db_session,
    seed_workspace,
):
    """A zero adjustment returns without looking up the item."""
    service = ItemService(db_session)

    await service.adjust_quantity_on_order(
        seed_workspace,
        uuid.uuid4(),
        0,
    )


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_item_not_found(
    db_session,
    seed_workspace,
):
    """A nonzero adjustment for a missing item raises ItemNotFoundError."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.adjust_quantity_on_order(
            seed_workspace,
            uuid.uuid4(),
            5,
        )


@pytest.mark.asyncio
async def test_adjust_quantity_on_order_is_not_committed(
    db_session,
    seed_workspace,
    active_item,
):
    service = ItemService(db_session)
    item_id = active_item.id

    await service.adjust_quantity_on_order(
        seed_workspace,
        item_id,
        10,
    )

    quantity = await db_session.scalar(
        select(Item.quantity_on_order).where(
            Item.id == item_id,
            Item.workspace_id == seed_workspace,
        )
    )
    assert quantity == 10

    await db_session.rollback()

    quantity = await db_session.scalar(
        select(Item.quantity_on_order).where(
            Item.id == item_id,
            Item.workspace_id == seed_workspace,
        )
    )
    assert quantity == 0
