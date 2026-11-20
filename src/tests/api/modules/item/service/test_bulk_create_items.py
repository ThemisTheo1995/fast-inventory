import uuid
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi import UploadFile
from sqlalchemy import select

from erp.api.modules.item.models import Item
from erp.api.modules.item.service import ItemService


def make_csv_upload(content: str) -> UploadFile:
    """Creates an UploadFile from CSV content."""
    return UploadFile(
        filename="items.csv",
        file=BytesIO(content.encode("utf-8")),
    )


async def collect_import_results(
    service: ItemService,
    workspace_id,
    content: str,
) -> list[dict]:
    """Collects all streaming events from a bulk import."""
    file = make_csv_upload(content)

    return [
        result
        async for result in service.bulk_create_items(
            workspace_id=workspace_id,
            file=file,
        )
    ]


@pytest.mark.asyncio
async def test_bulk_create_items_success(
    db_session,
    seed_workspace,
):
    """Imports multiple items and generates barcode events."""
    service = ItemService(db_session)

    sku_one = f"BULK-{uuid.uuid4().hex[:8]}"
    sku_two = f"BULK-{uuid.uuid4().hex[:8]}"

    content = f"sku,title,base_price\n{sku_one},First Item,1000\n{sku_two},Second Item,2000\n"

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        results = await collect_import_results(
            service,
            seed_workspace,
            content,
        )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 2
    assert complete["skipped"] == 0
    assert complete["failed"] == 0
    assert complete["processed"] == 2

    expected_skus = {sku_one.upper(), sku_two.upper()}

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku.in_(expected_skus),
        )
    )

    items = result.scalars().all()

    assert len(items) == 2
    assert {item.sku for item in items} == expected_skus

    assert barcode_event.call_count == 2

    generated_barcodes = {call.args[0].barcode_id for call in barcode_event.call_args_list}

    assert generated_barcodes == {f"{seed_workspace}_{sku}" for sku in expected_skus}


@pytest.mark.asyncio
async def test_bulk_create_items_uppercases_skus(
    db_session,
    seed_workspace,
):
    """Lowercase SKUs are automatically converted to uppercase."""
    service = ItemService(db_session)

    sku = f"bulk-{uuid.uuid4().hex[:8]}"

    content = f"sku,title,base_price\n{sku},Lowercase SKU Item,1000\n"

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    assert results[-1]["created"] == 1

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku == sku.upper(),
        )
    )

    item = result.scalar_one()

    assert item.sku == sku.upper()


@pytest.mark.asyncio
async def test_bulk_create_items_defaults_base_price_to_zero(
    db_session,
    seed_workspace,
):
    """An omitted base_price defaults to zero."""
    service = ItemService(db_session)

    sku = f"FREE-{uuid.uuid4().hex[:8]}"

    content = f"sku,title\n{sku},Free Item\n"

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    assert results[-1]["created"] == 1

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku == sku.upper(),
        )
    )

    item = result.scalar_one()

    assert item.base_price == 0


@pytest.mark.asyncio
async def test_bulk_create_items_duplicate_sku_in_csv_fails_only_duplicate_row(
    db_session,
    seed_workspace,
):
    """The first occurrence of a SKU wins; subsequent occurrences fail."""
    service = ItemService(db_session)

    duplicate_sku = f"DUP-{uuid.uuid4().hex[:8]}"
    another_sku = f"VALID-{uuid.uuid4().hex[:8]}"

    content = (
        "sku,title,base_price\n"
        f"{duplicate_sku},First Item,1000\n"
        f"{duplicate_sku},Duplicate Item,2000\n"
        f"{another_sku},Another Valid Item,3000\n"
    )

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        results = await collect_import_results(
            service,
            seed_workspace,
            content,
        )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 2
    assert complete["skipped"] == 0
    assert complete["failed"] == 1
    assert complete["processed"] == 3

    batch_events = [result for result in results if result["type"] == "batch"]

    errors = [error for event in batch_events for error in event.get("errors", [])]

    assert len(errors) == 1
    assert errors[0]["row"] == 3

    assert barcode_event.call_count == 2

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku == duplicate_sku.upper(),
        )
    )

    item = result.scalar_one()

    assert item.title == "First Item"


@pytest.mark.asyncio
async def test_bulk_create_items_existing_sku_is_skipped(
    db_session,
    seed_workspace,
    active_item,
):
    """Existing SKUs are skipped without failing the import."""
    service = ItemService(db_session)

    new_sku = f"NEW-{uuid.uuid4().hex[:8]}"

    content = f"sku,title,base_price\n{active_item.sku},Duplicate Existing Item,1000\n{new_sku},New Item,2000\n"

    with patch("erp.api.modules.item.service.send_barcode_generation_event") as barcode_event:
        results = await collect_import_results(
            service,
            seed_workspace,
            content,
        )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 1
    assert complete["skipped"] == 1
    assert complete["failed"] == 0
    assert complete["processed"] == 2

    barcode_event.assert_called_once()

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku == active_item.sku,
        )
    )

    existing_item = result.scalar_one()

    assert existing_item.id == active_item.id
    assert existing_item.title != "Duplicate Existing Item"


