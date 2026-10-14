"""Type aliases shared by the HTTP tests and their fixtures."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity

SignIn = Callable[[TestClient, AccountEntity], None]
"""Signature of the `sign_in` fixture: give a client a resolvable session."""
