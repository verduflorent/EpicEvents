"""Opt-in monitoring with an explicit event allowlist."""

import os

import sentry_sdk
from dotenv import load_dotenv


def sanitize_event(event, hint):
    """Keep only explicitly permitted diagnostic fields."""
    clean = {
        key: event[key]
        for key in ("event_id", "timestamp", "platform", "level")
        if key in event
    }
    tags = event.get("tags", {})
    operation = tags.get("operation")
    allowed = {
        "database",
        "authentication",
        "employee",
        "read",
        "write",
        "employee_created",
        "employee_updated",
        "contract_signed",
        "smoke_test",
    }
    if operation in allowed:
        clean["tags"] = {"operation": operation}
    if event.get("exception"):
        clean["message"] = "Unexpected application exception"
        clean["level"] = "error"
    else:
        clean["message"] = "Epic Events operational event"
    return clean


def configure():
    load_dotenv()
    dsn = os.getenv("SENTRY_DSN")
    if dsn:
        sentry_sdk.init(
            dsn=dsn,
            send_default_pii=False,
            default_integrations=False,
            traces_sample_rate=0.0,
            before_send=sanitize_event,
        )


def report_error(operation):
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("operation", operation)
        sentry_sdk.capture_exception()


def audit(operation):
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("operation", operation)
        sentry_sdk.capture_message("Epic Events operational event", level="info")
