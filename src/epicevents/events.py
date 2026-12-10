"""Event write operations and assignment permissions."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from epicevents.models import Contract, Employee, Event
from epicevents.permissions import require_owner, require_role


class EventError(ValueError):
    """Invalid event data."""


def validate_fields(name, starts_at, ends_at, location, attendees):
    name, location = name.strip(), location.strip()
    if not name or len(name) > 200 or not location or len(location) > 300:
        raise EventError("Invalid event name or location.")
    if not isinstance(starts_at, datetime) or not isinstance(ends_at, datetime):
        raise EventError("Invalid event dates.")
    starts_at = (
        starts_at.replace(tzinfo=timezone.utc)
        if starts_at.tzinfo is None
        else starts_at
    )
    ends_at = (
        ends_at.replace(tzinfo=timezone.utc) if ends_at.tzinfo is None else ends_at
    )
    if ends_at <= starts_at:
        raise EventError("Event end must follow its start.")
    if type(attendees) is not int or not 0 <= attendees <= 2147483647:
        raise EventError("Invalid attendee count.")
    return name, starts_at, ends_at, location, attendees


def create_event(
    session: Session,
    actor: Employee,
    contract_id: int,
    *,
    name,
    starts_at,
    ends_at,
    location,
    attendees,
    notes=None,
):
    require_role(actor, "commercial")
    contract = session.get(Contract, contract_id)
    if contract is None:
        raise EventError("Contract not found.")
    require_owner(actor, contract.client.sales_contact_id, "commercial")
    if not contract.is_signed:
        raise EventError("Contract must be signed.")
    name, starts_at, ends_at, location, attendees = validate_fields(
        name, starts_at, ends_at, location, attendees
    )
    event = Event(
        contract_id=contract.id,
        name=name,
        starts_at=starts_at,
        ends_at=ends_at,
        location=location,
        attendees=attendees,
        notes=notes,
    )
    session.add(event)
    session.flush()
    return event


def update_event(
    session: Session,
    actor: Employee,
    event_id: int,
    *,
    name=None,
    starts_at=None,
    ends_at=None,
    location=None,
    attendees=None,
    notes=None,
    support_id=None,
    unassign=False,
):
    require_role(actor, "gestion", "support")
    event = session.get(Event, event_id)
    if event is None:
        raise EventError("Event not found.")
    if actor.department.name == "support":
        require_owner(actor, event.support_contact_id, "support")
    if support_id is not None or unassign:
        require_role(actor, "gestion")
    if support_id is not None and unassign:
        raise EventError("Choose assignment or removal, not both.")
    if support_id is not None:
        support = session.get(Employee, support_id)
        if support is None or support.department.name != "support":
            raise EventError("Support collaborator required.")
    values = validate_fields(
        event.name if name is None else name,
        event.starts_at if starts_at is None else starts_at,
        event.ends_at if ends_at is None else ends_at,
        event.location if location is None else location,
        event.attendees if attendees is None else attendees,
    )
    event.name, event.starts_at, event.ends_at, event.location, event.attendees = values
    if notes is not None:
        event.notes = notes
    if support_id is not None or unassign:
        event.support_contact_id = support_id
    session.flush()
    return event
