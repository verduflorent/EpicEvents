"""Entry point for the Epic Events command-line application."""

import click
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from epicevents.employees import (
    DEPARTMENTS,
    EmployeeError,
    bootstrap_manager,
    create_employee,
    update_employee,
    delete_employee,
)
from epicevents.models import Employee
from epicevents.permissions import require_role, require_read, PermissionDenied
from contextlib import contextmanager
from epicevents import auth, clients, contracts, events, reads, session_store
from keyring.errors import KeyringError

from epicevents.database import check_connection, make_engine


@click.group()
def cli() -> None:
    """Epic Events CRM."""


@cli.command("db-check")
def db_check() -> None:
    """Verify access to the configured PostgreSQL database."""
    try:
        engine = make_engine()
        try:
            if check_connection(engine):
                click.echo("Database connection OK.")
            else:
                raise click.ClickException("Database check failed.")
        finally:
            engine.dispose()
    except (RuntimeError, SQLAlchemyError):
        # Do not print driver exceptions: they may contain connection details.
        raise click.ClickException(
            "Database unavailable. Check DATABASE_URL and PostgreSQL."
        ) from None


@cli.command("bootstrap-manager")
@click.option("--name", prompt="Manager name")
@click.option("--email", prompt="Manager email")
@click.password_option(confirmation_prompt=True)
def bootstrap_manager_command(name: str, email: str, password: str) -> None:
    """Initialize the first management account on a trusted local installation."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session:
                with session.begin():
                    bootstrap_manager(session, name, email, password)
        finally:
            engine.dispose()
    except EmployeeError as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, IntegrityError):
        raise click.ClickException(
            "Could not initialize account. Check database and account data."
        ) from None
    click.echo("Initial management account created.")


@cli.command("login")
@click.option("--email", prompt=True)
def login_command(email: str) -> None:
    """Authenticate and store a session in the OS credential vault."""
    password = click.prompt("Password", hide_input=True)
    try:
        engine = make_engine()
        try:
            with Session(engine) as session, session.begin():
                previous = session_store.read_token()
                token = auth.login(session, email, password)
                if previous:
                    auth.logout(session, previous)
            session_store.save_token(token)
        finally:
            engine.dispose()
    except auth.AuthError as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Login unavailable.") from None
    click.echo("Login successful.")


@cli.command("whoami")
def whoami_command() -> None:
    """Display the current authenticated employee."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session:
                employee = auth.authenticate(session, session_store.read_token())
                click.echo(f"{employee.full_name} ({employee.department.name})")
        finally:
            engine.dispose()
    except auth.AuthError as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Session unavailable.") from None


@cli.command("logout")
def logout_command() -> None:
    """Revoke the current session and remove its local token."""
    try:
        token = session_store.read_token()
        if token:
            engine = make_engine()
            try:
                with Session(engine) as session, session.begin():
                    auth.logout(session, token)
            finally:
                engine.dispose()
            session_store.clear_token()
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Logout unavailable.") from None
    click.echo("Logged out.")


@contextmanager
def management_session():
    """Resolve the actor from the current session, never from user input."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session, session.begin():
                actor = auth.authenticate(session, session_store.read_token())
                require_role(actor, "gestion")
                yield session, actor
        finally:
            engine.dispose()
    except (auth.AuthError, EmployeeError, PermissionDenied) as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Employee operation unavailable.") from None


def find_employee(session, employee_id):
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise EmployeeError("Employee not found.")
    return employee


@cli.command("employee-list")
def employee_list_command():
    """List collaborators (management only)."""
    with management_session() as (session, actor):
        for employee in session.scalars(select(Employee).order_by(Employee.id)):
            click.echo(
                f"{employee.id} | {employee.full_name} | "
                f"{employee.email} | {employee.department.name}"
            )


@cli.command("employee-create")
@click.option("--name", required=True)
@click.option("--email", required=True)
@click.option("--department", type=click.Choice(DEPARTMENTS), required=True)
def employee_create_command(name, email, department):
    """Create a collaborator (management only)."""
    with management_session() as (session, actor):
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        employee = create_employee(session, actor, name, email, password, department)
        employee_id = employee.id
    click.echo(f"Employee created: {employee_id}")


@cli.command("employee-update")
@click.argument("employee_id", type=int)
@click.option("--name")
@click.option("--email")
@click.option("--department", type=click.Choice(DEPARTMENTS))
def employee_update_command(employee_id, name, email, department):
    """Update a collaborator (management only)."""
    with management_session() as (session, actor):
        employee = find_employee(session, employee_id)
        if employee.id == actor.id and department not in (None, "gestion"):
            raise EmployeeError("Managers cannot demote their own account.")
        update_employee(
            session, actor, employee, name=name, email=email, department=department
        )
    click.echo("Employee updated.")


@cli.command("employee-delete")
@click.argument("employee_id", type=int)
def employee_delete_command(employee_id):
    """Delete a collaborator (management only)."""
    with management_session() as (session, actor):
        employee = find_employee(session, employee_id)
        click.confirm("Delete this employee?", abort=True)
        delete_employee(session, actor, employee)
    click.echo("Employee deleted.")


@contextmanager
def read_session():
    """Open an authenticated read-only application operation."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session:
                actor = auth.authenticate(session, session_store.read_token())
                require_read(actor)
                yield session, actor
        finally:
            engine.dispose()
    except (auth.AuthError, PermissionDenied) as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Read operation unavailable.") from None


@cli.command("client-list")
def client_list_command():
    """List all clients."""
    with read_session() as (session, actor):
        rows = reads.list_clients(session, actor)
        for client in rows:
            click.echo(
                f"{client.id} | {client.full_name} | {client.email} | "
                f"{client.phone} | {client.company_name} | "
                f"{client.created_at} | {client.updated_at} | "
                f"{client.sales_contact.full_name}"
            )
        if not rows:
            click.echo("No clients found.")


