"""Which data the site serves, and how it keeps itself up to date.

The committed base always works. On top of it, TennisMyLife results are downloaded twice a day, and data/live/<time stamp>
is built in a separate process. New data is served only if every check passes.

A build and a worker with visitors do not fit into 512 MB together: once, that made the site crash in a loop. So only the
master process of gunicorn builds, and only while it has no worker:
- A new server builds before it opens its port. At a release, the old one answers until then.
- Later the worker downloads the new files in a quiet moment. Only if they bring something new, it ends. The master builds
  and then starts the next worker. Who comes in these seconds waits in the queue of the port.
"""

import contextlib
import datetime as dt
import json
import logging
import os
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
from .config import BASE, LIVE, PUBLISHED, ROOT

log = logging.getLogger("tennisvis.live")
EVERY = int(os.environ.get("TENNISVIS_EVERY", 12 * 3600))       # seconds between updates
QUIET = int(os.environ.get("TENNISVIS_QUIET", 300))             # seconds without a visitor before the worker makes room
RETRY = min(3600, EVERY)
UPDATE = [sys.executable, "-m", "tennisvis", "update", "--quiet"]
TRIED, WANTED, ROOM = "tried", "wanted", "room"     # in data/live: when an update was last tried, that the worker makes room for a build, and when one last did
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

    def union(*files, where=""):
        return " union all by name ".join(f"select * from read_parquet('{f}') {where}" for f in files)
    newer = [f"{r}/ranks.parquet"] if (Path(recent) / "ranks.parquet").exists() else []        # the lists after the archive. The base alone has none
    return {
        "apps": union(f"{s}/apps_m.parquet", f"{s}/apps_w.parquet", f"{r}/apps.parquet"),
        "events": union(f"{s}/events.parquet", f"{r}/events.parquet"),
        "seasons": union(f"{s}/seasons.parquet", f"{r}/seasons.parquet"),
        "ranks": union(f"{s}/ranks_m.parquet", f"{s}/ranks_w.parquet", *newer),
        "top": union(f"{s}/top.parquet", *newer, where="where rank<=100"),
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


def build(limit, *options):
    """Build and check in a child process. Returns the most MB that it used together with this process. Never call this beside a worker."""
    most = 0
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as said:
        child = subprocess.Popen([*UPDATE, *options], cwd=ROOT, stdout=said, stderr=subprocess.STDOUT, env={**os.environ, "MALLOC_ARENA_MAX": "1", "OPENBLAS_NUM_THREADS": "1"})
        end = time.monotonic() + limit
        try:
            while child.poll() is None:
                if time.monotonic() > end:
                    raise RuntimeError(f"the update took more than {limit} s")
                most = max(most, memory(os.getpid(), child.pid))
                time.sleep(0.2)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        said.seek(0)
        text = said.read().strip()[-600:]
        if child.returncode:
            raise RuntimeError(text or f"the update ended with {child.returncode}")
        if text:
            log.info("update: %s", text)
    return most


def checked():
    """When the newest build was compared with the source of the results, in UTC. None if it never was: then the site runs on what is committed."""
    newest = next(iter(builds()), None)
    when = (newest / READY).stat().st_mtime if newest else 0
    return dt.datetime.fromtimestamp(when, dt.UTC).isoformat(timespec="seconds") if when else None


def age():
    """Seconds since then. If it never was, an update is due."""
    return time.time() - dt.datetime.fromisoformat(when).timestamp() if (when := checked()) else EVERY


def confirm(build):
    """Note that a build is as new as the sources. A new server that got no answer about the ranking lists has only those of the last commit: it looks again in an hour."""
    when = time.time() - (0 if PUBLISHED.exists() else EVERY - RETRY)
    os.utime(build / READY, (when, when))


def _touch(name):
    LIVE.mkdir(parents=True, exist_ok=True)
    (LIVE / name).touch()


def _since(name):
    """Seconds since then. Endless if it never happened."""
    try:
        return time.time() - (LIVE / name).stat().st_mtime
    except OSError:
        return float("inf")


def prepare(limit=600, *options):
    """Build the newest data while nobody is served. If that fails, the site goes on with the data it has: a new server with results to June 2026
    and all official lists. So a new server gets much time, for more years and slower machines. The host gives up after 15 minutes."""
    if os.environ.get("TENNISVIS_OFFLINE") == "1":
        return
    start = time.monotonic()
    try:            # gunicorn calls this, and an error would end the whole server
        if age() < EVERY:
            return
        _touch(TRIED)
        most = build(limit, *options)
        log.info("prepare: the newest data is ready after %d s, with at most %d MB", time.monotonic() - start, most)
    except Exception as error:
        log.warning("prepare failed after %d s, going on with the data at hand: %s", time.monotonic() - start, error)
        with contextlib.suppress(OSError, RuntimeError):
            prune()     # what it left behind
            if not builds():
                build(180, "--lists-only")


def between_workers():
    """The master calls this before it starts a worker. It builds only if the last worker has made room for that."""
    try:
        os.replace(LIVE / WANTED, LIVE / ROOM)
    except OSError:
        return
    prepare(180, "--no-download")


def news():
    """Download the newest files. If the last build has used them all, it is confirmed, and there is nothing to do."""
    from .pipeline import fetch
    fetch.fetch_lists()         # first: without new results, a new server still shows them
    fetch.fetch_live(limit=300)
    last, used = next(iter(builds()), None), LIVE / BUILT_FROM
    if last and used.exists() and used.read_text(encoding="utf-8") == fetch.state():
        confirm(last)
        return False
    return True


def prune(keep=2):
    """Remove older builds this module made, unfinished ones first. The previous one stays, because queries may still read it."""
    if LIVE.exists():
        for old in sorted((d for d in LIVE.iterdir() if STAMP.match(d.name)), key=lambda d: ((d / READY).exists(), d.name), reverse=True)[keep:]:
            shutil.rmtree(old, ignore_errors=True)


def due(quiet):
    """Is it time for an update? The last visitor came `quiet` seconds ago."""
    late = age() - EVERY
    if late < 0 or _since(TRIED) < RETRY or _since(ROOM) < EVERY:       # a download may fail every hour, but a build that fails costs visitors a pause
        return False
    return quiet >= QUIET or late >= EVERY or not checked() and _since(TRIED) >= EVERY       # visitors first. After another half day of waiting it goes ahead all the same


def _watch():
    while True:
        time.sleep(min(60, QUIET))
        try:
            quiet = time.monotonic() - _visit
            if not due(quiet):
                continue
            _touch(TRIED)
            if news():
                while quiet >= QUIET and time.monotonic() - _visit < QUIET and age() < 2 * EVERY and _since(TRIED) < EVERY:       # somebody came during the download
                    time.sleep(min(5, QUIET))
                log.info("update: there are new results, making room for a build")
                _touch(WANTED)
                os.kill(os.getpid(), signal.SIGTERM)
                return
            log.info("update: nothing new")
        except Exception as error:          # the site keeps serving what it has
            log.warning("update failed, will retry: %s", error)


_started = threading.Lock()


def start():
    """In a worker of gunicorn: watch the age of the data. TENNISVIS_OFFLINE=1 turns it off."""
    if os.environ.get("TENNISVIS_OFFLINE") == "1" or not _started.acquire(blocking=False):
        return
    visit()         # the last worker may have had a visitor a moment ago
    threading.Thread(target=_watch, daemon=True, name="update").start()


db.configure(open_store)
