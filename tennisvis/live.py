"""Which data the site serves, and how it keeps itself up to date.

The committed base always works. On top of it, TennisMyLife results are downloaded twice a day and
data/live/<time stamp> is built in a separate process. New data is served only if every check passes.

A build needs about 300 MB, and a worker with visitors about as much, so on a server with 512 MB the
two do not fit together: once, that made the site crash in a loop. Therefore a new server builds its
data before it opens its port, later builds wait for a quiet moment, and a build is stopped when
visitors come and memory gets short.
"""

import contextlib
import datetime as dt
import json
import logging
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import db
from .config import BASE, LIVE, ROOT

log = logging.getLogger("tennisvis.live")
EVERY = int(os.environ.get("TENNISVIS_EVERY", 12 * 3600))       # seconds between updates
QUIET = int(os.environ.get("TENNISVIS_QUIET", 300))             # seconds without a visitor before one starts
RETRY = 3600
FULL = 450      # MB of 512, see memory(). A build beside a worker is stopped at this point
UPDATE = [sys.executable, "-m", "tennisvis", "update", "--quiet"]
STAMP = re.compile(r"^\d{8}-\d{6}$")
BUILT_FROM = "built-from"       # in data/live: the downloads that the last finished build used. A build that was stopped leaves the old list, so it is made up for
READY = "ready"         # written last and naming the base it was built from, so a half-written folder is never used


def _meta(folder):
    return json.loads((Path(folder) / "meta.json").read_text(encoding="utf-8"))


def builds():
    """Finished live builds made from the current base, newest first. TENNISVIS_DATA=base ignores them, for tests."""
    if not LIVE.exists() or os.environ.get("TENNISVIS_DATA") == "base":
        return []
    found = [d for d in LIVE.iterdir() if STAMP.match(d.name) and (d / READY).exists()]
    base = _meta(BASE / "recent")["built"]
    return sorted((d for d in found if (d / READY).read_text() == base), reverse=True)


def views(recent):
    s, r = (BASE / "sealed").as_posix(), Path(recent).as_posix()

    def union(*files):
        return " union all by name ".join(f"select * from read_parquet('{f}')" for f in files)
    return {
        "apps": union(f"{s}/apps_m.parquet", f"{s}/apps_w.parquet", f"{r}/apps.parquet"),
        "events": union(f"{s}/events.parquet", f"{r}/events.parquet"),
        "seasons": union(f"{s}/seasons.parquet", f"{r}/seasons.parquet"),
        "ranks": union(f"{s}/ranks_m.parquet", f"{s}/ranks_w.parquet"),
        "top": union(f"{s}/top.parquet"),
        "ratings": union(f"{r}/ratings.parquet"),
        "players": union(f"{r}/players.parquet"),
        "estimates": union(f"{r}/estimates.parquet"),
    }


def open_store(folder=None):
    folder = Path(folder or next(iter(builds()), BASE / "recent"))
    store = db.Store(views(folder), version=f"{folder.name}:{_meta(folder)['built']}")
    store.meta = _meta(folder)
    return store


def meta():
    return db.current().meta


def newest(tour):
    """The day of the last result of a tour, Challengers included."""
    through = meta()["through"][tour]
    return max(through["tour"], through["challenger"])


busy = threading.Event()        # a refresh is running: do not replace the worker now, or its successor would start a second one beside it
_visit = float("-inf")          # when a visitor last asked for something


def visit():
    global _visit
    _visit = time.monotonic()


def memory(*pids):
    """MB that some processes hold together, with shared parts counted once. Program files are left out, because the system
    can drop them when memory gets short. 0 where the system does not say (it is Linux only)."""
    total = 0
    for pid in pids:
        with contextlib.suppress(OSError, TypeError):
            total += sum(map(int, re.findall(r"^Pss_(?:Anon|Shmem):\s+(\d+)", Path(f"/proc/{pid}/smaps_rollup").read_text(), re.M)))
    return total >> 10


