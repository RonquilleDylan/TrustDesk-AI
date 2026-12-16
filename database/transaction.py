"""One database transaction shared by repositories and the audit sink (invariant 6).

Inside `with transaction(engine):` every repository call on that engine, and every audit event
written by PostgresAuditSink, uses the same connection, so the state change and its audit event
commit or roll back together.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import Connection, Engine

_active: ContextVar[Connection | None] = ContextVar("trustdesk_db_transaction", default=None)


def active_connection(engine: Engine) -> Connection | None:
    """The connection of the enclosing transaction on this engine, if any."""
    conn = _active.get()
    return conn if conn is not None and conn.engine is engine else None


@contextmanager
def transaction(engine: Engine) -> Iterator[Connection]:
    """Begin a transaction, or join the enclosing one on the same engine."""
    existing = active_connection(engine)
    if existing is not None:
        yield existing
        return
    with engine.begin() as conn:
        token = _active.set(conn)
        try:
            yield conn
        finally:
            _active.reset(token)


@contextmanager
def connect(engine: Engine, *, write: bool) -> Iterator[Connection]:
    """Use the enclosing transaction if there is one, else a connection of this call's own."""
    existing = active_connection(engine)
    if existing is not None:
        yield existing
        return
    with engine.begin() if write else engine.connect() as conn:
        yield conn
