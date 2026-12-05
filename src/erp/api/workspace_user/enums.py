from enum import StrEnum


class WorkspaceRoleEnum(StrEnum):
    FULL_ADMIN = "full_admin"
    EDIT_ONLY = "edit_only"
    READ_ONLY = "read_only"
    MIXED = "mixed"

    @property
    def label(self) -> str:
        labels = {"full_admin": "Full Admin", "edit_only": "Edit Only", "read_only": "Read Only", "mixed": "Mixed"}
        return labels[self.value]


class InvitationStatusEnum(StrEnum):
    ACTIVE = "active"
    PENDING = "pending"

    @property
    def label(self) -> str:
        labels = {"active": "Active", "pending": "Pending"}
        return labels[self.value]


class WorkspacePermissionEnum(StrEnum):
    NO_ACCESS = "no_access"
    READ = "read"
    UPDATE = "update"


class WorkspaceModuleEnum(StrEnum):
    DASHBOARD = "dashboard"
    BINS = "bins"
    ITEMS = "items"
    INVENTORY = "inventory"
    PURCHASE_ORDERS = "purchase_orders"
    SELL_ORDERS = "sell_orders"
    CUSTOMERS = "customers"
    SUPPLIERS = "suppliers"
    SETTINGS = "settings"
