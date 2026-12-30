"""Tells whether a disk is the reason for an error, and not what was read or written."""

import errno
import sqlite3

import psycopg
from sqlalchemy.exc import DBAPIError

from homejam.errors import AppError

_SQLITE = frozenset(
    (
        sqlite3.SQLITE_PERM,
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_LOCKED,
        sqlite3.SQLITE_NOMEM,
        sqlite3.SQLITE_READONLY,
        sqlite3.SQLITE_IOERR,
        sqlite3.SQLITE_CANTOPEN,
        sqlite3.SQLITE_PROTOCOL,
        sqlite3.SQLITE_NOLFS,
    )
)

# Of PostgreSQL: too little of something, stopped by somebody, errors of its disk, another one writes for too
# long. Without a code the connection is lost.
_POSTGRES = ("53", "57", "58", "08", "55P03")


def storage_error(exc: BaseException) -> AppError | None:
    """What to answer instead, or None when it is another error. 507: trying again later can help."""
    cause = exc.orig if isinstance(exc, DBAPIError) else exc
    if isinstance(cause, sqlite3.Error):
        # The lowest byte is the kind of error, the others are details.
        code = getattr(cause, "sqlite_errorcode", 0) & 0xFF
        is_full, is_storage = code == sqlite3.SQLITE_FULL, code in _SQLITE
    elif isinstance(cause, psycopg.Error):
        state = cause.sqlstate
        is_full = isinstance(cause, psycopg.errors.DiskFull)
        is_storage = (
            isinstance(cause, psycopg.OperationalError) if state is None else state.startswith(_POSTGRES)
        )
    elif isinstance(cause, OSError):
        is_full, is_storage = cause.errno in (errno.ENOSPC, errno.EDQUOT), True
    else:
        return None
    if is_full:
        return AppError(507, "storage_full", "No space left on the server")
    if is_storage:
        return AppError(507, "storage_failed", "The server cannot read or write its data")
    return None
