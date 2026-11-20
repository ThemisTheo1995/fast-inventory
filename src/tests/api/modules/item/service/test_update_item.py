import uuid
from unittest.mock import patch

import pytest

from erp.api.modules.item.exceptions import ItemExistsError, ItemNotFoundError
from erp.api.modules.item.schemas import ItemCreate, ItemUpdate
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_update_item_metadata_success(
    db_session,
    seed_workspace,
    active_item,
):
    """Updates item metadata."""
    service = ItemService(db_session)

    updated = await service.update_item(
        workspace_id=seed_workspace,
        item_id=active_item.id,
        data=ItemUpdate(
            title="Updated Title",
            base_price=9999,
        ),
    )

    assert updated.title == "Updated Title"
    assert updated.base_price == 9999
    assert updated.sku == active_item.sku


@pytest.mark.asyncio
async def test_update_item_partial_update_preserves_other_fields(
    db_session,
    seed_workspace,
    active_item,
):
    """Updating only the title preserves SKU and base price."""
    service = ItemService(db_session)

    original_sku = active_item.sku
    original_price = active_item.base_price

    updated = await service.update_item(
        workspace_id=seed_workspace,
        item_id=active_item.id,
        data=ItemUpdate(title="Only Title Updated"),
    )

    assert updated.title == "Only Title Updated"
    assert updated.sku == original_sku
    assert updated.base_price == original_price


@pytest.mark.asyncio
async def test_update_item_duplicate_sku_fails(
    db_session,
    seed_workspace,
    active_item,
):
    """Rejects changing an item's SKU to one already used in the workspace."""
    service = ItemService(db_session)

    second_item = await service.create_item(
        seed_workspace,
        ItemCreate(
            title="Second Item",
            sku=f"SECOND-{uuid.uuid4().hex[:8]}",
            base_price=100,
        ),
    )

    with pytest.raises(ItemExistsError):
        await service.update_item(
            workspace_id=seed_workspace,
            item_id=second_item.id,
            data=ItemUpdate(sku=active_item.sku),
        )


@pytest.mark.asyncio
async def test_update_item_same_sku_allowed(
    db_session,
    seed_workspace,
    active_item,
):
    """Updating other fields without changing SKU is allowed."""
    service = ItemService(db_session)

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        updated = await service.update_item(
            workspace_id=seed_workspace,
            item_id=active_item.id,
            data=ItemUpdate(
                title="New Name",
                sku=active_item.sku,
            ),
        )

    assert updated.title == "New Name"
    assert updated.sku == active_item.sku
    barcode_event.assert_not_called()


@pytest.mark.asyncio
async def test_update_item_sku_regenerates_barcode(
    db_session,
    seed_workspace,
    active_item,
):
    """Changing an SKU generates a new barcode and dispatches the event."""
    service = ItemService(db_session)
    new_sku = f"UPDATED-{uuid.uuid4().hex[:8]}"

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        updated = await service.update_item(
            workspace_id=seed_workspace,
            item_id=active_item.id,
            data=ItemUpdate(sku=new_sku),
        )

    expected_barcode = f"{seed_workspace}_{new_sku}"

    assert updated.sku == new_sku
    assert updated.barcode_id == expected_barcode

    barcode_event.assert_called_once()
    event_payload = barcode_event.call_args.args[0]

    assert event_payload.barcode_id == expected_barcode
    assert event_payload.workspace_id == seed_workspace


@pytest.mark.asyncio
async def test_update_item_sku_can_match_another_workspace(
    db_session,
    seed_workspace,
    alt_workspace,
    active_item,
):
    """SKU uniqueness does not cross workspace boundaries."""
    service = ItemService(db_session)

    other_item = await service.create_item(
        alt_workspace,
        ItemCreate(
            title="Other Workspace Item",
            sku=f"OTHER-{uuid.uuid4().hex[:8]}",
            base_price=100,
        ),
    )

    updated = await service.update_item(
        workspace_id=seed_workspace,
        item_id=active_item.id,
        data=ItemUpdate(sku=other_item.sku),
    )

    assert updated.sku == other_item.sku


@pytest.mark.asyncio
async def test_update_item_not_found(
    db_session,
    seed_workspace,
):
    """Updating a nonexistent item raises ItemNotFoundError."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.update_item(
            workspace_id=seed_workspace,
            item_id=uuid.uuid4(),
            data=ItemUpdate(title="Missing"),
        )


@pytest.mark.asyncio
async def test_update_item_tenant_isolation(
    db_session,
    alt_workspace,
    active_item,
):
    """A workspace cannot update another workspace's item."""
    service = ItemService(db_session)

    with pytest.raises(ItemNotFoundError):
        await service.update_item(
            workspace_id=alt_workspace,
            item_id=active_item.id,
            data=ItemUpdate(title="Unauthorized Update"),
        )

    await db_session.refresh(active_item)
    assert active_item.title == "Active Test Item"


@pytest.mark.asyncio
async def test_update_soft_deleted_item_fails(
    db_session,
    seed_workspace,
    active_item,
):
    """A soft-deleted item cannot be updated without explicitly including is_deleted."""
    service = ItemService(db_session)

    await service.delete_item(seed_workspace, active_item.id)

    with pytest.raises(ItemNotFoundError):
        await service.update_item(
            workspace_id=seed_workspace,
            item_id=active_item.id,
            data=ItemUpdate(title="Should Not Update"),
        )


@pytest.mark.asyncio
async def test_update_item_can_restore_soft_deleted_item(
    db_session,
    seed_workspace,
    active_item,
):
    """Explicitly setting is_deleted=False restores a soft-deleted item."""
    service = ItemService(db_session)

    await service.delete_item(seed_workspace, active_item.id)

    updated = await service.update_item(
        workspace_id=seed_workspace,
        item_id=active_item.id,
        data=ItemUpdate(is_deleted=False),
    )

    assert updated.is_deleted is False
    assert updated.id == active_item.id
