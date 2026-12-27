"""Interactive menus use real CLI commands and an isolated credential store."""

from datetime import datetime, timezone

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from epicevents import auth, cli, clients, contracts, events, monitoring, session_store
from epicevents.employees import bootstrap_manager, create_employee, delete_employee
from epicevents.models import Base, Client, Contract, Employee, Event

PASSWORD = "temporary-test-password"


@pytest.fixture
def environment(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        manager = bootstrap_manager(session, "Manager", "admin@example.test", PASSWORD)
        ids = {"gestion": manager.id}
        for name, role in (
            ("Sales", "commercial"),
            ("Replacement", "commercial"),
            ("Support", "support"),
        ):
            employee = create_employee(
                session, manager, name, f"{name.lower()}@example.test", PASSWORD, role
            )
            ids[name.lower()] = employee.id

    tokens = {}
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    monkeypatch.setattr(monitoring, "configure", lambda: None)
    monkeypatch.setattr(monitoring, "audit", lambda operation: None)
    monkeypatch.setattr(monitoring, "report_error", lambda operation: None)
    monkeypatch.setattr(session_store, "read_token", lambda: tokens.get("token"))
    monkeypatch.setattr(
        session_store, "save_token", lambda token: tokens.update(token=token)
    )
    monkeypatch.setattr(session_store, "clear_token", tokens.clear)
    yield engine, tokens, ids
    engine.pool.dispose()


def run_menu(*answers):
    result = CliRunner().invoke(
        cli.cli,
        ["menu"],
        input="\n".join(str(answer) for answer in answers) + "\n",
        terminal_width=160,
    )
    assert result.exit_code == 0, (result.output, result.exception)
    assert PASSWORD not in result.output
    assert "Menu closed." in result.output
    return result.output


def login_as(engine, tokens, email):
    with Session(engine) as session, session.begin():
        tokens["token"] = auth.login(session, email, PASSWORD)


@pytest.mark.parametrize(
    "email, visible, hidden",
    [
        (
            "admin@example.test",
            ("Collaborators", "Assign or transfer a client", "Assign support"),
            ("Create client", "Create event", "My assigned events"),
        ),
        (
            "sales@example.test",
            ("Create client", "Create event", "Unsigned contracts"),
            ("Collaborators", "Create contract", "Assign support"),
        ),
        (
            "support@example.test",
            ("My assigned events", "Update event details", "Client details"),
            ("Collaborators", "Create client", "Update contract amounts"),
        ),
    ],
)
def test_role_specific_navigation(environment, email, visible, hidden):
    engine, tokens, _ = environment
    login_as(engine, tokens, email)
    output = run_menu(1, 0, 2, 0, 3, 0, 0)
    for label in visible:
        assert label in output
    for label in hidden:
        assert label not in output
    assert tokens["token"]  # Exiting the menu preserves the existing CLI session.


def test_full_menu_workflow(environment):
    engine, tokens, ids = environment
    steps = [
        # Commercial creates a client.
        (1, "sales@example.test", PASSWORD),
        (1, 3, "Demo Client", "client@example.test", "0102030405", "Demo Company"),
        (0, 4),
        # Management creates a signed contract for that client.
        (1, "admin@example.test", PASSWORD),
        (2, 3, 1, "1000", "500", "y"),
        (0, 5),
        # Commercial creates the event on their signed contract.
        (1, "sales@example.test", PASSWORD),
        (
            3,
            3,
            1,
            "Demo Event",
            "2030-01-01T10:00:00",
            "2030-01-01T12:00:00",
            "Demo Hall",
            20,
            "",
        ),
        (0, 4),
        # Management assigns the support collaborator.
        (1, "admin@example.test", PASSWORD),
        (3, 5, 1, ids["support"], 0, 5),
        # Support sees the assignment and edits only the notes.
        (1, "support@example.test", PASSWORD),
        (3, 4, 3, 1, "", "", "", "", "", "Ready for launch", 0, 0),
    ]
    output = run_menu(*(answer for step in steps for answer in step))
    assert "Client created: 1" in output
    assert "Contract created: 1" in output
    assert "Event created: 1" in output
    assert "Demo Event" in output
    assert "Error:" not in output
    with Session(engine) as session:
        client = session.scalar(select(Client))
        contract = session.scalar(select(Contract))
        booking = session.scalar(select(Event))
        assert client.sales_contact_id == ids["sales"]
        assert contract.client_id == client.id and contract.is_signed
        assert booking.contract_id == contract.id
        assert booking.support_contact_id == ids["support"]
        assert booking.notes == "Ready for launch"
        assert auth.authenticate(session, tokens["token"]).id == ids["support"]


def test_management_departure_and_reassignment(environment):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        manager = session.get(Employee, ids["gestion"])
        sales = session.get(Employee, ids["sales"])
        client = clients.create_client(
            session,
            sales,
            name="Portfolio",
            email="portfolio@example.test",
            phone="0102030405",
            company="Company",
        )
        contract = contracts.create_contract(
            session, manager, client.id, total_amount=100, remaining_amount=50
        )
        client_id, contract_id = client.id, contract.id
    login_as(engine, tokens, "admin@example.test")
    departure = (4, 4, ids["sales"], "n", 4, ids["sales"], "y", 0)
    assignment = (1, 3, 4, client_id, ids["replacement"], 0, 0)
    output = run_menu(*departure, *assignment)
    assert "Action cancelled." in output
    assert "Employee deleted." in output
    assert "Unassigned" in output
    assert "Client and contracts assigned." in output
    with Session(engine) as session:
        assert session.get(Employee, ids["sales"]) is None
        assert session.get(Client, client_id).sales_contact_id == ids["replacement"]
        assert session.get(Contract, contract_id).sales_contact_id == ids["replacement"]


def test_cancel_departure_preserves_employee_and_does_not_report_error(
    environment, monkeypatch
):
    engine, tokens, ids = environment
    reports = []
    monkeypatch.setattr(monitoring, "report_error", reports.append)
    login_as(engine, tokens, "admin@example.test")

    output = run_menu(4, 4, ids["sales"], "n", 0, 0)
    assert "Action cancelled." in output
    assert "Error:" not in output
    assert "Employee deleted." not in output
    assert reports == []

    with Session(engine) as session:
        assert session.get(Employee, ids["sales"]) is not None


def test_invalid_choice_and_failed_login_return_to_guest_menu(environment):
    _, tokens, _ = environment
    tokens["token"] = "expired-or-invalid-token"
    output = run_menu(9, 1, "admin@example.test", "wrong-password", 0)
    assert "Invalid credentials" in output
    assert "Collaborators" not in output
    assert "Choice" in output


def test_permissions_still_enforced_after_selecting_update(environment):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        owner = session.get(Employee, ids["replacement"])
        client = clients.create_client(
            session,
            owner,
            name="Other Client",
            email="other@example.test",
            phone="0102030405",
            company="Other Company",
        )
        client_id = client.id
    login_as(engine, tokens, "sales@example.test")
    output = run_menu(1, 4, "not-an-id", client_id, "Unauthorized", "", "", "", 0, 0)
    assert "Permission denied" in output
    assert "not a valid integer" in output
    with Session(engine) as session:
        assert session.get(Client, client_id).full_name == "Other Client"


def test_employee_forms_and_optional_input_validation(environment):
    engine, tokens, ids = environment
    login_as(engine, tokens, "admin@example.test")
    new_id = max(ids.values()) + 1
    create = (
        2,
        "New Collaborator",
        "new@example.test",
        "commercial",
        PASSWORD,
        PASSWORD,
    )
    update = (3, new_id, "Renamed Collaborator", "", "invalid-role", "support")
    no_change = (3, new_id, "", "", "")
    output = run_menu(4, *create, *update, *no_change, 0, 0)
    assert f"Employee created: {new_id}" in output
    assert "Employee updated." in output
    assert "Invalid value" in output
    assert "No changes requested." in output
    with Session(engine) as session:
        new_employee = session.get(Employee, new_id)
        assert new_employee.full_name == "Renamed Collaborator"
        assert new_employee.department.name == "support"


@pytest.mark.parametrize(
    "email, choices, expected",
    [
        (
            "admin@example.test",
            (1, 2, 4, 0, 2, 2, 3, 4, 5, 6, 0, 3, 2, 3, 5, 6, 0, 0),
            (3, 4, 4),
        ),
        (
            "sales@example.test",
            (1, 2, 4, 0, 2, 2, 3, 4, 5, 0, 3, 2, 3, 0, 0),
            (2, 5, 1),
        ),
        (
            "support@example.test",
            (1, 2, 0, 2, 2, 0, 3, 2, 3, 4, 0, 0),
            (1, 1, 3),
        ),
    ],
)
def test_empty_previews_return_to_menu_without_requesting_ids(
    environment, email, choices, expected
):
    engine, tokens, _ = environment
    login_as(engine, tokens, email)
    output = run_menu(*choices)
    for resource, count in zip(("clients", "contracts", "events"), expected):
        assert output.count(f"No {resource} found.") == count
    for prompt in ("Client ID:", "Contract ID:", "Event ID:", "Collaborator ID:"):
        assert prompt not in output
    assert "Error:" not in output
    with Session(engine) as session:
        for model in (Client, Contract, Event):
            assert session.scalar(select(model)) is None


def test_missing_assignment_candidates_do_not_prompt_for_ids(environment):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        manager = session.get(Employee, ids["gestion"])
        sales = session.get(Employee, ids["sales"])
        client = clients.create_client(
            session,
            sales,
            name="Portfolio",
            email="portfolio@example.test",
            phone="0102030405",
            company="Company",
        )
        contract = contracts.create_contract(
            session,
            manager,
            client.id,
            total_amount=100,
            remaining_amount=0,
            is_signed=True,
        )
        booking = events.create_event(
            session,
            sales,
            contract.id,
            name="Booking",
            starts_at=datetime(2030, 1, 1, 10, tzinfo=timezone.utc),
            ends_at=datetime(2030, 1, 1, 12, tzinfo=timezone.utc),
            location="Hall",
            attendees=10,
        )
        client_id, event_id = client.id, booking.id
        for key in ("sales", "replacement", "support"):
            delete_employee(session, manager, session.get(Employee, ids[key]))
    login_as(engine, tokens, "admin@example.test")
    output = run_menu(1, 4, 0, 3, 5, 0, 0)
    assert output.count("No collaborators found.") == 2
    for prompt in (
        "Client ID:",
        "New commercial ID:",
        "Event ID:",
        "Support collaborator ID:",
    ):
        assert prompt not in output
    assert "Error:" not in output
    with Session(engine) as session:
        assert session.get(Client, client_id).sales_contact_id is None
        assert session.get(Event, event_id).support_contact_id is None


def test_empty_lists_and_unknown_ids_are_simple_messages(environment):
    engine, tokens, _ = environment
    login_as(engine, tokens, "admin@example.test")
    runner = CliRunner()
    for resource in ("client", "contract", "event"):
        result = runner.invoke(cli.cli, [f"{resource}-list"])
        assert result.exit_code == 0
        assert result.output.strip() == f"No {resource}s found."
        result = runner.invoke(cli.cli, [f"{resource}-show", "999"])
        assert result.exit_code == 1
        assert result.output.strip() == f"Error: {resource.capitalize()} not found."
    result = runner.invoke(
        cli.cli, ["contract-create", "999", "--total", "100", "--remaining", "0"]
    )
    assert result.exit_code == 1
    assert result.output.strip() == "Error: Client not found."
    login_as(engine, tokens, "sales@example.test")
    result = runner.invoke(
        cli.cli,
        [
            "event-create",
            "999",
            "--name",
            "Booking",
            "--start",
            "2030-01-01T10:00:00",
            "--end",
            "2030-01-01T12:00:00",
            "--location",
            "Hall",
            "--attendees",
            "10",
        ],
    )
    assert result.exit_code == 1
    assert result.output.strip() == "Error: Contract not found."
    with Session(engine) as session:
        for model in (Client, Contract, Event):
            assert session.scalar(select(model)) is None
