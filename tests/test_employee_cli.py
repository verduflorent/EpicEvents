"""Exercise authenticated employee commands without real credentials."""

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from epicevents import cli, session_store
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import Base


@pytest.fixture
def environment(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    password = "temporary-test-password"
    with Session(engine) as session, session.begin():
        manager = bootstrap_manager(session, "Manager", "admin@example.test", password)
        sales = create_employee(
            session, manager, "Sales", "sales@example.test", password, "commercial"
        )
        sales_id = sales.id

    tokens = {}
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    monkeypatch.setattr(session_store, "read_token", lambda: tokens.get("token"))
    monkeypatch.setattr(
        session_store, "save_token", lambda token: tokens.update(token=token)
    )
    monkeypatch.setattr(session_store, "clear_token", tokens.clear)
    yield CliRunner(), password, sales_id
    engine.pool.dispose()


def test_management_cli_lifecycle(environment):
    runner, password, _ = environment
    result = runner.invoke(
        cli.cli, ["login", "--email", "admin@example.test"], input=password + "\n"
    )
    assert result.exit_code == 0, result.output
    result = runner.invoke(
        cli.cli,
        [
            "employee-create",
            "--name",
            "Support",
            "--email",
            "support@example.test",
            "--department",
            "support",
        ],
        input=password + "\n" + password + "\n",
    )
    assert result.exit_code == 0, result.output
    employee_id = result.output.strip().split("Employee created: ")[-1]
    result = runner.invoke(
        cli.cli, ["employee-update", employee_id, "--name", "Updated Support"]
    )
    assert result.exit_code == 0, result.output
    assert "Updated Support" in runner.invoke(cli.cli, ["employee-list"]).output
    result = runner.invoke(cli.cli, ["employee-delete", employee_id], input="y\n")
    assert result.exit_code == 0, result.output
    assert "Updated Support" not in runner.invoke(cli.cli, ["employee-list"]).output


def test_management_cli_denies_anonymous_and_sales(environment):
    runner, password, sales_id = environment
    commands = [
        ["employee-list"],
        [
            "employee-create",
            "--name",
            "Other",
            "--email",
            "other@example.test",
            "--department",
            "support",
        ],
        ["employee-update", str(sales_id), "--name", "Unauthorized"],
        ["employee-delete", str(sales_id)],
    ]
    for command in commands:
        result = runner.invoke(cli.cli, command)
        assert result.exit_code != 0
        assert "Login required" in result.output
    result = runner.invoke(
        cli.cli, ["login", "--email", "sales@example.test"], input=password + "\n"
    )
    assert result.exit_code == 0, result.output
    for command in commands:
        result = runner.invoke(cli.cli, command)
        assert result.exit_code != 0
        assert "Permission denied" in result.output
    assert runner.invoke(cli.cli, ["logout"]).exit_code == 0
    assert "Login required" in runner.invoke(cli.cli, ["whoami"]).output
