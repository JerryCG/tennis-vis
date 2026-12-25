"""When the server updates itself. The whole of it runs on GitHub with tests/server.sh, in 512 MB."""

import argparse
import os
import sys
import time

import pytest

from tennisvis import __main__ as cli
from tennisvis import config, live
from tennisvis.pipeline import build, fetch

SLEEPS = [sys.executable, "-c", "import time; time.sleep(60)"]


def test_visitors_come_first():
    due, hour, half_day = 0, 3600, 12 * 3600
    assert live.todo(-hour, half_day, half_day) == "sleep"
    assert live.todo(due, 10, half_day) == "wait"                   # somebody is here
    assert live.todo(due, hour, half_day) == "renew"                # quiet, but the worker is full of cached pages
    assert live.todo(due, float("inf"), 5) == "build"               # the fresh worker after that
    assert live.todo(half_day, 10, 5) == "build"                    # it cannot wait for ever


def test_a_build_makes_room_for_visitors(monkeypatch):
    monkeypatch.setattr(live, "UPDATE", SLEEPS)
    monkeypatch.setattr(live, "memory", lambda *pids: 500)
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="stopped at 500 MB"):
        live.build(full=live.FULL)
    assert time.monotonic() - start < 10 and not live.busy.is_set()


def test_a_build_that_hangs_or_fails(monkeypatch):
    monkeypatch.setattr(live, "UPDATE", SLEEPS)
    with pytest.raises(RuntimeError, match="more than 1 s"):
        live.build(limit=1)
    monkeypatch.setattr(live, "UPDATE", [sys.executable, "-c", "import sys; sys.exit('REJECTED, the old data stays')"])
    with pytest.raises(RuntimeError, match="REJECTED"):
        live.build()
    monkeypatch.setattr(live, "age", lambda: live.EVERY + 1)
    monkeypatch.delenv("TENNISVIS_OFFLINE", raising=False)
    live.prepare()                                                  # a source that is down does not keep the site from opening
    assert not live.busy.is_set()


def test_a_new_server_does_not_build_twice(monkeypatch):
    monkeypatch.setattr(live, "build", lambda *a, **k: pytest.fail("built again"))
    monkeypatch.setattr(live, "age", lambda: 60)
    monkeypatch.delenv("TENNISVIS_OFFLINE", raising=False)
    live.prepare()
    monkeypatch.setattr(live, "age", lambda: live.EVERY)
    monkeypatch.setenv("TENNISVIS_OFFLINE", "1")
    live.prepare()


def test_an_update_that_was_stopped_is_made_up_for(monkeypatch, tmp_path):
    """Its files are downloaded already, so the next update must not take them for old news."""
    class Built(Exception):
        pass

    def build_live():
        raise Built

    made = tmp_path / "20261225-000000"
    made.mkdir()
    (made / live.READY).write_text("base")
    os.utime(made / live.READY, (0, 0))
    monkeypatch.setattr(cli, "visitors_first", lambda: None)
    monkeypatch.setattr(config, "LIVE", tmp_path)
    monkeypatch.setattr(live, "builds", lambda: [made])
    monkeypatch.setattr(fetch, "fetch_live", lambda: {"2026.csv": "unchanged"})
    monkeypatch.setattr(fetch, "state", lambda: "2026.csv 2 2")
    monkeypatch.setattr(build, "build_live", build_live)
    args = argparse.Namespace(quiet=True, no_download=False, force=False)

    for used in ("2026.csv 1 1", None):         # stopped, or never finished
        if used:
            (tmp_path / live.BUILT_FROM).write_text(used)
        else:
            (tmp_path / live.BUILT_FROM).unlink()
        with pytest.raises(Built):
            cli.update(args)
    assert (made / live.READY).stat().st_mtime == 0

    (tmp_path / live.BUILT_FROM).write_text("2026.csv 2 2")
    assert cli.update(args) == 0                # really nothing new: only confirmed
    assert time.time() - (made / live.READY).stat().st_mtime < 60


def test_memory_leaves_program_files_out(monkeypatch):
    rollup = "Pss:  300000 kB\nPss_Anon:  204800 kB\nPss_File:  90000 kB\nPss_Shmem:  1024 kB\nShared_Clean: 5 kB\n"
    monkeypatch.setattr(live.Path, "read_text", lambda self, *a, **k: rollup)
    assert live.memory(1) == 201 and live.memory(1, 2) == 402
