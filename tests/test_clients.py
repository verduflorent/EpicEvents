"""Client creation and update permissions."""

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from epicevents import auth, cli, clients, session_store
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import Base, Client
from epicevents.permissions import PermissionDenied


FIELDS = {
    "name": "Demo Client",
    "email": "client@example.test",
    "phone": "0123456789",
    "company": "Demo Company",
}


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
        tokens = [auth.login(session, user.email, password) for user in users]
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    yield engine, tokens
    engine.pool.dispose()


def test_client_owner_can_create_and_update(environment):
    engine, tokens = environment
    with Session(engine) as session, session.begin():
        actor = auth.authenticate(session, tokens[1])
        client = clients.create_client(session, actor, **FIELDS)
        assert client.sales_contact_id == actor.id
        clients.update_client(session, actor, client.id, name="Updated Client")
        assert client.full_name == "Updated Client"
        assert client.email == FIELDS["email"]


def test_client_permissions(environment):
    engine, tokens = environment
    with Session(engine) as session, session.begin():
        manager, sales, other, support = [
            auth.authenticate(session, token) for token in tokens
        ]
        client = clients.create_client(session, sales, **FIELDS)
        for actor in (manager, support, None):
            with pytest.raises(PermissionDenied):
                clients.create_client(session, actor, **FIELDS)
        for actor in (manager, other, support, None):
            with pytest.raises(PermissionDenied):
                clients.update_client(session, actor, client.id, name="Forbidden")
        assert client.full_name == FIELDS["name"]


def test_invalid_client_data(environment):
    engine, tokens = environment
    with Session(engine) as session, session.begin():
        actor = auth.authenticate(session, tokens[1])
        with pytest.raises(clients.ClientError):
            clients.create_client(session, actor, **dict(FIELDS, email="invalid"))
        with pytest.raises(clients.ClientError):
            clients.create_client(session, actor, **dict(FIELDS, name=" "))
        client = clients.create_client(session, actor, **FIELDS)
        with pytest.raises(clients.ClientError):
            clients.update_client(
                session, actor, client.id, name="Changed", email="bad"
            )
        assert client.full_name == FIELDS["name"]
        with pytest.raises(clients.ClientError):
            clients.update_client(session, actor, 99999, name="Missing")


def test_client_cli(environment, monkeypatch):
    engine, tokens = environment
    runner = CliRunner()
    command = [
        "client-create",
        "--name",
        FIELDS["name"],
        "--email",
        FIELDS["email"],
        "--phone",
        FIELDS["phone"],
        "--company",
        FIELDS["company"],
    ]
    monkeypatch.setattr(session_store, "read_token", lambda: None)
    assert "Login required" in runner.invoke(cli.cli, command).output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[1])
    result = runner.invoke(cli.cli, command)
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        client_id = str(session.scalar(select(Client)).id)
    update = ["client-update", client_id, "--name", "Updated Client"]
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[2])
    result = runner.invoke(cli.cli, update)
    assert result.exit_code != 0
    assert "Permission denied" in result.output
    monkeypatch.setattr(session_store, "read_token", lambda: tokens[1])
    result = runner.invoke(cli.cli, update)
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        assert session.get(Client, int(client_id)).full_name == "Updated Client"
