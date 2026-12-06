"""Persistent authentication with expiring, hashed session tokens."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from epicevents.employees import verify_password
from epicevents.models import AuthSession, Employee


class AuthError(ValueError):
    """Authentication required or credentials rejected."""


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(session: Session, email: str, password: str) -> str:
    employee = session.scalar(
        select(Employee).where(Employee.email == email.strip().lower())
    )
    if employee is None or not verify_password(employee.password_hash, password):
        raise AuthError("Invalid credentials.")
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            token_hash=digest(token),
            employee_id=employee.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=8),
        )
    )
    session.flush()
    return token


def authenticate(session: Session, token: str | None) -> Employee:
    if not token:
        raise AuthError("Login required.")
    employee = session.scalar(
        select(Employee)
        .join(AuthSession, AuthSession.employee_id == Employee.id)
        .where(
            AuthSession.token_hash == digest(token),
            AuthSession.expires_at > datetime.now(timezone.utc),
        )
    )
    if employee is None:
        raise AuthError("Session invalid or expired. Login again.")
    return employee


def logout(session: Session, token: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == digest(token)))
