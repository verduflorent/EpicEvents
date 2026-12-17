"""Credential vault tests without accessing the real OS vault."""

from unittest.mock import Mock

import pytest
from keyring.errors import KeyringError

from epicevents import session_store as store


def test_token_lifecycle(monkeypatch):
    get = Mock(return_value="test-token")
    set_password = Mock()
    delete = Mock()
    monkeypatch.setattr(store.keyring, "get_password", get)
    monkeypatch.setattr(store.keyring, "set_password", set_password)
    monkeypatch.setattr(store.keyring, "delete_password", delete)
    store.save_token("test-token")
    set_password.assert_called_once_with(store.SERVICE, store.ACCOUNT, "test-token")
    assert store.stored_token() == "test-token"
    store.clear_token()
    delete.assert_called_once_with(store.SERVICE, store.ACCOUNT)
    get.return_value = None
    store.clear_token()
    assert delete.call_count == 1


def test_vault_error_is_generic(monkeypatch):
    monkeypatch.setattr(
        store.keyring,
        "get_password",
        Mock(side_effect=KeyringError("private diagnostic")),
    )
    with pytest.raises(
        store.SessionStoreError, match="OS credential vault unavailable"
    ):
        store.stored_token()