def build(limit=1800, full=None):
    """Fetch, build and check in a child process. Returns the most MB that it used together with this process and its parent. With `full`, stop above that."""
    busy.set()
    most = 0
    try:
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as said:
            child = subprocess.Popen(UPDATE, cwd=ROOT, stdout=said, stderr=subprocess.STDOUT, env={**os.environ, "MALLOC_ARENA_MAX": "1"})
            end = time.monotonic() + limit
            try:
                while child.poll() is None:
                    if time.monotonic() > end:
                        raise RuntimeError(f"the update took more than {limit} s")
                    most = max(most, used := memory(os.getpid(), os.getppid(), child.pid))
                    if full and used > full:
                        raise RuntimeError(f"stopped at {used} MB, because visitors need the memory")
                    time.sleep(0.2)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            if child.returncode:
                said.seek(0)
                raise RuntimeError(said.read().strip()[-600:] or f"the update ended with {child.returncode}")
        return most
    finally:
        busy.clear()


def checked():
    """When the newest build was made or confirmed, in UTC. None without one: then the site runs on the base."""
    newest = next(iter(builds()), None)
    return dt.datetime.fromtimestamp((newest / READY).stat().st_mtime, dt.UTC).isoformat(timespec="seconds") if newest else None


def age():
    """Seconds since then. Without a build, an update is due."""
    return time.time() - dt.datetime.fromisoformat(when).timestamp() if (when := checked()) else EVERY


def prepare(limit=180):
    """Build the newest data before the server opens its port. If that fails, it starts with the data it has."""
    if os.environ.get("TENNISVIS_OFFLINE") == "1" or age() < EVERY:
        return
    start = time.monotonic()
    try:
        most = build(limit)
        log.info("prepare: the newest data is ready after %d s, with at most %d MB", time.monotonic() - start, most)
    except Exception as error:
        log.warning("prepare failed, starting with the data at hand: %s", error)


def refresh(full=None):
    """Build, then serve the result. Returns True if data changed."""
    log.info("refresh: built with at most %d MB", build(full=full))
    newest = next(iter(builds()), None)
    if newest is None or db.current().version.startswith(newest.name):
        return False
    db.swap(open_store(newest))
    prune()
    return True


def prune(keep=2):
    """Remove older builds this module made. The previous one stays, because queries may still read it."""
    if LIVE.exists():
        for old in sorted((d for d in LIVE.iterdir() if STAMP.match(d.name)), reverse=True)[keep:]:
            shutil.rmtree(old, ignore_errors=True)


def todo(late, quiet, old):
    """What to do about an update that is `late` seconds overdue, when the last visitor came `quiet` seconds ago to a worker that is `old` seconds old."""
    if late < 0:
        return "sleep"
    if quiet < QUIET and late < EVERY:      # visitors first. After another half day of waiting it tries all the same
        return "wait"
    # A worker full of cached pages leaves too little memory. So ask gunicorn for a fresh one, which then builds in its first seconds.
    return "renew" if old > min(RETRY, EVERY) / 2 else "build"


def _loop(recycle):
    born = time.monotonic()
    time.sleep(5)       # let the server answer its first requests
    while True:
        now, late = time.monotonic(), age() - EVERY
        do = todo(late, now - _visit, now - born) if recycle else "build" if late >= 0 else "sleep"
        if do == "sleep":
            wait = -late + random.uniform(0, EVERY / 100)
        elif do == "wait":
            wait = min(30, QUIET)
        elif do == "renew":
            log.info("refresh: due, starting a fresh worker first")
            os.kill(os.getpid(), signal.SIGTERM)
            return
        else:
            log.info("refresh: building")
            wait = 60
            try:
                log.info("refresh: %s", "new data is live" if refresh(FULL if recycle else None) else "no change")
            except Exception as error:          # the site keeps serving what it has
                log.warning("refresh failed, will retry: %s", error)
                wait = min(RETRY, EVERY)
        time.sleep(wait)


_started = threading.Lock()


def start(recycle=False):
    """Start the refresh thread once per process. TENNISVIS_OFFLINE=1 turns it off.
    recycle: replace the worker before each later refresh. Only for servers that restart their workers."""
    if os.environ.get("TENNISVIS_OFFLINE") == "1" or not _started.acquire(blocking=False):
        return
    logging.basicConfig(level=logging.INFO)     # does nothing where a server has set up its own log
    threading.Thread(target=_loop, args=(recycle,), daemon=True, name="refresh").start()


db.configure(open_store)