@cli.command("contract-list")
@click.option("--unsigned", is_flag=True)
@click.option("--unpaid", is_flag=True)
def contract_list_command(unsigned, unpaid):
    """List contracts; commercial users may filter unsigned or unpaid ones."""
    with read_session() as (session, actor):
        rows = reads.list_contracts(session, actor, unsigned=unsigned, unpaid=unpaid)
        for contract in rows:
            click.echo(
                f"{contract.id} | {contract.client.full_name} | "
                f"{contract.sales_contact.full_name} | {contract.total_amount} | "
                f"{contract.remaining_amount} | {contract.created_at} | "
                f"Signed: {contract.is_signed}"
            )
        if not rows:
            click.echo("No contracts found.")


@cli.command("event-list")
@click.option("--unassigned", is_flag=True)
@click.option("--assigned-to-me", is_flag=True)
def event_list_command(unassigned, assigned_to_me):
    """List events with role-specific assignment filters."""
    with read_session() as (session, actor):
        rows = reads.list_events(
            session, actor, unassigned=unassigned, assigned_to_me=assigned_to_me
        )
        for event in rows:
            client = event.contract.client
            support = event.support_contact
            click.echo(
                f"{event.id} | {event.name} | Contract: {event.contract_id} | "
                f"{client.full_name} | {client.email} | {client.phone} | "
                f"{event.starts_at} | {event.ends_at} | {event.location} | "
                f"{event.attendees} | {event.notes or ''} | "
                f"{support.full_name if support else 'Unassigned'}"
            )
        if not rows:
            click.echo("No events found.")


@contextmanager
def write_session():
    """Resolve the authenticated actor and commit successful writes."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session, session.begin():
                actor = auth.authenticate(session, session_store.read_token())
                yield session, actor
        finally:
            engine.dispose()
    except (
        auth.AuthError,
        PermissionDenied,
        clients.ClientError,
        contracts.ContractError,
        events.EventError,
    ) as error:
        raise click.ClickException(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        raise click.ClickException("Write operation unavailable.") from None


@cli.command("client-create")
@click.option("--name", required=True)
@click.option("--email", required=True)
@click.option("--phone", required=True)
@click.option("--company", required=True)
def client_create_command(name, email, phone, company):
    """Create a client assigned to the authenticated commercial."""
    with write_session() as (session, actor):
        client = clients.create_client(
            session, actor, name=name, email=email, phone=phone, company=company
        )
        client_id = client.id
    click.echo(f"Client created: {client_id}")


@cli.command("client-update")
@click.argument("client_id", type=int)
@click.option("--name")
@click.option("--email")
@click.option("--phone")
@click.option("--company")
def client_update_command(client_id, name, email, phone, company):
    """Update a client owned by the authenticated commercial."""
    with write_session() as (session, actor):
        clients.update_client(
            session,
            actor,
            client_id,
            name=name,
            email=email,
            phone=phone,
            company=company,
        )
    click.echo("Client updated.")


@cli.command("contract-create")
@click.argument("client_id", type=int)
@click.option("--total", required=True)
@click.option("--remaining", required=True)
@click.option("--signed/--unsigned", default=False)
def contract_create_command(client_id, total, remaining, signed):
    """Create a contract (management only)."""
    with write_session() as (session, actor):
        contract = contracts.create_contract(
            session,
            actor,
            client_id,
            total_amount=total,
            remaining_amount=remaining,
            is_signed=signed,
        )
        contract_id = contract.id
    click.echo(f"Contract created: {contract_id}")


@cli.command("contract-update")
@click.argument("contract_id", type=int)
@click.option("--total")
@click.option("--remaining")
@click.option("--signed/--unsigned", default=None)
def contract_update_command(contract_id, total, remaining, signed):
    """Update a contract (management or owning commercial)."""
    with write_session() as (session, actor):
        contracts.update_contract(
            session,
            actor,
            contract_id,
            total_amount=total,
            remaining_amount=remaining,
            is_signed=signed,
        )
    click.echo("Contract updated.")


@cli.command("event-create")
@click.argument("contract_id", type=int)
@click.option("--name", required=True)
@click.option("--start", type=click.DateTime(), required=True)
@click.option("--end", type=click.DateTime(), required=True)
@click.option("--location", required=True)
@click.option("--attendees", type=int, required=True)
@click.option("--notes")
def event_create_command(contract_id, name, start, end, location, attendees, notes):
    """Create an event for an owned, signed contract (commercial only)."""
    with write_session() as (session, actor):
        event = events.create_event(
            session,
            actor,
            contract_id,
            name=name,
            starts_at=start,
            ends_at=end,
            location=location,
            attendees=attendees,
            notes=notes,
        )
        event_id = event.id
    click.echo(f"Event created: {event_id}")


@cli.command("event-update")
@click.argument("event_id", type=int)
@click.option("--name")
@click.option("--start", type=click.DateTime())
@click.option("--end", type=click.DateTime())
@click.option("--location")
@click.option("--attendees", type=int)
@click.option("--notes")
@click.option("--support-id", type=int)
@click.option("--unassign", is_flag=True)
def event_update_command(
    event_id, name, start, end, location, attendees, notes, support_id, unassign
):
    """Update an event; only management can change its assignment."""
    with write_session() as (session, actor):
        events.update_event(
            session,
            actor,
            event_id,
            name=name,
            starts_at=start,
            ends_at=end,
            location=location,
            attendees=attendees,
            notes=notes,
            support_id=support_id,
            unassign=unassign,
        )
    click.echo("Event updated.")


if __name__ == "__main__":
    cli()
