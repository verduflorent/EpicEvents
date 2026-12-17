"""End-to-end CLI workflow with isolated database and credential storage."""

from click.testing import CliRunner
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from epicevents import cli, monitoring, session_store
from epicevents.models import Base


def test_complete_cli_workflow(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    tokens = {}
    audits = []
    errors = []
    monkeypatch.setattr(monitoring, "configure", lambda: None)
    monkeypatch.setattr(monitoring, "audit", audits.append)
    monkeypatch.setattr(monitoring, "report_error", errors.append)
    monkeypatch.setattr(cli, "make_engine", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    monkeypatch.setattr(session_store, "read_token", lambda: tokens.get("token"))
    monkeypatch.setattr(
        session_store, "save_token", lambda token: tokens.update(token=token)
    )
    monkeypatch.setattr(session_store, "clear_token", tokens.clear)
    runner = CliRunner()
    password = "temporary-test-password"

    def run(*args, input=None, denied=None):
        result = runner.invoke(cli.cli, list(args), input=input, terminal_width=160)
        if denied:
            assert result.exit_code != 0
            assert denied in result.output
        else:
            assert result.exit_code == 0, result.output
        return result.output

    def login(email):
        output = run("login", "--email", email, input=password + "\n")
        assert email in output
        assert password not in output

    def created(output):
        return output.strip().split(": ")[-1]

    try:
        run(
            "bootstrap-manager",
            "--name",
            "Manager",
            "--email",
            "admin@example.test",
            input=password + "\n" + password + "\n",
        )
        login("admin@example.test")
        for name, role in (("Sales", "commercial"), ("Support", "support")):
            output = run(
                "employee-create",
                "--name",
                name,
                "--email",
                name.lower() + "@example.test",
                "--department",
                role,
                input=password + "\n" + password + "\n",
            )
            if role == "support":
                support_id = created(output)
        run("employee-update", support_id, "--name", "Support Updated")
        run("logout")
        login("sales@example.test")
        client_id = created(
            run(
                "client-create",
                "--name",
                "Demo Client",
                "--email",
                "client@example.test",
                "--phone",
                "0123456789",
                "--company",
                "Demo Company",
            )
        )
        run("client-update", client_id, "--phone", "0987654321")
        assert "0987654321" in run("client-show", client_id)
        run("logout")
        login("admin@example.test")
        contract_id = created(
            run("contract-create", client_id, "--total", "5000", "--remaining", "2500")
        )
        run("logout")
        login("sales@example.test")
        assert "Demo Client" in run("contract-list", "--unsigned")
        run("contract-update", contract_id, "--signed")
        # Repeating the signature must not emit a duplicate audit event.
        run("contract-update", contract_id, "--signed")
        assert "Signed" in run("contract-show", contract_id)
        event_id = created(
            run(
                "event-create",
                contract_id,
                "--name",
                "Demo Event",
                "--start",
                "2030-01-01T10:00:00",
                "--end",
                "2030-01-01T12:00:00",
                "--location",
                "Demo Hall",
                "--attendees",
                "20",
            )
        )
        run("logout")
        login("admin@example.test")
        assert "Demo Event" in run("event-list", "--unassigned")
        run("event-update", event_id, "--support-id", support_id)
        run("logout")
        login("support@example.test")
        assert "Demo Event" in run("event-list", "--assigned-to-me")
        run("event-update", event_id, "--notes", "Ready for launch")
        assert "Ready for launch" in run("event-show", event_id)
        run(
            "contract-update",
            contract_id,
            "--remaining",
            "0",
            denied="Permission denied",
        )
        run("logout")
        for command, identifier in (
            ("client-show", client_id),
            ("contract-show", contract_id),
            ("event-show", event_id),
        ):
            run(command, identifier, denied="Login required")
        login("support@example.test")
        for command in ("client-show", "contract-show", "event-show"):
            run(command, "99999", denied="not found")
        run("logout")
        assert audits == [
            "employee_created",
            "employee_created",
            "employee_updated",
            "contract_signed",
        ]
        assert errors == []
        with Session(engine) as session:
            assert not session.in_transaction()
    finally:
        engine.pool.dispose()
