import uuid
from unittest.mock import patch

import pytest
from sqlalchemy import select

from erp.api.modules.inventory.models import Inventory
from erp.api.modules.item.exceptions import ItemExistsError
from erp.api.modules.item.schemas import ItemCreate
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_create_item_success_does_not_initialize_inventory(
    db_session,
    seed_workspace,
):
    """Creates an item without automatically creating bin inventory."""
    service = ItemService(db_session)

    data = ItemCreate(
        title="New Test Item",
        sku=f"NEW-{uuid.uuid4().hex[:8]}",
        base_price=1000,
    )

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        item = await service.create_item(seed_workspace, data)

    assert item is not None
    assert item.title == data.title
    assert item.sku == data.sku
    assert item.workspace_id == seed_workspace
    assert item.barcode_id == f"{seed_workspace}_{data.sku}"

    assert item.quantity_on_order == 0
    assert item.quantity_allocated == 0

    barcode_event.assert_called_once()

    result = await db_session.execute(
        select(Inventory).where(
            Inventory.workspace_id == seed_workspace,
            Inventory.item_id == item.id,
        )
    )

    assert result.scalars().all() == []


@pytest.mark.asyncio
async def test_create_item_defaults_base_price_to_zero(
    db_session,
    seed_workspace,
):
    """An omitted base price defaults to zero."""
    service = ItemService(db_session)

    data = ItemCreate(
        title="Free Item",
        sku=f"FREE-{uuid.uuid4().hex[:8]}",
    )

    item = await service.create_item(seed_workspace, data)

    assert item.base_price == 0


@pytest.mark.asyncio
async def test_create_item_generates_barcode(
    db_session,
    seed_workspace,
):
    """Barcode ID is generated from workspace ID and SKU."""
    service = ItemService(db_session)
    sku = f"BARCODE-{uuid.uuid4().hex[:8]}"

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        item = await service.create_item(
            seed_workspace,
            ItemCreate(
                title="Barcode Test Item",
                sku=sku,
                base_price=100,
            ),
        )

    expected_barcode = f"{seed_workspace}_{sku}"

    assert item.barcode_id == expected_barcode
    barcode_event.assert_called_once()

    event_payload = barcode_event.call_args.args[0]
    assert event_payload.barcode_id == expected_barcode
    assert event_payload.workspace_id == seed_workspace


@pytest.mark.asyncio
async def test_create_item_duplicate_sku_fails(
    db_session,
    seed_workspace,
    active_item,
):
    """Rejects a duplicate SKU within the same workspace."""
    service = ItemService(db_session)

    data = ItemCreate(
        title="Duplicate Item",
        sku=active_item.sku,
        base_price=100,
    )

    with pytest.raises(ItemExistsError):
        await service.create_item(seed_workspace, data)


@pytest.mark.asyncio
@pytest.mark.usefixtures("seed_workspace")
async def test_create_item_same_sku_allowed_in_different_workspaces(db_session, alt_workspace, active_item):
    """The same SKU can exist in different workspaces."""
    service = ItemService(db_session)

    item = await service.create_item(
        alt_workspace,
        ItemCreate(
            title="Other Workspace Item",
            sku=active_item.sku,
            base_price=200,
        ),
    )

    assert item.workspace_id == alt_workspace
    assert item.sku == active_item.sku
    assert item.id != active_item.id


@pytest.mark.asyncio
async def test_create_item_deleted_sku_still_reserved(
    db_session,
    seed_workspace,
    active_item,
):
    """A soft-deleted item's SKU remains reserved by the database constraint."""
    service = ItemService(db_session)

    await service.delete_item(seed_workspace, active_item.id)

    with pytest.raises(ItemExistsError):
        await service.create_item(
            seed_workspace,
            ItemCreate(
                title="Replacement Item",
                sku=active_item.sku,
                base_price=100,
            ),
        )
