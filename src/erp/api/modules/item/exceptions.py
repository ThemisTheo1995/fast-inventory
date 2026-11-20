from erp.core.exceptions import BaseAppError


class ItemNotFoundError(BaseAppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            detail="Item not found.",
        )


class ItemExistsError(BaseAppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            detail="Item with received SKU already exists.",
        )


class ItemBulkUploadUnexpectedNoColumnsError(BaseAppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=422,
            detail="Unexpected number of CSV columns.",
        )


class ItemBulkUploadDuplicateSKUError(BaseAppError):
    def __init__(self, sku: str) -> None:
        super().__init__(
            status_code=422,
            detail=f"Duplicate SKU in CSV: {sku}",
        )
