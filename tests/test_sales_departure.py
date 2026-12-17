"""Preserve and reassign a commercial's portfolio, including linked records."""

from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, delete, event
from sqlalchemy.orm import Session

from epicevents import auth, cli, clients, contracts, events, monitoring, reads
from epicevents import session_store
from epicevents.employees import (
    bootstrap_manager,
    create_employee,
    delete_employee,
    update_employee,
)
from epicevents.models import AuthSession, Base, Client, Contract, Employee, Event
from epicevents.permissions import PermissionDenied


@pytest.fixture
def portfolio():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    password = "temporary-test-password"
    try:
        with Session(engine) as session, session.begin():
            manager = bootstrap_manager(
                session, "Manager", "manager@example.test", password
            )
            people = {"manager": manager}
            for name, department in (
                ("departing", "commercial"),
                ("replacement", "commercial"),
                ("support", "support"),
            ):
                people[name] = create_employee(
                    session,
                    manager,
                    name.title(),
                    f"{name}@example.test",
                    password,
                    department,
                )
            client = clients.create_client(
                session,
                people["departing"],
                name="Portfolio Client",
                email="client@example.test",
                phone="0102030405",
                company="Portfolio Company",
            )
            contract = contracts.create_contract(
                session,
                manager,
                client.id,
                total_amount=100,
                remaining_amount=50,
                is_signed=True,
            )
            start = datetime(2030, 1, 1, tzinfo=timezone.utc)
            booking = events.create_event(
                session,
                people["departing"],
                contract.id,
                name="Portfolio Event",
                starts_at=start,
                ends_at=start + timedelta(hours=2),
                location="Demo Hall",
                attendees=20,
            )
            events.update_event(
                session, manager, booking.id, support_id=people["support"].id
            )
            ids = {name: person.id for name, person in people.items()}
            ids.update(client=client.id, contract=contract.id, event=booking.id)
            tokens = {
                name: auth.login(session, person.email, password)
                for name, person in people.items()
            }
        yield engine, ids, tokens
    finally:
        engine.pool.dispose()


@pytest.mark.parametrize("direct_sql", [False, True])
def test_departure_preserves_portfolio_and_revokes_sessions(portfolio, direct_sql):
    engine, ids, tokens = portfolio
    with Session(engine) as session, session.begin():
        if direct_sql:
            # Exercise the database FK itself, not just SQLAlchemy relationships.
            session.execute(delete(Employee).where(Employee.id == ids["departing"]))
        else:
            delete_employee(
                session,
                session.get(Employee, ids["manager"]),
                session.get(Employee, ids["departing"]),
            )

    with Session(engine) as session:
        assert session.get(Employee, ids["departing"]) is None
        client = session.get(Client, ids["client"])
        contract = session.get(Contract, ids["contract"])
        booking = session.get(Event, ids["event"])
        assert client.sales_contact_id is None
        assert client.full_name == "Portfolio Client"
        assert contract.sales_contact_id is None
        assert contract.client_id == client.id
        assert contract.is_signed and contract.remaining_amount == 50
        assert booking.contract_id == contract.id
        assert booking.support_contact_id == ids["support"]
        assert session.get(AuthSession, auth.digest(tokens["departing"])) is None
        with pytest.raises(auth.AuthError):
            auth.authenticate(session, tokens["departing"])
        manager = auth.authenticate(session, tokens["manager"])
        assert reads.list_clients(session, manager, unassigned=True) == [client]


def test_department_change_frees_former_assignments(portfolio):
    engine, ids, _ = portfolio
    with Session(engine) as session, session.begin():
        manager = session.get(Employee, ids["manager"])
        departing = session.get(Employee, ids["departing"])
        update_employee(session, manager, departing, department="support")
        assert session.get(Client, ids["client"]).sales_contact_id is None
        assert session.get(Contract, ids["contract"]).sales_contact_id is None
        booking = session.get(Event, ids["event"])
        assert booking.support_contact_id == ids["support"]
        update_employee(
            session,
            manager,
            session.get(Employee, ids["support"]),
            department="commercial",
        )
        assert booking.support_contact_id is None
        assert departing.department.name == "support"


