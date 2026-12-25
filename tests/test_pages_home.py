"""Home and Latest: what an address opens, and what the page of the news says and leads to."""

import json
import os
import re
import sys

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import live, queries, ui
from tennisvis.charts import network

HOME, LATEST = sys.modules["pages.home"], sys.modules["pages.latest"]
NADAL, SERENA, NOBODY = "M104745", "W200033", "M999999999"


def everything(part):
    """Every element of a page, as dicts."""
    found = json.loads(json.dumps(part, default=lambda x: x.to_plotly_json()))
    todo = [found]
    while todo:
        x = todo.pop(0)
        if isinstance(x, list):
            todo = x + todo
        elif isinstance(x, dict):
            x = x.get("props", x)
            yield x
            todo = [x.get("children"), *todo]


def words(part):
    return " ".join(c for x in everything(part) for c in (x.get("children") if isinstance(x.get("children"), list) else [x.get("children")]) if isinstance(c, str))


def opened(**given):
    """The tour and the period that Home shows for an address."""
    with site.server.test_request_context("/"):
        parts = {x["id"]: x for x in everything(HOME.layout(**given)) if isinstance(x.get("id"), str)}
    tour, era = parts["net-tour"]["value"], parts["net-era"]["value"]
    assert f"tour={tour}" in parts["network"]["data-src"] and f"era={era}" in parts["network"]["data-src"]
    return tour, era


def test_home_opens_what_the_address_says():
    assert opened() == ("M", "open") == opened(tour="X", era="then", who=NOBODY)
    assert opened(tour="W", era="all") == ("W", "all")
    assert opened(who=NADAL) == ("M", "open") == opened(who="wc")
    assert opened(who=SERENA) == ("W", "open") and opened(who=SERENA, tour="M") == ("M", "open")      # what the address says wins


@pytest.mark.parametrize("tour,name,old", [("M", "Rod Laver", False), ("M", "Don Budge", True), ("W", "Suzanne Lenglen", True)])
def test_home_finds_a_champion_of_any_time(tour, name, old):
    who = next(r["player_id"] for r in queries.slam_titles(tour, False) if r["name"] == name)
    assert (who in network.old_champions(tour)) is old
    assert opened(who=who) == (tour, "all" if old else "open")


def test_home_remembers_the_tour():
    with site.server.test_request_context("/"):
        assert any(x.get("className") == "tour-choice" for x in everything(HOME.layout()))


@pytest.fixture(scope="module")
def latest():
    with site.server.test_request_context("/latest"):
        return {x["id"]: x for x in everything(LATEST.layout()) if x.get("id") in ("men", "women", "champions", "upsets")}


def links(part):
    return [x["href"] for x in everything(part) if x.get("href")]


def test_latest_dates_both_top_tens(latest):
    """An estimated list says so and an official one is dated and leads to the ratings of today."""
    assert list(latest) == ["men", "women", "champions", "upsets"]
    estimated = live.meta()["through"]["M"].get("estimated ranking")
    men, women = words(latest["men"]), words(latest["women"])
    assert "official list" in women and "8 Jun 2026" in women and "/elo?tour=W" in links(latest["women"]) and "/dynamics?tour=W#top100" in links(latest["women"])
    assert "/dynamics?tour=M#top100" in links(latest["men"])
    assert ("estimated" in men and ui.day(estimated) in men and "/about#estimated" in links(latest["men"])) if estimated else "official list, 8 Jun 2026" in re.sub(" +", " ", men)
    for tour in ("men", "women"):
        rows = json.loads(next(x["data-json"] for x in everything(latest[tour]) if "data-json" in x))["rows"]
        assert len(rows) == 10 and [r["value"] for r in rows] == sorted((r["value"] for r in rows), reverse=True)


def test_latest_says_who_won_where_and_when(latest):
    news = queries.latest_champions(8)
    assert [h for h in links(latest["champions"]) if "season=" in h] == [ui.url("/tournaments", tour=r["tour"], name=r["name"], season=r["start"].year) for r in news]
    text = words(latest["champions"])
    assert all(r["champion"] in text and ui.day(r["start"])[:-5] in text for r in news)
    assert "Men’s Finals" not in text and "’s Slam" not in text       # a level only where the name does not say it
    surprises = queries.biggest_upsets(8)
    shares = [int(s) for s in re.findall(r"(\d+)%", words(latest["upsets"]))]
    assert len(shares) == 8 and shares == sorted(shares) and shares[-1] < 50 and "/elo#lead" in links(latest["upsets"])
    assert all(r["opp_name"] in words(latest["upsets"]) for r in surprises)
