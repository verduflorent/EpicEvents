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
            data_collection={
                "user_info": False,
                "http_bodies": [],
                "database_query_data": False,
                "stack_frame_variables": False,
                "frame_context_lines": 0,
            },
            default_integrations=False,
            traces_sample_rate=None,
            auto_session_tracking=False,
            send_client_reports=False,
            before_send=sanitize_event,
        )


def report_error(operation):
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("operation", operation)
        sentry_sdk.capture_exception()
    # CLI processes end quickly and automatic shutdown integration is disabled.
    sentry_sdk.get_client().flush(timeout=2.0)


def audit(operation):
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("operation", operation)
        sentry_sdk.capture_message("Epic Events operational event", level="info")
    sentry_sdk.get_client().flush(timeout=2.0)