@pytest.mark.asyncio
async def test_bulk_create_items_invalid_row_does_not_stop_import(
    db_session,
    seed_workspace,
):
    """Invalid rows are reported while valid rows continue importing."""
    service = ItemService(db_session)

    valid_sku = f"VALID-{uuid.uuid4().hex[:8]}"

    content = (
        "sku,title,base_price\n"
        f"{valid_sku},Valid Item,1000\n"
        f"INVALID-{uuid.uuid4().hex[:8]},,-100\n"
        f"VALID-{uuid.uuid4().hex[:8]},Another Valid Item,2000\n"
    )

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 2
    assert complete["skipped"] == 0
    assert complete["failed"] == 1
    assert complete["processed"] == 3

    batch_events = [result for result in results if result["type"] == "batch"]

    errors = [error for event in batch_events for error in event.get("errors", [])]

    assert len(errors) == 1
    assert errors[0]["row"] == 3


@pytest.mark.asyncio
async def test_bulk_create_items_unexpected_csv_columns_fail_only_row(
    db_session,
    seed_workspace,
):
    """Rows with more values than CSV headers are rejected."""
    service = ItemService(db_session)

    valid_sku = f"VALID-{uuid.uuid4().hex[:8]}"

    content = (
        f"sku,title,base_price\nBAD-{uuid.uuid4().hex[:8]},Malformed Item,1000,EXTRA\n{valid_sku},Valid Item,2000\n"
    )

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 1
    assert complete["failed"] == 1
    assert complete["processed"] == 2

    batch_events = [result for result in results if result["type"] == "batch"]

    errors = [error for event in batch_events for error in event.get("errors", [])]

    assert len(errors) == 1
    assert errors[0]["row"] == 2


@pytest.mark.asyncio
async def test_bulk_create_items_invalid_headers_returns_error(
    db_session,
    seed_workspace,
):
    """Rejects CSV files without the required headers."""
    service = ItemService(db_session)

    content = "product_name,price\nTest Item,1000\n"

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    assert len(results) == 1
    assert results[0]["type"] == "error"
    assert "Invalid CSV headers" in results[0]["message"]

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku == "TEST",
        )
    )

    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
@pytest.mark.usefixtures("seed_workspace")
async def test_bulk_create_items_same_sku_allowed_in_different_workspaces(
    db_session,
    alt_workspace,
    active_item,
):
    """The same SKU can be imported into a different workspace."""
    service = ItemService(db_session)

    content = f"sku,title,base_price\n{active_item.sku},Other Workspace Item,2000\n"

    results = await collect_import_results(
        service,
        alt_workspace,
        content,
    )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 1
    assert complete["skipped"] == 0
    assert complete["failed"] == 0

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == alt_workspace,
            Item.sku == active_item.sku,
        )
    )

    imported_item = result.scalar_one()

    assert imported_item.workspace_id == alt_workspace
    assert imported_item.sku == active_item.sku
    assert imported_item.id != active_item.id


@pytest.mark.asyncio
async def test_bulk_create_items_processes_multiple_batches(
    db_session,
    seed_workspace,
    monkeypatch,
):
    """Imports records in separate batches and reports cumulative totals."""
    monkeypatch.setattr(
        "erp.api.modules.item.service.BATCH_SIZE",
        2,
    )

    service = ItemService(db_session)

    sku_one = f"BATCH-{uuid.uuid4().hex[:8]}"
    sku_two = f"BATCH-{uuid.uuid4().hex[:8]}"
    sku_three = f"BATCH-{uuid.uuid4().hex[:8]}"

    content = (
        f"sku,title,base_price\n{sku_one},First Item,1000\n{sku_two},Second Item,2000\n{sku_three},Third Item,3000\n"
    )

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    batch_events = [result for result in results if result["type"] == "batch"]

    assert len(batch_events) == 2

    assert batch_events[0]["created"] == 2
    assert batch_events[0]["processed"] == 2

    assert batch_events[1]["created"] == 3
    assert batch_events[1]["processed"] == 3

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 3
    assert complete["skipped"] == 0
    assert complete["failed"] == 0
    assert complete["processed"] == 3


@pytest.mark.asyncio
async def test_bulk_create_items_maximum_rows_exceeded(
    db_session,
    seed_workspace,
    monkeypatch,
):
    """Stops processing when the maximum row limit is exceeded."""
    monkeypatch.setattr(
        "erp.api.modules.item.service.MAX_IMPORT_ROWS",
        2,
    )

    service = ItemService(db_session)

    sku_one = f"LIMIT-{uuid.uuid4().hex[:8]}"
    sku_two = f"LIMIT-{uuid.uuid4().hex[:8]}"
    sku_three = f"LIMIT-{uuid.uuid4().hex[:8]}"

    content = (
        f"sku,title,base_price\n{sku_one},First Item,1000\n{sku_two},Second Item,2000\n{sku_three},Third Item,3000\n"
    )

    results = await collect_import_results(
        service,
        seed_workspace,
        content,
    )

    complete = results[-1]

    assert complete["type"] == "complete"
    assert complete["created"] == 2
    assert complete["skipped"] == 0
    assert complete["failed"] == 1
    assert complete["processed"] == 3

    expected_skus = {
        sku_one.upper(),
        sku_two.upper(),
        sku_three.upper(),
    }

    result = await db_session.execute(
        select(Item).where(
            Item.workspace_id == seed_workspace,
            Item.sku.in_(expected_skus),
        )
    )

    items = result.scalars().all()
    imported_skus = {item.sku for item in items}

    assert len(items) == 2
    assert imported_skus == {sku_one.upper(), sku_two.upper()}
    assert sku_three.upper() not in imported_skus
