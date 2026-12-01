from contextlib import contextmanager
from psycopg_pool import ConnectionPool
from pgvector.psycopg import register_vector

from .config import settings


def _configure(conn):
    register_vector(conn)


pool = ConnectionPool(
    conninfo=settings.database_url,
    min_size=1,
    max_size=5,
    configure=_configure,
    open=False,
)


@contextmanager
def connection():
    with pool.connection() as conn:
        yield conn
