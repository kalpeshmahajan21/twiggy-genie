"""Database connections. Nothing connects until the first query."""
import os
import time
from contextlib import contextmanager

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.timing import counted

load_dotenv()

_pool = None


CHECK_AFTER = 20  # seconds


def check(conn):
    """Neon closes connections that nobody uses. So after a pause we ask first if it still works. In one message that would only cost time."""
    now = time.monotonic()
    if now - getattr(conn, "used_at", 0) > CHECK_AFTER:
        ConnectionPool.check_connection(conn)
    conn.used_at = now


def get_pool():
    global _pool
    if _pool is None:
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL is not set")
        _pool = ConnectionPool(
            url,
            min_size=0,  # hold no idle connections, so Neon can sleep
            max_size=10,
            check=check,
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
            open=True,
        )
    return _pool


@contextmanager
def transaction():
    """Use as `with transaction() as conn:`. Commits at the end, undoes everything on error."""
    with counted("database"), get_pool().connection() as conn:
        yield conn


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
