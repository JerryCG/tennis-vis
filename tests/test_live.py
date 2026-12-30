"""When and how the server updates itself. The whole of it runs on GitHub with tests/server.sh, in 512 MB."""

import argparse
import json
import os
import runpy
import sys
import time
from types import SimpleNamespace

import pytest

from tennisvis import __main__ as cli
from tennisvis import config, live
from tennisvis.pipeline import build, fetch, ranks

HOUR = 3600
SLEEPS = [sys.executable, "-c", "import time; time.sleep(60)"]


@pytest.fixture
def made(monkeypatch, tmp_path):
    """A folder of live data with one finished build, so that no test touches the real one."""
    folder = tmp_path / "20261225-000000"
    folder.mkdir()
    (folder / live.READY).write_text("base")
    monkeypatch.setattr(config, "LIVE", tmp_path)
    monkeypatch.setattr(live, "LIVE", tmp_path)
    monkeypatch.setattr(live, "builds", lambda: [folder])
    monkeypatch.setattr(fetch, "fetch_live", lambda **k: {"2026.csv": "unchanged"})
    monkeypatch.setattr(fetch, "fetch_lists", lambda: None)
    monkeypatch.setattr(live, "PUBLISHED", folder)          # it is there
    monkeypatch.setattr(fetch, "state", lambda: "2026.csv 2 2")
    monkeypatch.delenv("TENNISVIS_OFFLINE", raising=False)
    return folder


@pytest.fixture
def server():
    """The hooks of gunicorn.conf.py, as gunicorn sees them."""
    return SimpleNamespace(**runpy.run_path(str(config.ROOT / "gunicorn.conf.py")))


def aged(path, seconds):
    os.utime(path, (time.time() - seconds,) * 2)


def test_an_update_waits_for_a_quiet_moment(made):
    aged(made / live.READY, 11 * HOUR)
    assert not live.due(float("inf"))
    aged(made / live.READY, 13 * HOUR)
    assert not live.due(10)                             # somebody is here
    assert live.due(live.QUIET)
    live._touch(live.TRIED)
    assert not live.due(live.QUIET)                     # one try an hour
    aged(live.LIVE / live.TRIED, live.RETRY + 5)
    assert live.due(live.QUIET)
    aged(made / live.READY, 25 * HOUR)
    assert live.due(10)                                 # it cannot wait for ever


def test_without_a_build_it_waits_for_a_quiet_moment(made, monkeypatch):
    monkeypatch.setattr(live, "builds", list)
    live._touch(live.TRIED)                             # the server tries before it opens
    aged(live.LIVE / live.TRIED, 2 * HOUR)
    assert live.due(live.QUIET) and not live.due(10)
    aged(live.LIVE / live.TRIED, 13 * HOUR)
    assert live.due(10)                                 # not for ever either


def test_a_build_that_fails_does_not_stop_the_site_every_hour(made, monkeypatch, server):
    monkeypatch.setattr(live, "UPDATE", [sys.executable, "-c", "import sys; sys.exit(1)"])
    aged(made / live.READY, 40 * HOUR)
    for hour in range(3):
        left = live.LIVE / f"2026122{6 + hour}-000000"      # what a stopped build leaves behind
        left.mkdir()
        live._touch(live.WANTED)
        server.pre_fork(None, None)
    aged(live.LIVE / live.TRIED, 2 * HOUR)
    assert not live.due(float("inf"))                   # the hourly try is for downloads only
    aged(live.LIVE / live.ROOM, 13 * HOUR)
    assert live.due(float("inf"))
    assert made.exists() and sum(d.is_dir() for d in live.LIVE.iterdir()) == 2


def test_a_worker_makes_room_only_for_news(made, monkeypatch):
    """The worker downloads. It ends only if there is something to build, and the master then builds without downloading again."""
    ended, waits = [], iter([None, None])
    monkeypatch.setattr(live.time, "sleep", lambda s: next(waits))      # StopIteration ends the watch
    monkeypatch.setattr(live.os, "kill", lambda pid, sig: ended.append(pid))
    monkeypatch.setattr(live, "QUIET", -1)

    aged(made / live.READY, 40 * HOUR)
    (live.LIVE / live.BUILT_FROM).write_text("2026.csv 2 2")
    with pytest.raises(StopIteration):
        live._watch()
    assert not ended and not (live.LIVE / live.WANTED).exists() and live.age() < 60       # nothing new, only confirmed

    aged(made / live.READY, 40 * HOUR)
    aged(live.LIVE / live.TRIED, 2 * HOUR)
    (live.LIVE / live.BUILT_FROM).write_text("2026.csv 1 1")
    waits = iter([None])
    live._watch()
    assert ended == [os.getpid()] and (live.LIVE / live.WANTED).exists()


