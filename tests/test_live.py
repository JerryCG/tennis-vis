"""When the server updates itself. The whole of it runs on GitHub with tests/server.sh, in 512 MB."""

import sys
import time

import pytest

from tennisvis import live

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
