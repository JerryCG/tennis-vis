"""Which data the site serves, and how it keeps itself up to date.

The committed base always works. On top of it, a background thread downloads TennisMyLife results
twice a day and builds data/live/<time stamp> in a separate process, so the site stays responsive
and the memory is returned afterwards. New data is served only if every check passes.
"""

import json
import logging
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import db
from .config import BASE, LIVE, ROOT

log = logging.getLogger("tennisvis.live")
EVERY = 12 * 3600
RETRY = 3600
STAMP = re.compile(r"^\d{8}-\d{6}$")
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


busy = threading.Event()        # a refresh is running: do not replace the worker now, or its successor would start a second one beside it


def refresh():
    """Fetch, build and check in a child process, then serve the result. Returns True if data changed."""
    busy.set()
    try:
        done = subprocess.run([sys.executable, "-m", "tennisvis", "update", "--quiet"], cwd=ROOT, capture_output=True, text=True, timeout=1800)
    finally:
        busy.clear()
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[-600:])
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


def _loop(recycle):
    born = time.monotonic()
    time.sleep(5)       # let the server answer its first requests
    while True:
        wait = EVERY
        try:
            newest = next(iter(builds()), None)
            age = time.time() - (newest / READY).stat().st_mtime if newest else EVERY
            if age >= EVERY and recycle and time.monotonic() - born > RETRY / 2:
                # The build needs about 300 MB, which a worker full of cached pages does not leave free on a
                # 512 MB server. So ask gunicorn for a fresh worker, which then updates in its first seconds.
                log.info("refresh: due, starting a fresh worker first")
                os.kill(os.getpid(), signal.SIGTERM)
                return
            if age >= EVERY:
                log.info("refresh: %s", "new data is live" if refresh() else "no change")
            else:
                wait = EVERY - age
        except Exception as error:          # the site keeps serving what it has
            log.warning("refresh failed, will retry: %s", error)
            wait = RETRY
        time.sleep(wait + random.uniform(0, 300))


_started = threading.Lock()


def start(recycle=False):
    """Start the refresh thread once per process. TENNISVIS_OFFLINE=1 turns it off.
    recycle: replace the worker before each later refresh. Only for servers that restart their workers."""
    if os.environ.get("TENNISVIS_OFFLINE") == "1" or not _started.acquire(blocking=False):
        return
    logging.basicConfig(level=logging.INFO)
    threading.Thread(target=_loop, args=(recycle,), daemon=True, name="refresh").start()


db.configure(open_store)
