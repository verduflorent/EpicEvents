"""Entry point for the Epic Events command-line application."""

import click
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from epicevents.employees import EmployeeError, bootstrap_manager
from epicevents import auth, session_store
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


if __name__ == "__main__":
    cli()
