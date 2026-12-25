"""The feeds of the moving charts: right numbers, small answers, and nothing accepted that they do not know."""

import gzip
import json
import os
import re
import sys
from collections import Counter

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import feeds, queries
from tennisvis.charts import theme
from tennisvis.config import ROOT


def get(path):
    return site.server.test_client().get(path)


@pytest.mark.parametrize("path", ["race?tour=X", "race?tour=", "race?tour=MW", "race?year=1", "map?tour=X", "map?day=1", "network?tour=X", "network?era=zz", "network?foo=1",
                                  "lines?tour=X", "lines?by=month", "lines?count=few", "lines?other=1", "search?x=1"])
def test_feeds_refuse_nonsense(path):
    assert get("/feed/" + path).status_code == 400


def test_feed_addresses():
    with site.server.test_request_context("/"):
        address = feeds.url("race", tour="M")
    assert "immutable" in get(address).headers["Cache-Control"]
    assert "immutable" not in get("/feed/race?tour=M").headers["Cache-Control"]
    assert get("/feed/nothing").status_code == 404
    assert get("/feed/search?q=" + "a" * 5000).status_code == 200


@pytest.mark.parametrize("tour", ["M", "W"])
def test_race(tour):
    """The race is small, in order, and says the same as the ranking table."""
    answer = get(f"/feed/race?tour={tour}")
    data = answer.get_json()
    assert len(gzip.compress(answer.data)) < 150_000
    days = [day for day, _ in data["lists"]]
    assert days == sorted(set(days)) and all(d % 7 == 0 for d in days) and data["from"] in days
    for _, flat in data["lists"]:
        points = flat[1::2]
        assert len(points) >= 12 and points == sorted(points, reverse=True) and len(set(flat[::2])) == len(points)
    assert {land for _, land, _ in data["players"]} <= set(data["lands"]) and {slot for slot, _ in data["lands"].values()} == set(range(1, 9))
    newest = [data["players"][i][2] for i in data["lists"][-1][1][:20:2]]
    assert set(newest) == {r["player_id"] for r in queries.ranking(tour, queries.list_dates(tour)[-1], 10)}


def test_race_colours():
    """Eight countries have a colour of their own, and a country never shares one with its usual neighbour."""
    slots = sys.modules["tennisvis.charts.race"].slots
    big = ["USA", "ESP", "GER", "FRA", "SUI", "RUS", "SRB", "GBR"]
    out = slots([big] * 50 + [["USA", "BRA", "ESP"]] * 5)
    assert sorted(out[c] for c in big) == list(range(1, 9)) and out["BRA"] not in (out["USA"], out["ESP"])


@pytest.mark.parametrize("tour", ["M", "W"])
@pytest.mark.parametrize("era", ["open", "all"])
def test_network(tour, era):
    answer = get(f"/feed/network?tour={tour}&era={era}")
    d = answer.get_json()
    assert len(answer.data) < 40_000
    for who, slam, season, month, rival, _ in d["wins"]:
        assert 0 <= who < len(d["people"]) and slam in range(4) and month in range(12)
        assert d["first"] <= season <= d["last"] and -1 <= rival < len(d["rivals"])


def test_big_three():
    d = get("/feed/network?tour=M&era=open").get_json()
    n = Counter(d["people"][w[0]][1] for w in d["wins"])
    assert {k for k, v in n.items() if v >= 20} == {"Novak Djokovic", "Rafael Nadal", "Roger Federer"}


def test_lines():
    from tennisvis.charts.lines import lines, short_names
    d = lines("M", "M103819,nobody,M104925,M104745")
    assert [(p["short"], p["slot"]) for p in d["players"]] == [("Federer", 1), ("Djokovic", 3), ("Nadal", 4)]     # the colour belongs to the place in the picker
    assert len(d["players"][0]["t"]) == 20 and d["players"][0]["t"] == sorted(d["players"][0]["t"])
    assert all(len(p["t"]) == len(p["e"]) == len(p["y"]) and p["t"][-1] <= p["end"] for p in d["players"])
    assert short_names(["Serena Williams", "Venus Williams", "Juan Martin del Potro"]) == ["S. Williams", "V. Williams", "del Potro"]
    for path in ("tour=M&players=M104925,M103819&by=age&count=big", "tour=W&players=W200033,nobody&count=all", "tour=M"):
        assert get("/feed/lines?" + path).status_code == 200


@pytest.mark.parametrize("tour", ["M", "W"])
def test_map(tour):
    d = get(f"/feed/map?tour={tour}").get_json()
    days = [r[0] for r in d["lists"]]
    assert days == sorted(set(days)) and d["places"] is (tour == "M")
    for _, ids, ranks, points, *guesses in d["lists"]:
        assert 80 <= len(ids) <= 102 and len(set(ids)) == len(ids) and max(ids) < len(d["players"])
        assert (ranks == 0 or len(ranks) == len(ids)) and (points == 0 or len(points) == len(ids))
        assert not guesses or tour == "M"
    known = [p for p in d["players"] if len(p) > 3]
    assert all(-180 <= p[3] <= 180 and -60 <= p[4] <= 75 and p[5] for p in known) and (len(known) > 1000) is (tour == "M")
    shapes = json.loads((ROOT / "assets/geo/world.json").read_text(encoding="utf-8"))["objects"]["countries"]["geometries"]
    names = {g.get("id") or g["properties"]["name"] for g in shapes}
    for code, _, shape in d["countries"]:
        assert shape in names or code in {"TCH", "YUG", "SCG", "URS"}, code       # only countries that no longer exist


def test_every_country_has_a_flag():
    from tennisvis import db
    from tennisvis.countries import NAMES
    codes = {r["ioc"] for r in db.rows("select distinct ioc from players where ioc is not null")} | set(NAMES) | {"none"}
    assert not {c for c in codes if not (ROOT / f"assets/flags/{c}.svg").exists()}


def test_both_sessions_have_every_colour():
    nights = [n for n, _ in theme.pairs()]
    assert len(nights) == len(set(nights))      # the browser finds the day colour by the night one
    head = theme.head()
    assert head.count("--ink:") == 2 and head.count("--s8:") == 2
    used = set()
    for f in [*(ROOT / "assets").glob("*.css"), *(ROOT / "assets").glob("*.js")]:
        if not f.name.startswith("00-"):
            text = f.read_text(encoding="utf-8")
            assert "innerHTML" not in re.sub(r"play\.innerHTML = '<svg", "", text), f"{f.name}: text from data must go in with textContent"
            used |= set(re.findall(r"url\([\"']?(https?://[^\"')]+)", text))
    assert not used       # nothing loads from another site


def test_the_clock_of_the_timeline():
    """Every frame counts only the time since the last one. This statement once slid into the comment before it, and a year of the race took one second."""
    script = (ROOT / "assets" / "10-core.js").read_text(encoding="utf-8")
    code = re.sub(r"(?m)(?<!:)//.*$", "", script)
    assert re.search(r"const dt = [^;]*now - before[^;]*;\s*before = now;", code)
