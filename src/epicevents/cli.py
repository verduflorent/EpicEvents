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
from epicevents.models import Client, Contract, Employee, Event
from epicevents.presentation import show_table, success, detail, TerminalError
from epicevents.permissions import require_role, require_read, PermissionDenied
from contextlib import contextmanager
from epicevents import auth, clients, contracts, events, reads, session_store
from keyring.errors import KeyringError

from epicevents.database import check_connection, make_engine
from epicevents import monitoring


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def cli() -> None:
    """Epic Events CRM.

    Use menu for interactive navigation, or login for standalone commands.

    Use COMMAND --help for options. Event dates without a timezone are UTC.
    Use logout when you finish.
    """
    monitoring.configure()


@cli.command("db-check")
def db_check() -> None:
    """Verify access to the configured PostgreSQL database."""
    try:
        engine = make_engine()
        try:
            if check_connection(engine):
                click.echo("Database connection OK.")
            else:
                raise TerminalError("Database check failed.")
        finally:
            engine.dispose()
    except (RuntimeError, SQLAlchemyError):
        monitoring.report_error("database")
        # Do not print driver exceptions: they may contain connection details.
        raise TerminalError(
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
        raise TerminalError(str(error)) from None
    except (RuntimeError, SQLAlchemyError, IntegrityError):
        monitoring.report_error("employee")
        raise TerminalError(
            "Could not initialize account. Check database and account data."
        ) from None
    success("Initial management account created.")


@cli.command("login")
@click.option("--email", prompt=True)
def login_command(email: str) -> None:
    """Authenticate and store a session in the OS credential vault."""
    password = click.prompt(f"Password for {email}", hide_input=True)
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
        raise TerminalError(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        monitoring.report_error("authentication")
        raise TerminalError("Login unavailable.") from None
    success("Login successful.")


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
        raise TerminalError(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        monitoring.report_error("authentication")
        raise TerminalError("Session unavailable.") from None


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
        monitoring.report_error("authentication")
        raise TerminalError("Logout unavailable.") from None
    success("Logged out.")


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
        raise TerminalError(str(error)) from None
    except click.Abort:
        # A cancelled prompt is not a technical failure.
        raise
    except (RuntimeError, SQLAlchemyError, KeyringError):
        monitoring.report_error("employee")
        raise TerminalError("Employee operation unavailable.") from None


def find_employee(session, employee_id):
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise EmployeeError("Employee not found.")
    return employee


@cli.command("employee-list")
@click.option("--department", type=click.Choice(DEPARTMENTS))
def employee_list_command(department):
    """List collaborators (management only)."""
    with management_session() as (session, actor):
        query = select(Employee)
        if department is not None:
            query = query.where(Employee.department.has(name=department))
        rows = list(session.scalars(query.order_by(Employee.id)))
        if not rows:
            click.echo("No collaborators found.")
            return False
        show_table(
            "Collaborators",
            ("ID", "Name", "Email", "Department"),
            ((e.id, e.full_name, e.email, e.department.name) for e in rows),
        )
        return True


@cli.command("employee-create")
@click.option("--name", required=True)
@click.option("--email", required=True)
@click.option("--department", type=click.Choice(DEPARTMENTS), required=True)
def employee_create_command(name, email, department):
    """Create a collaborator (management only)."""
    with management_session() as (session, actor):
        password = click.prompt(
            f"New password for {email}", hide_input=True, confirmation_prompt=True
        )
        employee = create_employee(session, actor, name, email, password, department)
        employee_id = employee.id
    monitoring.audit("employee_created")
    success(f"Employee created: {employee_id}")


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
    monitoring.audit("employee_updated")
    success("Employee updated.")


@cli.command("employee-delete")
@click.argument("employee_id", type=int)
def employee_delete_command(employee_id):
    """Delete a collaborator (management only)."""
    with management_session() as (session, actor):
        employee = find_employee(session, employee_id)
        click.confirm(
            f"Delete employee {employee.id} ({employee.full_name})? "
            "Their clients, contracts and events will be kept without this assignment.",
            abort=True,
        )
        delete_employee(session, actor, employee)
    success("Employee deleted.")


@contextmanager
def read_session(*, allow_anonymous=False):
    """Open a read-only operation; only the menu identity check allows guests."""
    try:
        engine = make_engine()
        try:
            with Session(engine) as session:
                try:
                    actor = auth.authenticate(session, session_store.read_token())
                except auth.AuthError:
                    if not allow_anonymous:
                        raise
                    actor = None
                if actor is not None:
                    require_read(actor)
                yield session, actor
        finally:
            engine.dispose()
    except (auth.AuthError, PermissionDenied) as error:
        raise TerminalError(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        monitoring.report_error("read")
        raise TerminalError("Read operation unavailable.") from None


@cli.command("client-list")
@click.option(
    "--unassigned", is_flag=True, help="Clients without a commercial (management only)."
)
def client_list_command(unassigned):
    """List all clients."""
    with read_session() as (session, actor):
        rows = reads.list_clients(session, actor, unassigned=unassigned)
        if not rows:
            click.echo("No clients found.")
            return False
        show_table(
            "Clients",
            ("ID", "Name", "Email", "Company", "Commercial"),
            (
                (
                    c.id,
                    c.full_name,
                    c.email,
                    c.company_name,
                    c.sales_contact.full_name if c.sales_contact else "Unassigned",
                )
                for c in rows
            ),
        )
        return True


@cli.command("contract-list")
@click.option("--unsigned", is_flag=True)
@click.option("--unpaid", is_flag=True)
def contract_list_command(unsigned, unpaid):
    """List contracts; commercial users may filter unsigned or unpaid ones."""
    with read_session() as (session, actor):
        rows = reads.list_contracts(session, actor, unsigned=unsigned, unpaid=unpaid)
        if not rows:
            click.echo("No contracts found.")
            return False
        show_table(
            "Contracts",
            ("ID", "Client", "Commercial", "Total", "Remaining", "Status"),
            (
                (
                    c.id,
                    c.client.full_name,
                    c.sales_contact.full_name if c.sales_contact else "Unassigned",
                    c.total_amount,
                    c.remaining_amount,
                    "Signed" if c.is_signed else "Unsigned",
                )
                for c in rows
            ),
        )
        return True


@cli.command("event-list")
@click.option("--unassigned", is_flag=True)
@click.option("--assigned-to-me", is_flag=True)
def event_list_command(unassigned, assigned_to_me):
    """List events with role-specific assignment filters."""
    with read_session() as (session, actor):
        rows = reads.list_events(
            session, actor, unassigned=unassigned, assigned_to_me=assigned_to_me
        )
        if not rows:
            click.echo("No events found.")
            return False
        show_table(
            "Events",
            ("ID", "Name", "Client", "Start", "Support"),
            (
                (
                    e.id,
                    e.name,
                    e.contract.client.full_name,
                    str(e.starts_at),
                    e.support_contact.full_name if e.support_contact else "Unassigned",
                )
                for e in rows
            ),
        )
        return True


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
        raise TerminalError(str(error)) from None
    except (RuntimeError, SQLAlchemyError, KeyringError):
        monitoring.report_error("write")
        raise TerminalError("Write operation unavailable.") from None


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
    success(f"Client created: {client_id}")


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
    success("Client updated.")


@cli.command("client-assign")
@click.argument("client_id", type=int)
@click.option("--sales-id", type=int, required=True)
def client_assign_command(client_id, sales_id):
    """Assign a client and their contracts to a commercial (management only)."""
    with write_session() as (session, actor):
        clients.assign_client(session, actor, client_id, sales_id=sales_id)
    success("Client and contracts assigned.")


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
    if signed:
        monitoring.audit("contract_signed")
    success(f"Contract created: {contract_id}")


@cli.command("contract-update")
@click.argument("contract_id", type=int)
@click.option("--total")
@click.option("--remaining")
@click.option("--signed/--unsigned", default=None)
def contract_update_command(contract_id, total, remaining, signed):
    """Update a contract (management or owning commercial)."""
    with write_session() as (session, actor):
        was_signed = False
        if signed is True:
            # Lock the row so concurrent signing requests cannot both log a signature.
            previous = session.get(Contract, contract_id, with_for_update=True)
            was_signed = previous is not None and previous.is_signed
        contracts.update_contract(
            session,
            actor,
            contract_id,
            total_amount=total,
            remaining_amount=remaining,
            is_signed=signed,
        )
    if signed is True and not was_signed:
        monitoring.audit("contract_signed")
    success("Contract updated.")


@cli.command("event-create")
@click.argument("contract_id", type=int)
@click.option("--name", required=True)
@click.option(
    "--start", type=click.DateTime(), required=True, help="Start date/time (UTC)."
)
@click.option(
    "--end", type=click.DateTime(), required=True, help="End date/time (UTC)."
)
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
    success(f"Event created: {event_id}")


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
    success("Event updated.")


@cli.command("client-show")
@click.argument("client_id", type=int)
def client_show_command(client_id):
    """Show complete client details."""
    with read_session() as (session, actor):
        c = session.get(Client, client_id)
        if c is None:
            raise TerminalError("Client not found.")
        detail(
            "Client details",
            (
                ("ID", c.id),
                ("Name", c.full_name),
                ("Email", c.email),
                ("Phone", c.phone),
                ("Company", c.company_name),
                ("Created", c.created_at),
                ("Last contact", c.updated_at),
                (
                    "Commercial",
                    c.sales_contact.full_name if c.sales_contact else "Unassigned",
                ),
            ),
        )


@cli.command("contract-show")
@click.argument("contract_id", type=int)
def contract_show_command(contract_id):
    """Show complete contract details."""
    with read_session() as (session, actor):
        c = session.get(Contract, contract_id)
        if c is None:
            raise TerminalError("Contract not found.")
        detail(
            "Contract details",
            (
                ("ID", c.id),
                ("Client ID", c.client_id),
                ("Client", c.client.full_name),
                (
                    "Commercial",
                    c.sales_contact.full_name if c.sales_contact else "Unassigned",
                ),
                ("Total", c.total_amount),
                ("Remaining", c.remaining_amount),
                ("Created", c.created_at),
                ("Status", "Signed" if c.is_signed else "Unsigned"),
            ),
        )


@cli.command("event-show")
@click.argument("event_id", type=int)
def event_show_command(event_id):
    """Show complete event details."""
    with read_session() as (session, actor):
        e = session.get(Event, event_id)
        if e is None:
            raise TerminalError("Event not found.")
        c = e.contract.client
        detail(
            "Event details",
            (
                ("ID", e.id),
                ("Name", e.name),
                ("Contract ID", e.contract_id),
                ("Client", c.full_name),
                ("Email", c.email),
                ("Phone", c.phone),
                ("Start", e.starts_at),
                ("End", e.ends_at),
                ("Location", e.location),
                ("Attendees", e.attendees),
                ("Notes", e.notes or ""),
                (
                    "Support",
                    e.support_contact.full_name if e.support_contact else "Unassigned",
                ),
            ),
        )


@cli.command("menu")
@click.pass_context
def menu_command(ctx):
    """Open the interactive CRM menu."""
    from epicevents.menu import run_menu

    def identity():
        with read_session(allow_anonymous=True) as (_session, actor):
            if actor is None:
                return None
            return actor.full_name, actor.department.name

    run_menu(ctx, identity)


if __name__ == "__main__":
    cli()
