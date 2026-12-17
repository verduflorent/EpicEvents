"""Authenticated read operations and role-specific filters."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from epicevents.models import Client, Contract, Employee, Event
from epicevents.permissions import require_read, require_role


def list_clients(
    session: Session, actor: Employee, *, unassigned: bool = False
) -> list[Client]:
    require_read(actor)
    query = select(Client)
    if unassigned:
        require_role(actor, "gestion")
        query = query.where(Client.sales_contact_id.is_(None))
    return list(session.scalars(query.order_by(Client.id)))


def list_contracts(
    session: Session,
    actor: Employee,
    *,
    unsigned: bool = False,
    unpaid: bool = False,
) -> list[Contract]:
    require_read(actor)
    query = select(Contract)
    if unsigned or unpaid:
        require_role(actor, "commercial")
    if unsigned:
        query = query.where(Contract.is_signed.is_(False))
    if unpaid:
        query = query.where(Contract.remaining_amount > 0)
    return list(session.scalars(query.order_by(Contract.id)))


def list_events(
    session: Session,
    actor: Employee,
    *,
    unassigned: bool = False,
    assigned_to_me: bool = False,
) -> list[Event]:
    require_read(actor)
    query = select(Event)
    if unassigned:
        require_role(actor, "gestion")
        query = query.where(Event.support_contact_id.is_(None))
    if assigned_to_me:
        require_role(actor, "support")
        query = query.where(Event.support_contact_id == actor.id)
    return list(session.scalars(query.order_by(Event.id)))
