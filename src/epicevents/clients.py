"""Client write operations."""

from sqlalchemy.orm import Session

from epicevents.models import Client, Employee
from epicevents.permissions import require_owner, require_role


class ClientError(ValueError):
    """Invalid client data."""


def validate_text(value: str, limit: int) -> str:
    value = value.strip()
    if not value or len(value) > limit:
        raise ClientError("Invalid client field.")
    return value


def validate_email(value: str) -> str:
    value = validate_text(value, 254).lower()
    if (
        value.count("@") != 1
        or not all(value.split("@"))
        or any(char.isspace() for char in value)
    ):
        raise ClientError("Invalid email.")
    return value


def create_client(
    session: Session,
    actor: Employee,
    *,
    name: str,
    email: str,
    phone: str,
    company: str,
) -> Client:
    require_role(actor, "commercial")
    client = Client(
        full_name=validate_text(name, 150),
        email=validate_email(email),
        phone=validate_text(phone, 40),
        company_name=validate_text(company, 150),
        sales_contact_id=actor.id,
    )
    session.add(client)
    session.flush()
    return client


def update_client(
    session: Session,
    actor: Employee,
    client_id: int,
    *,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company: str | None = None,
) -> Client:
    require_role(actor, "commercial")
    client = session.get(Client, client_id)
    if client is None:
        raise ClientError("Client not found.")
    require_owner(actor, client.sales_contact_id, "commercial")
    values = {}
    if name is not None:
        values["full_name"] = validate_text(name, 150)
    if email is not None:
        values["email"] = validate_email(email)
    if phone is not None:
        values["phone"] = validate_text(phone, 40)
    if company is not None:
        values["company_name"] = validate_text(company, 150)
    for field, value in values.items():
        setattr(client, field, value)
    session.flush()
    return client
