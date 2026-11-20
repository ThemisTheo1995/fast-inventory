import uuid

import pytest

from erp.api.modules.item.schemas import ItemCreate
from erp.api.modules.item.service import ItemService


@pytest.mark.asyncio
async def test_get_items_returns_workspace_items(
    db_session,
    seed_workspace,
    active_item,
):
    """Lists items belonging to the requested workspace."""
    service = ItemService(db_session)

    response = await service.get_items(seed_workspace)

    returned_ids = {item.id for item in response.items}

    assert active_item.id in returned_ids
    assert response.total >= 1
    assert response.page == 1
    assert response.limit == 20


@pytest.mark.asyncio
async def test_get_items_tenant_isolation(
    db_session,
    alt_workspace,
    active_item,
):
    """Items from another workspace are not included in the listing."""
    service = ItemService(db_session)

    response = await service.get_items(alt_workspace)

    returned_ids = {item.id for item in response.items}

    assert active_item.id not in returned_ids
    assert all(item.workspace_id == alt_workspace for item in response.items)


@pytest.mark.asyncio
async def test_get_items_pagination(
    db_session,
    seed_workspace,
):
    """Returns the correct number of records across pages."""
    service = ItemService(db_session)
    marker = uuid.uuid4().hex[:8]

    for index in range(5):
        await service.create_item(
            seed_workspace,
            ItemCreate(
                title=f"Pagination Item {marker} {index}",
                sku=f"PAGE-{marker}-{index}",
                base_price=100,
            ),
        )

    first_page = await service.get_items(
        workspace_id=seed_workspace,
        search=marker,
        page=1,
        limit=2,
    )

    second_page = await service.get_items(
        workspace_id=seed_workspace,
        search=marker,
        page=2,
        limit=2,
    )

    third_page = await service.get_items(
        workspace_id=seed_workspace,
        search=marker,
        page=3,
        limit=2,
    )

    assert first_page.total == 5
    assert second_page.total == 5
    assert third_page.total == 5

    assert len(first_page.items) == 2
    assert len(second_page.items) == 2
    assert len(third_page.items) == 1

    first_ids = {item.id for item in first_page.items}
    second_ids = {item.id for item in second_page.items}
    third_ids = {item.id for item in third_page.items}

    assert first_ids.isdisjoint(second_ids)
    assert first_ids.isdisjoint(third_ids)
    assert second_ids.isdisjoint(third_ids)


@pytest.mark.asyncio
async def test_get_items_search_by_title(
    db_session,
    seed_workspace,
):
    """Search matches item titles."""
    service = ItemService(db_session)
    marker = uuid.uuid4().hex[:8]

    await service.create_item(
        seed_workspace,
        ItemCreate(
            title=f"Searchable Product {marker}",
            sku=f"TITLE-{marker}",
            base_price=100,
        ),
    )

    response = await service.get_items(
        workspace_id=seed_workspace,
        search=marker,
    )

    assert response.total == 1
    assert response.items[0].title == f"Searchable Product {marker}"


@pytest.mark.asyncio
async def test_get_items_search_by_sku(
    db_session,
    seed_workspace,
):
    """Search matches item SKUs."""
    service = ItemService(db_session)
    sku = f"SEARCH-{uuid.uuid4().hex[:8]}"

    await service.create_item(
        seed_workspace,
        ItemCreate(
            title="Unrelated Product",
            sku=sku,
            base_price=100,
        ),
    )

    response = await service.get_items(
        workspace_id=seed_workspace,
        search=sku,
    )

    assert response.total == 1
    assert response.items[0].sku == sku


@pytest.mark.asyncio
async def test_get_items_search_matches_title_or_sku(
    db_session,
    seed_workspace,
):
    """Search matches either the title or SKU."""
    service = ItemService(db_session)
    marker = uuid.uuid4().hex[:8]

    await service.create_item(
        seed_workspace,
        ItemCreate(
            title=f"Title Match {marker}",
            sku=f"SKU-TITLE-{marker}",
            base_price=100,
        ),
    )

    await service.create_item(
        seed_workspace,
        ItemCreate(
            title=f"Different Product {marker}",
            sku=f"SKU-MATCH-{marker}",
            base_price=100,
        ),
    )

    response = await service.get_items(
        workspace_id=seed_workspace,
        search=marker,
    )

    assert response.total == 2


@pytest.mark.asyncio
async def test_get_items_search_no_matches(
    db_session,
    seed_workspace,
):
    """Returns an empty result when search finds no matching items."""
    service = ItemService(db_session)

    response = await service.get_items(
        workspace_id=seed_workspace,
        search=f"NO-MATCH-{uuid.uuid4().hex}",
    )

    assert response.total == 0
    assert response.items == []
