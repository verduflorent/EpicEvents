"""Contract business rules and authenticated CLI writes."""

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from epicevents import auth, cli, clients, contracts, session_store
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import Base, Contract
from epicevents.permissions import PermissionDenied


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
        client_id = client.id
        tokens = [auth.login(session, user.email, password) for user in users]
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    yield engine, tokens, client_id
    engine.pool.dispose()


def test_contract_creation_and_ownership(environment):
    engine, tokens, client_id = environment
    with Session(engine) as session, session.begin():
        manager, sales, other, support = [
            auth.authenticate(session, token) for token in tokens
        ]
        for actor in (sales, other, support, None):
            with pytest.raises(PermissionDenied):
                contracts.create_contract(
                    session, actor, client_id, total_amount="100", remaining_amount="50"
                )
        contract = contracts.create_contract(
            session, manager, client_id, total_amount="100", remaining_amount="50"
        )
        assert contract.sales_contact_id == sales.id
        assert not contract.is_signed
        contracts.update_contract(session, sales, contract.id, is_signed=True)
        assert contract.is_signed
        contracts.update_contract(session, manager, contract.id, remaining_amount="0")
        assert contract.remaining_amount == 0
        for actor in (other, support, None):
            with pytest.raises(PermissionDenied):
                contracts.update_contract(session, actor, contract.id, is_signed=False)
        assert contract.is_signed


@pytest.mark.parametrize(
    "total,remaining",
    [
        ("-1", "0"),
        ("100", "-1"),
        ("100", "101"),
        ("NaN", "0"),
        ("Infinity", "0"),
        ("1.001", "0"),
        ("10000000000", "0"),
        ("bad", "0"),
    ],
)
def test_invalid_amounts(total, remaining):
    with pytest.raises(contracts.ContractError):
        contracts.validate_amounts(total, remaining)


def test_invalid_contract_update(environment):
    engine, tokens, client_id = environment
    with Session(engine) as session, session.begin():
        manager = auth.authenticate(session, tokens[0])
        with pytest.raises(contracts.ContractError):
            contracts.create_contract(
                session, manager, 99999, total_amount="100", remaining_amount="50"
            )
        contract = contracts.create_contract(
            session, manager, client_id, total_amount="100", remaining_amount="50"
        )
        with pytest.raises(contracts.ContractError):
            contracts.update_contract(session, manager, contract.id, total_amount="20")
        assert contract.total_amount == 100
        assert contract.remaining_amount == 50


def test_contract_cli(environment, monkeypatch):
    engine, tokens, client_id = environment
    runner = CliRunner()
    command = ["contract-create", str(client_id), "--total", "100", "--remaining", "50"]
    monkeypatch.setattr(session_store, "read_token", lambda: None)
    assert "Login required" in runner.invoke(cli.cli, command).output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[1])
    assert "Permission denied" in runner.invoke(cli.cli, command).output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[0])
    result = runner.invoke(cli.cli, command)
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        contract_id = str(session.scalar(select(Contract)).id)
    update = ["contract-update", contract_id, "--signed", "--remaining", "0"]
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[2])
    assert "Permission denied" in runner.invoke(cli.cli, update).output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[1])
    result = runner.invoke(cli.cli, update)
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        contract = session.get(Contract, int(contract_id))
        assert contract.is_signed
        assert contract.remaining_amount == 0
