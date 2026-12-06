"""Store the local bearer token in the operating system credential vault."""

import keyring
from keyring.errors import KeyringError

SERVICE = "EpicEvents"
ACCOUNT = "local-session"


def read_token() -> str | None:
    return keyring.get_password(SERVICE, ACCOUNT)


def save_token(token: str) -> None:
    keyring.set_password(SERVICE, ACCOUNT, token)


def clear_token() -> None:
    if read_token() is not None:
        keyring.delete_password(SERVICE, ACCOUNT)


class SessionStoreError(RuntimeError):
    """Credential vault unavailable."""


def stored_token() -> str | None:
    try:
        return read_token()
    except KeyringError:
        raise SessionStoreError("OS credential vault unavailable.") from None