def test_reassignment_and_ownership(portfolio):
    engine, ids, _ = portfolio
    with Session(engine) as session, session.begin():
        manager = session.get(Employee, ids["manager"])
        departing = session.get(Employee, ids["departing"])
        replacement = session.get(Employee, ids["replacement"])
        support = session.get(Employee, ids["support"])
        client_id = ids["client"]
        contract_id = ids["contract"]

        for actor in (departing, replacement, support):
            with pytest.raises(PermissionDenied):
                clients.assign_client(
                    session, actor, client_id, sales_id=replacement.id
                )
            with pytest.raises(PermissionDenied):
                reads.list_clients(session, actor, unassigned=True)
        for invalid_id in (manager.id, support.id, 99999):
            with pytest.raises(clients.ClientError, match="Commercial collaborator"):
                clients.assign_client(session, manager, client_id, sales_id=invalid_id)
        with pytest.raises(clients.ClientError, match="Client not found"):
            clients.assign_client(session, manager, 99999, sales_id=replacement.id)

        # A transfer is also possible before the old commercial leaves.
        clients.assign_client(session, manager, client_id, sales_id=replacement.id)
        assert session.get(Contract, contract_id).sales_contact_id == replacement.id
        with pytest.raises(PermissionDenied):
            clients.update_client(session, departing, client_id, name="Forbidden")
        with pytest.raises(PermissionDenied):
            contracts.update_contract(session, departing, contract_id, is_signed=False)
        clients.update_client(session, replacement, client_id, phone="123456789")
        contracts.update_contract(session, replacement, contract_id, remaining_amount=0)
        assert reads.list_clients(session, manager, unassigned=True) == []


def test_cli_departure_and_reassignment(portfolio, monkeypatch):
    engine, ids, tokens = portfolio
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    monkeypatch.setattr(monitoring, "configure", lambda: None)
    monkeypatch.setattr(monitoring, "report_error", lambda operation: None)
    token = {"value": tokens["manager"]}
    monkeypatch.setattr(session_store, "read_token", lambda: token["value"])
    runner = CliRunner()

    def run(*args, input=None, denied=None):
        result = runner.invoke(
            cli.cli, [str(arg) for arg in args], input=input, terminal_width=160
        )
        if denied:
            assert result.exit_code != 0
            assert denied in result.output
        else:
            assert result.exit_code == 0, (result.output, result.exception)
        return result.output

    run("employee-delete", ids["departing"], input="y\n")
    for command in (
        ("client-list", "--unassigned"),
        ("client-show", ids["client"]),
        ("contract-list",),
        ("contract-show", ids["contract"]),
    ):
        assert "Unassigned" in run(*command)
    assert "Portfolio Event" in run("event-show", ids["event"])
    token["value"] = tokens["departing"]
    run("whoami", denied="Session invalid")
    token["value"] = tokens["replacement"]
    assert "Unassigned" in run("client-list")
    run("client-list", "--unassigned", denied="Permission denied")
    run(
        "client-assign",
        ids["client"],
        "--sales-id",
        ids["replacement"],
        denied="Permission denied",
    )
    run("client-update", ids["client"], "--phone", "123", denied="Permission denied")
    run(
        "contract-update",
        ids["contract"],
        "--remaining",
        "0",
        denied="Permission denied",
    )
    token["value"] = tokens["manager"]
    # Management can create another contract while the client is unassigned.
    with Session(engine) as session, session.begin():
        extra = contracts.create_contract(
            session,
            session.get(Employee, ids["manager"]),
            ids["client"],
            total_amount=200,
            remaining_amount=200,
        )
        assert extra.sales_contact_id is None
        extra_id = extra.id
    run("client-assign", ids["client"], "--sales-id", ids["replacement"])
    assert "No clients found" in run("client-list", "--unassigned")
    assert "Replacement" in run("client-show", ids["client"])
    assert "Replacement" in run("contract-show", ids["contract"])
    assert "Replacement" in run("contract-show", extra_id)
    token["value"] = tokens["replacement"]
    run("client-update", ids["client"], "--phone", "123")
    run("contract-update", ids["contract"], "--remaining", "0")