def test_without_a_build_it_does_not_wait_twice(made, monkeypatch):
    """After half a day without a quiet moment the update goes ahead, and must not begin to wait anew."""
    ended, waits = [], iter([None])
    monkeypatch.setattr(live, "builds", list)
    monkeypatch.setattr(live.time, "sleep", lambda s: next(waits))      # a second wait would end the test with StopIteration
    monkeypatch.setattr(live.os, "kill", lambda pid, sig: ended.append(pid))
    live._touch(live.TRIED)
    aged(live.LIVE / live.TRIED, 13 * HOUR)
    live.visit()                                        # somebody is always here
    live._watch()
    assert ended == [os.getpid()] and (live.LIVE / live.WANTED).exists()


def test_a_source_that_is_down_costs_no_worker(made, monkeypatch):
    def down(**k):
        raise OSError("no answer")
    waits = iter([None, None])
    monkeypatch.setattr(live.time, "sleep", lambda s: next(waits))
    monkeypatch.setattr(live.os, "kill", lambda *a: pytest.fail("the worker ended"))
    monkeypatch.setattr(live, "QUIET", -1)
    monkeypatch.setattr(fetch, "fetch_live", down)
    aged(made / live.READY, 40 * HOUR)
    with pytest.raises(StopIteration):
        live._watch()
    assert not live.due(float("inf"))                   # the next try is in an hour


def test_the_master_builds_only_when_a_worker_has_made_room(made, monkeypatch, server):
    built = []
    monkeypatch.setattr(live, "build", lambda *a: built.append(a) or 300)
    aged(made / live.READY, 40 * HOUR)
    server.pre_fork(None, None)                         # the first worker, or one that was replaced because of its size
    assert not built
    live._touch(live.WANTED)
    server.pre_fork(None, None)
    assert built == [(180, "--no-download")]
    server.pre_fork(None, None)
    assert len(built) == 1


def test_a_failed_build_never_reaches_the_master(made, monkeypatch, server):
    """An error in a hook would end gunicorn."""
    aged(made / live.READY, 40 * HOUR)
    for update in ([sys.executable, "-c", "import sys; sys.exit('REJECTED, the old data stays')"], ["no such program"]):
        monkeypatch.setattr(live, "UPDATE", update)
        live._touch(live.WANTED)
        server.pre_fork(None, None)
        server.on_starting(None)
    assert not live.due(float("inf"))


def test_a_build_that_hangs_or_fails(monkeypatch):
    monkeypatch.setattr(live, "UPDATE", SLEEPS)
    with pytest.raises(RuntimeError, match="more than 1 s"):
        live.build(1)
    monkeypatch.setattr(live, "UPDATE", [sys.executable, "-c", "import sys; sys.exit('REJECTED, the old data stays')"])
    with pytest.raises(RuntimeError, match="REJECTED"):
        live.build(60)


def test_a_new_server_does_not_build_twice(monkeypatch, server):
    monkeypatch.setattr(live, "build", lambda *a, **k: pytest.fail("built again"))
    monkeypatch.setattr(live, "age", lambda: 60)
    monkeypatch.delenv("TENNISVIS_OFFLINE", raising=False)
    server.on_starting(None)
    monkeypatch.setattr(live, "age", lambda: live.EVERY)
    monkeypatch.setenv("TENNISVIS_OFFLINE", "1")
    server.on_starting(None)


def test_a_worker_that_got_too_large_is_replaced(monkeypatch, server):
    ended, sizes = [], iter([399, 401, 401])
    hook = server.post_request
    monkeypatch.setitem(hook.__globals__, "used", lambda: next(sizes))
    monkeypatch.setattr(os, "kill", lambda pid, sig: ended.append(pid))
    worker = SimpleNamespace(alive=True, nr=7, log=SimpleNamespace(info=lambda *a: None))
    hook(worker, None, None, None)
    assert not ended
    hook(worker, None, None, None)
    assert ended == [os.getpid()]


