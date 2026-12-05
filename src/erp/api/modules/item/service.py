import csv
import io
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import UploadFile
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from erp.api.modules.inventory.exceptions import InsufficientInventoryError
from erp.api.modules.item.exceptions import (
    ItemBulkUploadDuplicateSKUError,
    ItemBulkUploadUnexpectedNoColumnsError,
    ItemExistsError,
    ItemNotFoundError,
)
from erp.api.modules.item.filters.item import ItemFilter
from erp.api.modules.item.models import Item
from erp.api.modules.item.schemas import ItemBarcode, ItemCreate, ItemPaginatedResponse, ItemUpdate
from erp.services.barcode.events import send_barcode_generation_event

BATCH_SIZE = 50
MAX_IMPORT_ROWS = 100_000


class ItemService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _generate_barcode_id(workspace_id: UUID, sku: str) -> str:
        """Constructs the unique barcode identifier."""
        return f"{workspace_id}_{sku}"

    async def _get_active_item(
        self,
        workspace_id: UUID,
        item_id: UUID,
        include_deleted: bool = False,
        lock_for_update: bool = False,
    ) -> Item:
        conditions = [Item.workspace_id == workspace_id, Item.id == item_id]

        if not include_deleted:
            conditions.append(Item.is_deleted.is_(False))

        stmt = (
            select(Item)
            .options(selectinload(Item.inventory_items))
            .where(*conditions)
            .execution_options(populate_existing=True)
        )

        if lock_for_update:
            stmt = stmt.with_for_update()

        result = await self.db.execute(stmt)
        item = result.scalar_one_or_none()

        if not item:
            raise ItemNotFoundError()

        return item

    async def _check_sku_unique(
        self,
        workspace_id: UUID,
        sku: str,
        exclude_item_id: UUID | None = None,
    ) -> None:
        stmt = select(Item).where(Item.workspace_id == workspace_id, Item.sku == sku)

        if exclude_item_id is not None:
            stmt = stmt.where(Item.id != exclude_item_id)

        result = await self.db.execute(stmt)

        if result.scalar_one_or_none():
            raise ItemExistsError()

    async def create_item(self, workspace_id: UUID, data: ItemCreate) -> Item:
        """Creates an item and generates its barcode_id (no bin inventory created until stock arrives)."""
        await self._check_sku_unique(workspace_id, data.sku)

        barcode_id = self._generate_barcode_id(workspace_id, data.sku)

        item = Item(
            workspace_id=workspace_id,
            barcode_id=barcode_id,
            **data.model_dump(),
        )

        self.db.add(item)
        await self.db.commit()
        await self.db.refresh(item)

        send_barcode_generation_event(
            ItemBarcode(
                barcode_id=item.barcode_id,
                workspace_id=workspace_id,
            )
        )

        return item

    async def bulk_create_items(
        self,
        workspace_id: UUID,
        file: UploadFile,
    ) -> AsyncIterator[dict]:
        """Validates and imports items from CSV in batches."""

        created = 0
        skipped = 0
        failed = 0
        processed = 0

        seen_skus: set[str] = set()
        batch: list[dict] = []
        row_errors: list[dict] = []

        text_file = io.TextIOWrapper(
            file.file,
            encoding="utf-8-sig",
            newline="",
        )

        try:
            reader = csv.DictReader(text_file)

            headers = reader.fieldnames or []
            headers = [header.strip() if header else "" for header in headers]

            allowed_columns = {"sku", "title", "base_price"}
            required_columns = {"sku", "title"}

            if (
                len(headers) != len(set(headers))
                or not required_columns.issubset(headers)
                or not set(headers).issubset(allowed_columns)
            ):
                yield {
                    "type": "error",
                    "message": ("Invalid CSV headers. Expected sku,title,base_price."),
                }
                return

            reader.fieldnames = headers

            rows_since_batch = 0

            for row_number, row in enumerate(reader, start=2):
                processed += 1
                rows_since_batch += 1

                if processed > MAX_IMPORT_ROWS:
                    row_errors.append(
                        {
                            "row": row_number,
                            "error": "Maximum import limit of 100,000 rows exceeded.",
                        }
                    )
                    failed += 1
                    break

                try:
                    # Reject malformed CSV rows.
                    if None in row:
                        raise ItemBulkUploadUnexpectedNoColumnsError()  # noqa: TRY301

                    # Normalise SKU before validation.
                    if row.get("sku"):
                        row["sku"] = row["sku"].strip().upper()

                    # Default empty prices to zero.
                    if row.get("base_price") in (None, ""):
                        row["base_price"] = 0
                    else:
                        row["base_price"] = row["base_price"].strip()

                    # Validate using your existing Pydantic schema.
                    data = ItemCreate.model_validate(row)

                    # First occurrence wins, including across batches.
                    if data.sku in seen_skus:
                        raise ItemBulkUploadDuplicateSKUError(data.sku)  # noqa: TRY301

                    seen_skus.add(data.sku)

                    batch.append(
                        {
                            "row": row_number,
                            "data": data,
                        }
                    )

                except (
                    ValidationError,
                    ValueError,
                    ItemBulkUploadDuplicateSKUError,
                    ItemBulkUploadUnexpectedNoColumnsError,
                ) as exc:
                    failed += 1

                    row_errors.append(
                        {
                            "row": row_number,
                            "error": str(exc),
                        }
                    )

                if rows_since_batch >= BATCH_SIZE:
                    result = await self._insert_item_batch(
                        workspace_id,
                        batch,
                    )

                    created += result["created"]
                    skipped += result["skipped"]

                    yield {
                        "type": "batch",
                        "created": created,
                        "skipped": skipped,
                        "failed": failed,
                        "processed": processed,
                        "errors": row_errors,
                    }

                    batch = []
                    row_errors = []
                    rows_since_batch = 0

            # Process remaining rows.
            if batch or row_errors:
                result = await self._insert_item_batch(
                    workspace_id,
                    batch,
                )

                created += result["created"]
                skipped += result["skipped"]

                yield {
                    "type": "batch",
                    "created": created,
                    "skipped": skipped,
                    "failed": failed,
                    "processed": processed,
                    "errors": row_errors,
                }

            yield {
                "type": "complete",
                "created": created,
                "skipped": skipped,
                "failed": failed,
                "processed": processed,
            }

        except (UnicodeDecodeError, csv.Error) as exc:
            yield {
                "type": "error",
                "message": f"Invalid CSV file: {exc}",
                "created": created,
                "skipped": skipped,
                "failed": failed,
                "processed": processed,
            }

        finally:
            # Prevent TextIOWrapper from closing UploadFile's file.
            text_file.detach()

    async def _insert_item_batch(
        self,
        workspace_id: UUID,
        batch: list[dict],
    ) -> dict:
        """Bulk inserts a batch using PostgreSQL conflict handling."""

        if not batch:
            return {
                "created": 0,
                "skipped": 0,
            }

        values = [
            {
                "workspace_id": workspace_id,
                "sku": entry["data"].sku,
                "title": entry["data"].title,
                "base_price": entry["data"].base_price,
                "barcode_id": self._generate_barcode_id(
                    workspace_id,
                    entry["data"].sku,
                ),
                "is_deleted": False,
                "quantity_on_order": 0,
                "quantity_allocated": 0,
            }
            for entry in batch
        ]

        stmt = (
            insert(Item)
            .values(values)
            .on_conflict_do_nothing(
                constraint="uix_workspace_sku",
            )
            .returning(Item.sku)
        )

        try:
            result = await self.db.execute(stmt)

            inserted_skus = result.scalars().all()

            await self.db.commit()

        except Exception:
            await self.db.rollback()
            raise

        # Publish barcode events only for successfully inserted items.
        for sku in inserted_skus:
            send_barcode_generation_event(
                ItemBarcode(
                    barcode_id=self._generate_barcode_id(
                        workspace_id,
                        sku,
                    ),
                    workspace_id=workspace_id,
                )
            )

        return {
            "created": len(inserted_skus),
            "skipped": len(batch) - len(inserted_skus),
        }

    async def get_items(
        self,
        workspace_id: UUID,
        filters: ItemFilter | None = None,
        search: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> ItemPaginatedResponse:
        """Fetches paginated items and the total count."""
        if filters is None:
            filters = ItemFilter()

        if filters.is_deleted is None:
            filters = filters.model_copy(update={"is_deleted": False})

        base_query = select(Item).where(
            Item.workspace_id == workspace_id,
        )

        if search:
            search_term = f"%{search}%"
            base_query = base_query.where(
                or_(
                    Item.title.ilike(search_term),
                    Item.sku.ilike(search_term),
                )
            )

        base_query = filters.apply(base_query, Item)

        count_query = select(func.count()).select_from(base_query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        skip = (page - 1) * limit
        items_query = (
            base_query.options(selectinload(Item.inventory_items))
            .order_by(
                Item.is_deleted.asc(),
                Item.created_at.desc(),
                Item.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )

        items_result = await self.db.execute(items_query)
        items = list(items_result.scalars().all())

        table_filters = await filters.build_ui_filters(self.db, workspace_id)

        return ItemPaginatedResponse(
            items=items,
            total=total,
            page=page,
            limit=limit,
            filters=table_filters,
        )

    async def get_item(self, workspace_id: UUID, item_id: UUID) -> Item:
        """Fetches a single active item."""
        return await self._get_active_item(workspace_id, item_id)

    async def update_item(self, workspace_id: UUID, item_id: UUID, data: ItemUpdate) -> Item:
        """Applies partial updates, validating uniqueness if the SKU changes."""
        update_data = data.model_dump(exclude_unset=True)
        include_deleted = "is_deleted" in update_data

        item = await self._get_active_item(workspace_id, item_id, include_deleted=include_deleted)

        sku_changed = "sku" in update_data and update_data["sku"] != item.sku

        if sku_changed:
            new_sku = update_data["sku"]
            await self._check_sku_unique(workspace_id, new_sku, exclude_item_id=item_id)
            update_data["barcode_id"] = self._generate_barcode_id(workspace_id, new_sku)

        for key, value in update_data.items():
            setattr(item, key, value)

        self.db.add(item)
        await self.db.commit()
        await self.db.refresh(item)

        if sku_changed and item.barcode_id:
            send_barcode_generation_event(
                ItemBarcode(
                    barcode_id=item.barcode_id,
                    workspace_id=workspace_id,
                )
            )

        return item

    async def delete_item(self, workspace_id: UUID, item_id: UUID) -> None:
        """Soft-deletes an item."""
        item = await self._get_active_item(workspace_id, item_id)
        item.soft_delete()
        await self.db.commit()

    async def adjust_quantity_on_order(self, workspace_id: UUID, item_id: UUID, delta: int) -> None:
        """Adjusts global incoming purchase order quantity for an item."""
        if delta == 0:
            return

        item = await self._get_active_item(workspace_id, item_id)
        if item.quantity_on_order + delta < 0:
            raise InsufficientInventoryError()

        item.quantity_on_order += delta
        await self.db.flush()

    async def adjust_quantity_allocated(self, workspace_id: UUID, item_id: UUID, delta: int) -> None:
        """Adjusts global sell order allocation for an item, verifying available physical stock across bins."""
        if delta == 0:
            return

        item = await self._get_active_item(workspace_id, item_id, lock_for_update=True)

        if item.quantity_allocated + delta < 0:
            raise InsufficientInventoryError()

        if delta > 0 and (item.total_quantity_on_hand - item.quantity_allocated) < delta:
            raise InsufficientInventoryError()

        item.quantity_allocated += delta
        await self.db.flush()
