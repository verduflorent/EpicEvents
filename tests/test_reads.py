"""Read filters and CLI permissions on isolated data."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from epicevents import auth, cli, reads, session_store
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import Base, Client, Contract, Event
from epicevents.permissions import PermissionDenied


@pytest.fixture
def data(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    password = "temporary-test-password"
    with Session(engine) as session, session.begin():
        manager = bootstrap_manager(session, "Manager", "admin@example.test", password)
        sales = create_employee(
            session, manager, "Sales", "sales@example.test", password, "commercial"
        )
        support = create_employee(
            session, manager, "Support", "support@example.test", password, "support"
        )
        client = Client(
            full_name="Demo Client",
            email="client@example.test",
            phone="0123456789",
            company_name="Demo Company",
            sales_contact=sales,
        )
        first = Contract(
            client=client,
            sales_contact=sales,
            total_amount=Decimal("100"),
            remaining_amount=Decimal("50"),
            is_signed=False,
        )
        second = Contract(
            client=client,
            sales_contact=sales,
            total_amount=Decimal("200"),
            remaining_amount=Decimal("0"),
            is_signed=True,
        )
        start = datetime.now(timezone.utc)
        for name, owner in (("Unassigned Demo", None), ("Assigned Demo", support)):
            session.add(
                Event(
                    name=name,
                    contract=second,
                    starts_at=start,
                    ends_at=start + timedelta(hours=2),
                    location="Demo Hall",
                    attendees=10,
                    support_contact=owner,
                )
            )
        session.add(first)
        session.flush()
        ids = [manager.id, sales.id, support.id]
        tokens = [
            auth.login(session, user.email, password)
            for user in (manager, sales, support)
        ]
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    yield engine, ids, tokens
    engine.pool.dispose()


def test_global_reads_for_all_roles(data):
    engine, _, tokens = data
    with Session(engine) as session:
        for token in tokens:
            actor = auth.authenticate(session, token)
            assert len(reads.list_clients(session, actor)) == 1
            assert len(reads.list_contracts(session, actor)) == 2
            assert len(reads.list_events(session, actor)) == 2


def test_filters_and_role_restrictions(data):
    engine, _, tokens = data
    with Session(engine) as session:
        manager, sales, support = [
            auth.authenticate(session, token) for token in tokens
        ]
        assert len(reads.list_contracts(session, sales, unsigned=True)) == 1
        assert len(reads.list_contracts(session, sales, unpaid=True)) == 1
        assert reads.list_events(session, manager, unassigned=True)[0].name == (
            "Unassigned Demo"
        )
        assert reads.list_events(session, support, assigned_to_me=True)[0].name == (
            "Assigned Demo"
        )
        with pytest.raises(PermissionDenied):
            reads.list_contracts(session, support, unpaid=True)
        with pytest.raises(PermissionDenied):
            reads.list_events(session, sales, unassigned=True)
        with pytest.raises(PermissionDenied):
            reads.list_events(session, manager, assigned_to_me=True)


def test_cli_read_commands(data, monkeypatch):
    _, _, tokens = data
    runner = CliRunner()
    monkeypatch.setattr(session_store, "read_token", lambda: None)
    for command in ("client-list", "contract-list", "event-list"):
        result = runner.invoke(cli.cli, [command])
        assert result.exit_code != 0
        assert "Login required" in result.output
    for token in tokens:
        monkeypatch.setattr(session_store, "read_token", lambda: token)
        for command in ("client-list", "contract-list", "event-list"):
            result = runner.invoke(cli.cli, [command])
            assert result.exit_code == 0, result.output
            assert "Demo Client" in result.output
    result = runner.invoke(cli.cli, ["contract-list", "--unpaid"])
    assert result.exit_code != 0
    assert "Permission denied" in result.output


def test_injection_like_email_is_not_executed(data):
    engine, _, _ = data
    with Session(engine) as session:
        with pytest.raises(auth.AuthError):
            auth.login(session, "' OR 1=1 --", "temporary-test-password")
