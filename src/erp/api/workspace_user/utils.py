from erp.api.auth.exceptions import InsufficientPermissionsError
from erp.api.workspace_user.enums import WorkspaceRoleEnum
from erp.api.workspace_user.exceptions import (
    PrivilegeEscalationBlockedError,
    RankImmunityViolationError,
    SelfEvictionBlockedError,
    SelfModificationBlockedError,
)

ROLE_WEIGHTS = {
    WorkspaceRoleEnum.FULL_ADMIN.value: 3,
    WorkspaceRoleEnum.EDIT_ONLY.value: 2,
    WorkspaceRoleEnum.READ_ONLY.value: 1,
    WorkspaceRoleEnum.MIXED.value: 1,
}

DEFAULT_ROLE_WEIGHT = 1


def _role_value(role: object) -> str:
    """Return a normalised role value, supporting both enums and strings."""
    return str(getattr(role, "value", role)).strip().lower()


def _role_weight(role: object) -> int:
    """Return a role's rank, defaulting unknown roles to the lowest rank."""
    return ROLE_WEIGHTS.get(_role_value(role), DEFAULT_ROLE_WEIGHT)


def guard_member_management(actor_role: str) -> None:
    """Only FULL_ADMIN and EDIT_ONLY can manage workspace members."""
    if _role_value(actor_role) not in {
        WorkspaceRoleEnum.FULL_ADMIN.value,
        WorkspaceRoleEnum.EDIT_ONLY.value,
    }:
        raise InsufficientPermissionsError()


def guard_full_admin_action(actor_role: str) -> None:
    """Actions reserved exclusively for FULL_ADMIN."""
    if _role_value(actor_role) != WorkspaceRoleEnum.FULL_ADMIN.value:
        raise InsufficientPermissionsError()


def guard_against_self_action(
    actor_id: str,
    target_user_id: str,
    is_eviction: bool = False,
) -> None:
    """Prevent users from managing or deleting their own membership."""
    if str(actor_id) == str(target_user_id):
        if is_eviction:
            raise SelfEvictionBlockedError()

        raise SelfModificationBlockedError()


def guard_rank_immunity(
    actor_role: str,
    target_member_role: str,
) -> None:
    """Lower-tier roles cannot modify higher-tier members."""
    actor_weight = _role_weight(actor_role)
    target_weight = _role_weight(target_member_role)

    if target_weight > actor_weight:
        raise RankImmunityViolationError()


def guard_privilege_escalation(
    actor_role: str,
    requested_role: str,
) -> None:
    """Prevent assigning a role above the actor's own rank."""
    actor_weight = _role_weight(actor_role)
    requested_weight = _role_weight(requested_role)

    if requested_weight > actor_weight:
        raise PrivilegeEscalationBlockedError()