def test_an_update_that_was_stopped_is_made_up_for(made, monkeypatch):
    """Its files are downloaded already, so the next update must not take them for old news."""
    class Built(Exception):
        pass

    def build_live(results):
        raise Built

    aged(made / live.READY, 10 * HOUR)
    monkeypatch.setattr(cli, "visitors_first", lambda: None)
    monkeypatch.setattr(build, "build_live", build_live)
    args = argparse.Namespace(quiet=True, no_download=False, force=False, lists_only=False)

    for used in ("2026.csv 1 1", None):         # stopped, or never finished
        if used:
            (live.LIVE / live.BUILT_FROM).write_text(used)
        else:
            (live.LIVE / live.BUILT_FROM).unlink()
        with pytest.raises(Built):
            cli.update(args)
    assert live.age() > 9 * HOUR

    (live.LIVE / live.BUILT_FROM).write_text("2026.csv 2 2")
    assert cli.update(args) == 0                # really nothing new: only confirmed
    assert live.age() < 60


def test_without_an_answer_about_the_lists_a_new_server_looks_again_soon(made, monkeypatch):
    """It has those of the last commit only, which can be months old."""
    live.confirm(made)
    assert live.age() < 60 and not live.due(live.QUIET)
    monkeypatch.setattr(live, "PUBLISHED", made / "none")
    live.confirm(made)
    assert not live.due(live.QUIET)
    aged(made / live.READY, live.age() + live.RETRY + 5)
    assert live.due(live.QUIET) and not live.due(10)


def test_a_new_server_shows_the_official_lists_when_the_source_is_down(made, monkeypatch):
    """A new server has no build. Without results it takes what is committed, and the next try stays due."""
    asked, made_now = [], []

    def broken(limit, *options):
        asked.append(options)
        if "--lists-only" not in options:
            raise RuntimeError("no answer")
        os.utime(made / live.READY, (0, 0))     # as the update does
        made_now.append(made)
    monkeypatch.setattr(live, "builds", lambda: made_now)
    monkeypatch.setattr(live, "build", broken)
    live.prepare()
    assert asked == [(), ("--lists-only",)] and live.checked() is None
    aged(live.LIVE / live.TRIED, live.RETRY + 5)
    assert live.due(live.QUIET) and not live.due(10)        # visitors first
    live.prepare()                              # there is a build now: it stays
    assert asked[2:] == [()] and made.exists()


def test_the_official_lists_do_not_need_the_results(monkeypatch, tmp_path):
    monkeypatch.setattr(ranks, "PUBLISHED", tmp_path / "none")        # it can be ahead of the committed ones
    for module in (config, live, build):
        monkeypatch.setattr(module, "LIVE", tmp_path)
    monkeypatch.setattr(cli, "visitors_first", lambda: None)
    monkeypatch.delenv("TENNISVIS_DATA", raising=False)
    (tmp_path / live.BUILT_FROM).write_text(fetch.state())
    assert cli.update(argparse.Namespace(quiet=True, no_download=False, force=False, lists_only=True)) == 0
    assert live.checked() is None and not (tmp_path / live.BUILT_FROM).exists()         # the next update is due, and does not take its files for old news
    store = live.open_store()
    for newest in store.rows(f"select tour, max(date) d from read_parquet('{config.OFFICIAL.as_posix()}') group by 1"):
        assert store.rows("select max(date) d from top where tour=?", [newest["tour"]])[0]["d"] == newest["d"] and str(newest["d"]) == store.meta["through"][newest["tour"]]["ranking"]
    assert store.meta["matches"] == json.loads((config.BASE / "recent" / "meta.json").read_text(encoding="utf-8"))["matches"]
    store.con.close()


def test_memory_leaves_program_files_out(monkeypatch):
    rollup = "Pss:  300000 kB\nPss_Anon:  204800 kB\nPss_File:  90000 kB\nPss_Shmem:  1024 kB\nShared_Clean: 5 kB\n"
    monkeypatch.setattr(live.Path, "read_text", lambda self, *a, **k: rollup)
    assert live.memory(1) == 201 and live.memory(1, 2) == 402
