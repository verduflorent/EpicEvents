"""Verify safe error reporting across CLI entry points."""

from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from epicevents import cli, monitoring, session_store


@pytest.mark.parametrize(
    "args, user_input, operation, message",
    [
        (
            ["bootstrap-manager", "--name", "Manager", "--email", "a@example.test"],
            "temporary-password\ntemporary-password\n",
            "employee",
            "Could not initialize",
        ),
        (
            ["login", "--email", "a@example.test"],
            "temporary-password\n",
            "authentication",
            "Login unavailable",
        ),
        (["whoami"], None, "authentication", "Session unavailable"),
        (["logout"], None, "authentication", "Logout unavailable"),
        (["employee-list"], None, "employee", "Employee operation unavailable"),
        (["client-list"], None, "read", "Read operation unavailable"),
        (
            ["client-update", "1", "--name", "Test"],
            None,
            "write",
            "Write operation unavailable",
        ),
    ],
)
def test_technical_failure(monkeypatch, args, user_input, operation, message):
    report = Mock()
    audit = Mock()
    monkeypatch.setattr(monitoring, "configure", lambda: None)
    monkeypatch.setattr(monitoring, "report_error", report)
    monkeypatch.setattr(monitoring, "audit", audit)
    monkeypatch.setattr(session_store, "read_token", lambda: "test-token")
    monkeypatch.setattr(
        cli, "make_engine", Mock(side_effect=RuntimeError("private diagnostic"))
    )
    result = CliRunner().invoke(cli.cli, args, input=user_input)
    assert result.exit_code != 0
    assert message in result.output
    assert "private diagnostic" not in result.output
    report.assert_called_once_with(operation)
    audit.assert_not_called()
