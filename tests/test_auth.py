"""Authentication and permission tests using isolated SQLite data."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from epicevents import auth
from epicevents.employees import bootstrap_manager, create_employee
from epicevents.models import AuthSession, Base
from epicevents.permissions import PermissionDenied, require_owner, require_read


@pytest.fixture
def accounts():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        manager = bootstrap_manager(
            session, "Manager", "manager@example.test", "secure-password"
        )
        sales = create_employee(
            session,
            manager,
            "Sales",
            "sales@example.test",
            "secure-password",
            "commercial",
        )
        yield session, manager, sales
    engine.dispose()


def test_login_stores_only_digest(accounts):
    session, manager, _ = accounts
    token = auth.login(session, manager.email, "secure-password")
    record = session.scalar(select(AuthSession))
    assert record.token_hash == auth.digest(token)
    assert record.token_hash != token
    assert auth.authenticate(session, token).id == manager.id


@pytest.mark.parametrize(
    "email,password",
    [
        ("missing@example.test", "secure-password"),
        ("manager@example.test", "wrong-password"),
    ],
)
def test_invalid_credentials(accounts, email, password):
    session, _, _ = accounts
    with pytest.raises(auth.AuthError, match="Invalid credentials"):
        auth.login(session, email, password)
    assert session.scalar(select(AuthSession)) is None


def test_anonymous_and_unknown_token(accounts):
    session, _, _ = accounts
    for token in (None, "unknown"):
        with pytest.raises(auth.AuthError):
            auth.authenticate(session, token)


def test_expired_session(accounts):
    session, manager, _ = accounts
    token = auth.login(session, manager.email, "secure-password")
    record = session.get(AuthSession, auth.digest(token))
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.flush()
    with pytest.raises(auth.AuthError):
        auth.authenticate(session, token)


def test_logout_revokes_token(accounts):
    session, manager, _ = accounts
    token = auth.login(session, manager.email, "secure-password")
    auth.logout(session, token)
    with pytest.raises(auth.AuthError):
        auth.authenticate(session, token)


def test_read_and_ownership_permissions(accounts):
    _, manager, sales = accounts
    require_read(manager)
    require_read(sales)
    require_owner(sales, sales.id, "commercial")
    with pytest.raises(PermissionDenied):
        require_read(None)
    with pytest.raises(PermissionDenied):
        require_owner(sales, manager.id, "commercial")
    with pytest.raises(PermissionDenied):
        require_owner(manager, manager.id, "commercial")
