"""Database connections. Nothing connects until the first query."""
import os

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

load_dotenv()

_pool = None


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
            check=ConnectionPool.check_connection,  # drop connections Neon closed
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
            open=True,
        )
    return _pool


def transaction():
    """Use as `with transaction() as conn:`. Commits at the end, undoes everything on error."""
    return get_pool().connection()


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
