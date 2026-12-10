"""Monitoring privacy and dispatch tests."""

from unittest.mock import Mock

from click.testing import CliRunner

from epicevents import cli, monitoring


def test_sanitize_exception():
    event = {
        "event_id": "abc",
        "exception": {"values": [{"value": "password=secret"}]},
        "user": {"email": "private@example.test"},
        "extra": {"token": "secret"},
        "request": {"url": "postgresql://secret"},
        "breadcrumbs": {"values": [{"message": "secret"}]},
        "tags": {"operation": "database", "email": "private@example.test"},
    }
    assert monitoring.sanitize_event(event, {}) == {
        "event_id": "abc",
        "tags": {"operation": "database"},
        "message": "Unexpected application exception",
        "level": "error",
    }


def test_sanitize_audit():
    assert monitoring.sanitize_event(
        {
            "level": "info",
            "message": "secret",
            "tags": {"operation": "employee_created"},
        },
        {},
    ) == {
        "level": "info",
        "tags": {"operation": "employee_created"},
        "message": "Epic Events operational event",
    }


def test_unknown_operation_removed():
    assert "tags" not in monitoring.sanitize_event(
        {"tags": {"operation": "private@example.test"}}, {}
    )


def test_configure_optional(monkeypatch):
    monkeypatch.setattr(monitoring, "load_dotenv", lambda: None)
    init = Mock()
    monkeypatch.setattr(monitoring.sentry_sdk, "init", init)
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monitoring.configure()
    init.assert_not_called()
    monkeypatch.setenv("SENTRY_DSN", "https://example.invalid/1")
    monitoring.configure()
    assert init.call_args.kwargs["before_send"] is monitoring.sanitize_event
    assert init.call_args.kwargs["send_default_pii"] is False


def test_dispatch(monkeypatch):
    error = Mock()
    message = Mock()
    monkeypatch.setattr(monitoring.sentry_sdk, "capture_exception", error)
    monkeypatch.setattr(monitoring.sentry_sdk, "capture_message", message)
    monitoring.audit("employee_created")
    message.assert_called_once_with("Epic Events operational event", level="info")
    try:
        raise RuntimeError("private diagnostic")
    except RuntimeError:
        monitoring.report_error("database")
    error.assert_called_once_with()


def test_cli_reports_technical_failure(monkeypatch):
    report = Mock()
    monkeypatch.setattr(monitoring, "configure", lambda: None)
    monkeypatch.setattr(monitoring, "report_error", report)

    def fail():
        raise RuntimeError("private diagnostic")

    monkeypatch.setattr(cli, "make_engine", fail)
    result = CliRunner().invoke(cli.cli, ["db-check"])
    assert result.exit_code != 0
    assert "private diagnostic" not in result.output
    report.assert_called_once_with("database")
