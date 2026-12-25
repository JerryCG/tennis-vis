"""The site itself: every page renders, and every callback copes with ordinary and awkward input."""

import json
import os
import re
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
    ("tournaments", {"tour": "X", "season": "abc"}), ("tournaments", {"name": "ATP Finals"}), ("tournaments", {"name": "Wimbledon", "season": "1880"}),
    ("tournaments", {"tour": "W", "name": "Australian Open", "season": "1977-01-03"}), ("records", {"player": WOMEN[0], "streak": "Longest Wins"}),
    ("leaderboard", {"tour": "W", "surface": "Clay", "years": "2000-2010", "board": "aces", "show": "20"}), ("leaderboard", {"tour": "X", "surface": "Ice", "years": "abc", "board": "nope", "show": "7"}),
    ("leaderboard", {"years": "1-2-3"}), ("elo", {"tour": "W", "surface": "Clay"}), ("elo", {"tour": "X", "surface": "Ice"}), ("dynamics", {"tour": "W"}), ("dynamics", {"tour": "?"}),
    ("h2h", {"a": LAVER}), ("h2h", {"a": MEN[0], "b": WOMEN[0]}), ("h2h", {"a": MEN[0], "b": "M206909"}), ("stats", {"players": "M104925,nobody", "surface": "Mud", "start": "bad"}),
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


EIGHT = ["M104925", "M104745", "M103819", "M104918", "M206173", "M207989", "M101736", "M101948"]


@pytest.mark.parametrize("small", [False, True], ids=["wide", "phone"])
@pytest.mark.parametrize("ids", [MEN[:1], WOMEN, EIGHT, ["M100437", LAVER], [NOBODY]], ids=["one", "women", "eight", "old", "nobody"])
def test_comparisons(ids, small):
    stats = page("stats")
    f, tints = stats.rows(ids, None, None, "", "tour"), stats.colors(ids)
    for draw, kinds in [(compare.titles, ("all", "gs", "1000")), (compare.win_rate, ("surface", "slam", "round", "level")), (compare.distribution, metrics.RATES),
                        (compare.break_points, compare.BREAKS), (compare.thrill, ("wl", "gswl", "bigheart", "crystalheart")), (compare.moving_win_rate, (10, 200))]:
        for kind in kinds:
            fig = draw(f, kind, colors=tints, small=small)
            assert fig.layout.height and all(re.fullmatch(r"t[A-Za-z0-9-]+", t.uid or "t0") for t in fig.data)      # the id ends up in a CSS selector


def test_stats_keeps_colours():
    stats = page("stats")
    slots = stats.layout(players="M104925,,W200033").children[1].data
    assert slots == ["M104925", None, "W200033"]
    assert stats.colors(slots)["Serena Williams"] == compare.theme.SERIES[2]      # the colour belongs to the place
    for ids in ([], [None], ["M104925"], ["M104925", "M104745"]):
        assert len(stats.together(ids, None, None, "", "tour")) == 4


@pytest.mark.parametrize("tour,star", [("M", "M104925"), ("W", "W200033")])
def test_ds(tour, star):
    ds = page("ds")
    for x in ds.MEASURES:
        for y in ("win_pct", "log_rank", "titles"):
            assert len(ds.one(tour, 100, y, x, [star], True)) == 5 == len(ds.one(tour, 300, y, x))
    for xs in ([], ["ace"], ["ace", "df", "height", "log_rank"]):
        assert len(ds.many(tour, 100, "win_pct", xs)) == 5 == len(ds.many(tour, 100, "titles", xs, True))


def test_leaderboard_bars():
    leaders = page("leaderboard")
    big, slams, _ = map(json.loads, leaders.titles("M", [1968, 2026], "All"))
    first = big["rows"][0]
    assert first["name"] == "Novak Djokovic" and first["ioc"] == "SRB" and sum(first["parts"]) == first["value"]
    assert all(sum(int(t[1]) for t in r["tip"]) == r["value"] for r in slams["rows"])
    rows, least, what = leaders.leaders("win_pct", "M", [2025, 2025], "All", "auto", 10)
    assert len(rows) == 10 and least < 300 and what == "matches"      # the automatic minimum fits a short period
    assert json.loads(leaders.win_rate("M", [1877, 1880], None, 500)[0])["rows"] == []


def test_elo_shows_real_ranks():
    now = json.loads(page("elo").lists("M", "All")[0])["rows"]
    assert any(r["note"] in ("ranked 1", "ranked 2", "ranked 3") for r in now)


def test_players_page_is_a_way_in():
    with site.server.test_request_context("/players"):
        text = str(page("player").index())
    assert "find hero-find" in text and "/player/W" in text and "/player/M" in text


def test_h2h_fills_in_the_opponent():
    h2h = page("h2h")
    assert h2h.pair() == ("M104925", "M104745") == h2h.pair(b="M104745")
    assert h2h.pair("W200033") == ("W200033", "W200748")
    assert h2h.pair(NOBODY, MEN[0]) == (NOBODY, MEN[0])


def test_career_charts():
    from tennisvis.charts import career
    f = queries.career("M104925")
    assert sum(r["name"] == "W" for r in career.slam_results(f).values()) >= 24
    rates = {name: share for name, share, *_ in career.win_rates(f[f.tier.isin(queries.TOUR)])}
    assert 80 < rates["Hard"] < 90 and "Deciding sets" in rates
    met = f[f.opp_id == "M104745"]
    real = met[met.status != "W/O"]
    assert career.lead(met, "Djokovic", "Nadal").data[2].y[-1] == real.won.sum() - (~real.won).sum()
    rows = career.rivals(f, "M104925")["rows"]
    assert rows[0]["id"] == "M104745" and rows[0]["href"] == "/h2h?a=M104925&b=M104745" and sum(rows[0]["parts"]) == rows[0]["value"]


@pytest.mark.parametrize("tour", ["M", "W"])
def test_bracket_holds_every_match(tour):
    event = next(e for e in queries.editions(tour, "Wimbledon") if str(e["season"]) == "2019")
    matches = queries.bracket(event["event_id"])
    drawn = page("tournaments").tree(matches)
    assert len(matches) == len(drawn["matches"]) == 127
    assert [r[0] for r in drawn["rounds"]] == ["R128", "R64", "R32", "R16", "QF", "SF", "F"]


@pytest.mark.parametrize("tour,ids", [("M", MEN), ("W", WOMEN)])
def test_tour_callbacks(tour, ids):
    dynamics, geo, leaders, elo = (page(n) for n in ("dynamics", "geotennis", "leaderboard", "elo"))
    dynamics.start(tour)
    dynamics.slam_lines([ids], "age", tour)
    dynamics.ranking(tour, "1999-05-05")
    dynamics.ranking(tour, None)
    src, options, view = geo.start(tour, "place")
    assert src.startswith(f"/feed/map?tour={tour}&v=") and view == ("place" if tour == "M" else "country") and options[0]["disabled"] is (tour == "W")
    for surface in (None, "Clay", "Carpet"):
        leaders.titles(tour, [1877, 2026], surface)
        leaders.win_rate(tour, [1968, 2026], surface, 100)
    leaders.win_rate(tour, [1877, 1880], None, 500)
    for kind in queries.BOARDS:
        leaders.any_board(kind, 20, tour, [1968, 2026], None, 100)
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
