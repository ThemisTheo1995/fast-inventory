import uuid

import pytest
from sqlalchemy import select

from erp.api.modules.bin.models import Bin
from erp.api.modules.inventory.exceptions import InsufficientInventoryError
from erp.api.modules.inventory.models import Inventory
from erp.api.modules.item.exceptions import ItemNotFoundError
from erp.api.modules.item.models import Item
from erp.api.modules.item.service import ItemService

# ==============================================================================
# HELPERS
# ==============================================================================


async def create_bin_with_stock(
    db_session,
    workspace_id,
    item_id,
    quantity,
    *,
    is_deleted=False,
):
    """Creates a bin and an inventory balance for an item."""
    bin_record = Bin(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        code=f"TEST-{uuid.uuid4().hex[:8].upper()}",
        zone="Test Warehouse",
        is_deleted=False,
    )

    db_session.add(bin_record)
    await db_session.flush()

    inventory = Inventory(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        item_id=item_id,
        bin_id=bin_record.id,
        quantity_on_hand=quantity,
        is_deleted=is_deleted,
    )

    db_session.add(inventory)
    await db_session.commit()
    await db_session.refresh(inventory)

    return bin_record, inventory


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_success(
    db_session,
    seed_workspace,
    active_item,
):
    """Allocates stock when sufficient physical stock exists."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=20,
    )

    await service.adjust_quantity_allocated(
        seed_workspace,
        active_item.id,
        10,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_allocated == 10


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_across_multiple_bins(
    db_session,
    seed_workspace,
    active_item,
):
    """Available physical stock is summed across multiple bins."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=5,
    )

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=7,
    )

    await service.adjust_quantity_allocated(
        seed_workspace,
        active_item.id,
        12,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_allocated == 12


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_rejects_insufficient_stock(
    db_session,
    seed_workspace,
    active_item,
):
    """Rejects allocation exceeding total physical stock."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=5,
    )

    with pytest.raises(InsufficientInventoryError):
        await service.adjust_quantity_allocated(
            seed_workspace,
            active_item.id,
            6,
        )

    await db_session.refresh(active_item)
    assert active_item.quantity_allocated == 0


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_accounts_for_existing_allocations(
    db_session,
    seed_workspace,
    active_item,
):
    """Only unallocated physical stock can be newly allocated."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=10,
    )

    active_item.quantity_allocated = 7
    await db_session.commit()

    with pytest.raises(InsufficientInventoryError):
        await service.adjust_quantity_allocated(
            seed_workspace,
            active_item.id,
            4,
        )

    await db_session.refresh(active_item)
    assert active_item.quantity_allocated == 7


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_decreases_quantity(
    db_session,
    seed_workspace,
    active_item,
):
    """Decreases existing allocation."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=20,
    )

    active_item.quantity_allocated = 10
    await db_session.commit()

    await service.adjust_quantity_allocated(
        seed_workspace,
        active_item.id,
        -4,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_allocated == 6


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_rejects_negative_result(
    db_session,
    seed_workspace,
    active_item,
):
    """Does not allow allocated quantity to become negative."""
    service = ItemService(db_session)

    with pytest.raises(InsufficientInventoryError):
        await service.adjust_quantity_allocated(
            seed_workspace,
            active_item.id,
            -1,
        )

    await db_session.refresh(active_item)
    assert active_item.quantity_allocated == 0


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_zero_delta(
    db_session,
    seed_workspace,
    active_item,
):
    """A zero allocation adjustment does not change the quantity."""
    service = ItemService(db_session)

    await service.adjust_quantity_allocated(
        seed_workspace,
        active_item.id,
        0,
    )

    await db_session.refresh(active_item)

    assert active_item.quantity_allocated == 0


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_zero_delta_does_not_fetch_item(
    db_session,
    seed_workspace,
):
    """A zero allocation adjustment returns without looking up the item."""
    service = ItemService(db_session)

    await service.adjust_quantity_allocated(
        seed_workspace,
        uuid.uuid4(),
        0,
    )


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_item_not_found(
    db_session,
    seed_workspace,
):
    """A nonzero allocation adjustment for a missing item raises an error."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.adjust_quantity_allocated(
            seed_workspace,
            uuid.uuid4(),
            1,
        )


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_ignores_deleted_inventory(
    db_session,
    seed_workspace,
    active_item,
):
    """Soft-deleted inventory balances are not available for allocation."""
    service = ItemService(db_session)

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        active_item.id,
        quantity=100,
        is_deleted=True,
    )

    with pytest.raises(InsufficientInventoryError):
        await service.adjust_quantity_allocated(
            seed_workspace,
            active_item.id,
            1,
        )

    await db_session.refresh(active_item)
    assert active_item.quantity_allocated == 0


@pytest.mark.asyncio
async def test_adjust_quantity_allocated_is_not_committed(
    db_session,
    seed_workspace,
    active_item,
):
    service = ItemService(db_session)
    item_id = active_item.id

    await create_bin_with_stock(
        db_session,
        seed_workspace,
        item_id,
        quantity=20,
    )

    await service.adjust_quantity_allocated(
        seed_workspace,
        item_id,
        10,
    )

    quantity = await db_session.scalar(
        select(Item.quantity_allocated).where(
            Item.id == item_id,
            Item.workspace_id == seed_workspace,
        )
    )
    assert quantity == 10

    await db_session.rollback()

    quantity = await db_session.scalar(
        select(Item.quantity_allocated).where(
            Item.id == item_id,
            Item.workspace_id == seed_workspace,
        )
    )
    assert quantity == 0
