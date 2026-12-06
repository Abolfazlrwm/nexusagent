"""Shared fixtures for the test suite."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_retry_backoff(monkeypatch):
    """Make the transport retry backoff instant.

    Retry delays (ADR 0011) are wall-clock sleeps in the shared transport;
    unit tests assert the delays via an explicit patched ``time.sleep``
    where it matters. This fixture makes every other test that exercises
    error paths run instantly instead of actually sleeping through
    backoff windows.
    """
    monkeypatch.setattr("nexusagent.http_provider.time.sleep", lambda _seconds: None)


@pytest.fixture(autouse=True)
def _close_sqlite_memories(monkeypatch):
    """Close every ``SQLiteMemory`` a test opened once the test finishes.

    Many contract tests construct a memory and simply let it go out of
    scope; without this the suite leaked sqlite3 connections (reported
    as ``ResourceWarning: unclosed database``). Closing an already-closed
    connection is a no-op, so tests that close explicitly are unaffected,
    and nothing a test asserts changes.
    """
    from nexusagent.memory import SQLiteMemory

    opened: list[SQLiteMemory] = []
    original_init = SQLiteMemory.__init__

    def tracking_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        opened.append(self)

    monkeypatch.setattr(SQLiteMemory, "__init__", tracking_init)
    yield
    for memory in opened:
        memory.close()
