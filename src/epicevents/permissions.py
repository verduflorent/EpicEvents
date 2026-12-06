"""Central role and ownership checks for authenticated employees."""

from epicevents.models import Employee


class PermissionDenied(ValueError):
    """The actor lacks the required permission."""


def require_role(actor: Employee | None, *roles: str) -> None:
    if actor is None or actor.department.name not in roles:
        raise PermissionDenied("Permission denied.")


def require_owner(actor: Employee | None, owner_id: int | None, role: str) -> None:
    require_role(actor, role)
    if actor is None or actor.id != owner_id:
        raise PermissionDenied("Permission denied.")


def require_read(actor: Employee | None) -> None:
    require_role(actor, "gestion", "commercial", "support")
