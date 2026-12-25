"""Read-only access to the match database.

The data is a set of Parquet files. The base files are committed to the repo, the live files hold newer results.
One worker serves the same files from its start to its end. New data comes with the next worker (`live.py`).
"""

import os
import threading
from functools import lru_cache

import duckdb

AT_ONCE = 2     # queries running together; the others wait. More would exceed DuckDB's memory limit and fail


class Store:
    """One DuckDB connection with a view per table. `views` maps a table name to its SQL."""

    def __init__(self, views: dict[str, str], version: str, threads=1, memory="64MB"):
        self.version = version
        self.gate = threading.BoundedSemaphore(AT_ONCE)
        self.con = duckdb.connect(config={"threads": threads, "async_threads": 1, "memory_limit": memory})     # else four more threads for each processor, 11 MB on a large machine
        for name, sql in views.items():
            self.con.execute(f'create view "{name}" as {sql}')

    def rows(self, sql, params=()):
        with self.gate, self.con.cursor() as cur:
            cur.execute(sql, list(params))
            names, found = [d[0] for d in cur.description], cur.fetchall()
        return [dict(zip(names, r, strict=True)) for r in found]

    def frame(self, sql, params=()):
        with self.gate, self.con.cursor() as cur:
            return cur.execute(sql, list(params)).df()


_lock = threading.RLock()
_store = None
_pid = None
_factory = None


def configure(factory):
    """Register the function that builds a Store. It runs on first use, inside the worker process."""
    global _factory, _store
    with _lock:
        _factory, _store = factory, None
        _cached.cache_clear()


def current() -> Store:
    global _store, _pid
    if _store is None or _pid != os.getpid():
        with _lock:
            if _store is None or _pid != os.getpid():
                if _factory is None:
                    raise RuntimeError("db.configure() has not been called")
                _store, _pid = _factory(), os.getpid()
    return _store


@lru_cache(maxsize=256)
def _cached(version, sql, params):
    return tuple(current().rows(sql, params))


def rows(sql, *params, cache=False):
    """Run a query. With cache=True the result is remembered until the data changes; do not modify it."""
    if cache:
        return list(_cached(current().version, sql, params))
    return current().rows(sql, params)


def frame(sql, *params):
    return current().frame(sql, params)
