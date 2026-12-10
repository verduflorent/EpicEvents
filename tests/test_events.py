"""Event business rules and CLI integration."""

from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from epicevents import auth, cli, clients, contracts, events, session_store
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import Base, Event
from epicevents.permissions import PermissionDenied


START = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
FIELDS = dict(
    name="Demo Event",
    starts_at=START,
    ends_at=START + timedelta(hours=2),
    location="Hall",
    attendees=20,
)


@pytest.fixture
def environment(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    password = "temporary-test-password"
    with Session(engine) as session, session.begin():
        manager = bootstrap_manager(session, "Manager", "admin@example.test", password)
        users = [manager]
        for name, role in (
            ("Sales", "commercial"),
            ("Other", "commercial"),
            ("Support", "support"),
            ("OtherSupport", "support"),
        ):
            users.append(
                create_employee(
                    session,
                    manager,
                    name,
                    name.lower() + "@example.test",
                    password,
                    role,
                )
            )
        client = clients.create_client(
            session,
            users[1],
            name="Demo",
            email="demo@example.test",
            phone="0123456789",
            company="Demo",
        )
        ids = []
        for signed in (True, False):
            contract = contracts.create_contract(
                session,
                manager,
                client.id,
                total_amount="100",
                remaining_amount="50",
                is_signed=signed,
            )
            ids.append(contract.id)
        tokens = [auth.login(session, user.email, password) for user in users]
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    yield engine, tokens, ids
    engine.pool.dispose()


def test_event_creation_permissions(environment):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        manager, sales, other, support, _ = [
            auth.authenticate(session, token) for token in tokens
        ]
        for actor in (manager, other, support, None):
            with pytest.raises(PermissionDenied):
                events.create_event(session, actor, ids[0], **FIELDS)
        with pytest.raises(events.EventError):
            events.create_event(session, sales, ids[1], **FIELDS)
        with pytest.raises(events.EventError):
            events.create_event(session, sales, 99999, **FIELDS)
        event = events.create_event(session, sales, ids[0], **FIELDS)
        assert event.support_contact_id is None


def test_event_assignment_and_update(environment):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        manager, sales, other, support, other_support = [
            auth.authenticate(session, token) for token in tokens
        ]
        event = events.create_event(session, sales, ids[0], **FIELDS)
        with pytest.raises(PermissionDenied):
            events.update_event(session, support, event.id, notes="Forbidden")
        with pytest.raises(events.EventError):
            events.update_event(session, manager, event.id, support_id=sales.id)
        events.update_event(session, manager, event.id, support_id=support.id)
        assert event.support_contact_id == support.id
        events.update_event(session, support, event.id, notes="Ready")
        assert event.notes == "Ready"
        for actor in (sales, other, other_support, None):
            with pytest.raises(PermissionDenied):
                events.update_event(session, actor, event.id, notes="Forbidden")
        with pytest.raises(PermissionDenied):
            events.update_event(session, support, event.id, unassign=True)
        events.update_event(session, manager, event.id, unassign=True)
        assert event.support_contact_id is None


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"location": ""},
        {"attendees": -1},
        {"ends_at": START},
        {"attendees": 2147483648},
    ],
)
def test_invalid_event_fields(environment, changes):
    engine, tokens, ids = environment
    with Session(engine) as session, session.begin():
        sales = auth.authenticate(session, tokens[1])
        with pytest.raises(events.EventError):
            events.create_event(session, sales, ids[0], **dict(FIELDS, **changes))


def test_event_cli(environment, monkeypatch):
    engine, tokens, ids = environment
    runner = CliRunner()
    command = [
        "event-create",
        str(ids[0]),
        "--name",
        "Demo Event",
        "--start",
        "2030-01-01T10:00:00",
        "--end",
        "2030-01-01T12:00:00",
        "--location",
        "Hall",
        "--attendees",
        "20",
    ]
    monkeypatch.setattr(session_store, "read_token", lambda: None)
    assert "Login required" in runner.invoke(cli.cli, command).output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[1])
    result = runner.invoke(cli.cli, command)
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        event_id = str(session.scalar(select(Event)).id)
        support_id = str(auth.authenticate(session, tokens[3]).id)
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[0])
    result = runner.invoke(
        cli.cli, ["event-update", event_id, "--support-id", support_id]
    )
    assert result.exit_code == 0, result.output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[3])
    result = runner.invoke(cli.cli, ["event-update", event_id, "--notes", "Ready"])
    assert result.exit_code == 0, result.output
    result = runner.invoke(cli.cli, ["event-update", event_id, "--unassign"])
    assert result.exit_code != 0
    assert "Permission denied" in result.output
    with Session(engine) as session:
        assert session.get(Event, int(event_id)).notes == "Ready"
