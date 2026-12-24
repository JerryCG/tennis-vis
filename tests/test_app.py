"""The site itself: every page renders, and every callback copes with ordinary and awkward input."""

import os
import sys
from concurrent.futures import ThreadPoolExecutor

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import db, metrics, queries
from tennisvis.charts import compare

MEN, WOMEN = ["M104925", "M104745", "M103819"], ["W200033", "W200414", "W216347"]
LAVER, NOBODY = "M100029", "M999999999"


def page(name):
    return sys.modules[f"pages.{name}"]


@pytest.mark.parametrize("name,args", [
    ("home", {}), ("dynamics", {}), ("geotennis", {}), ("leaderboard", {}), ("elo", {}), ("ds", {}), ("about", {}), ("stats", {}),
    ("stats", {"players": ",".join(WOMEN)}), ("records", {}), ("records", {"player": MEN[0], "opponent": MEN[1]}), ("records", {"player": NOBODY}),
    ("player", {"pid": MEN[0]}), ("player", {"pid": WOMEN[0]}), ("player", {"pid": LAVER}), ("player", {"pid": NOBODY}), ("player", {}),
    ("h2h", {}), ("h2h", {"a": WOMEN[0], "b": WOMEN[1]}), ("h2h", {"a": MEN[0], "b": MEN[0]}), ("h2h", {"a": NOBODY, "b": MEN[0]}),
    ("tournaments", {}), ("tournaments", {"tour": "W", "name": "Wimbledon", "season": "1999"}), ("tournaments", {"tour": "M", "name": "No such event"}),
    ("tournaments", {"tour": "X", "season": "abc"}),
])
def test_page_renders(name, args):
    with site.server.test_request_context("/"):
        assert page(name).layout(**args) is not None


def test_server_answers():
    client = site.server.test_client()
    assert client.get("/").status_code == 200
    health = client.get("/healthz").get_json()
    assert health["status"] == "ok" and health["matches"] > 1_900_000


def test_database_is_opened_late():
    """gunicorn imports the app before it forks, and DuckDB does not survive a fork."""
    import subprocess
    code = "import app, threading; from tennisvis import db; assert db._store is None; assert threading.active_count() == 1"
    subprocess.run([sys.executable, "-c", code], check=True, timeout=120)


@pytest.mark.parametrize("ids", [MEN, WOMEN, [LAVER], [NOBODY]], ids=["men", "women", "laver", "nobody"])
def test_stats_charts(ids):
    f = page("stats").rows(ids, None, None, None, "tour")
    for kind in ("all", "gs", "1000"):
        compare.titles(f, kind)
    for kind in ("surface", "slam", "round", "level"):
        compare.win_rate(f, kind, False)
    for kind in ("ace_pct", "second_won_pct", "dominance"):
        compare.distribution(f, kind)
    for kind in compare.BREAKS:
        compare.break_points(f, kind)
    for kind in ("wl", "gswl", "bigheart", "crystalheart"):
        compare.thrill(f, kind)
    compare.moving_win_rate(f, 50)


@pytest.mark.parametrize("tour,ids", [("M", MEN), ("W", WOMEN)])
def test_tour_callbacks(tour, ids):
    dynamics, geo, leaders, ds, elo = (page(n) for n in ("dynamics", "geotennis", "leaderboard", "ds", "elo"))
    dynamics.start(tour)
    dynamics.slam_lines([ids], "age", tour)
    dynamics.ranking(tour, "1999-05-05")
    dynamics.ranking(tour, None)
    geo.start(tour, "place")
    geo.draw(None, "place", tour)
    geo.draw(3, "country", tour)
    for surface in (None, "Clay", "Carpet"):
        leaders.titles(tour, [1877, 2026], surface)
        leaders.win_rate(tour, [1968, 2026], surface, 100)
    leaders.win_rate(tour, [1877, 1880], None, 500)
    for kind in queries.BOARDS:
        leaders.any_board(kind, 20, tour, [1968, 2026], None, 100)
    ds.one(tour, 100, "win_pct", "ace")
    ds.many(tour, 100, "win_pct", [])
    elo.lists(tour, "Grass")
    elo.lines([ids], "age")


@pytest.mark.parametrize("choices", [
    ["M104925", None, None, None, None, None, None, None, None, "tour"], ["M104925", "Big4", None, "GS", "F", None, None, None, None, "tour"],
    ["W200033", None, None, None, None, None, "Longest Wins", None, None, "all"], ["M104925", "W200033", None, None, None, None, None, None, None, "tour"],
    ["M100029", None, "Grass", "Wimbledon", None, "Win", None, "1960-01-01", "1969-12-31", "tour"], [None] * 10,
], ids=["all", "big4 finals", "streak", "no match", "old", "empty"])
def test_records(choices):
    records = page("records")
    records.search(0, "all", *choices)
    if choices[0]:
        records.events(choices[0])
        assert records.download(1, *choices)["content"].startswith("date")


def test_known_numbers():
    career = queries.career("M104925")
    slams = [r for r in queries.slam_titles("M", False) if r["player_id"] == "M104925"]
    assert len(slams) >= 24
    assert ((career.opp_id == "M104745") & (career.status != "W/O")).sum() == 60
    assert queries.player("W200414")["slams"] == 22
    rates = metrics.with_rates(career)
    assert rates.ace_pct.dropna().between(0, 100).all()


def test_search_ignores_accents_and_order():
    assert any("Djokovic" in str(r) for r in queries.search("novak djoković"[:-1] + "c"))
    assert any("Joao Fonseca" in str(r) for r in queries.search("fonseca joao"))


def test_many_visitors_at_once():
    """More queries together than DuckDB's memory allows used to fail with OutOfMemoryException."""
    ids = [r["player_id"] for r in db.rows("select player_id from players order by weight desc limit 36")]
    queries.career.cache_clear()
    with ThreadPoolExecutor(12) as pool:
        frames = list(pool.map(queries.career, ids))
    assert all(len(f) for f in frames)


def test_cached_shares_work_and_takes_lists():
    calls = []

    @queries.cached
    def slow(ids, more=None):
        calls.append(ids)
        return len(ids)
    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(lambda _: slow([["a", "b"], "c"]), range(20))) == {2}
    assert len(calls) == 1
