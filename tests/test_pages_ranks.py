"""Dynamics and GeoTennis: what an address opens, ten rows first, colours that stay, and estimates that say so."""

import json
import os
import re
import sys

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import queries, ui
from tennisvis.charts.lines import lines
from tennisvis.config import OFFICIAL_END as OFFICIAL

TOURS = pytest.mark.parametrize("tour", ["M", "W"])


def page(name):
    return sys.modules[f"pages.{name}"]


def shown(name, **args):
    """The whole page as the browser gets it."""
    with site.server.test_request_context("/"):
        return json.loads(json.dumps(page(name).layout(**args).to_plotly_json(), default=lambda c: c.to_plotly_json() if hasattr(c, "to_plotly_json") else str(c)))


def parts(tree):
    if isinstance(tree, list):
        for x in tree:
            yield from parts(x)
    elif isinstance(tree, dict) and "props" in tree:
        yield tree["props"]
        yield from parts(tree["props"].get("children"))


def by_id(tree, name):
    return next(p for p in parts(tree) if p.get("id") == name)


@pytest.mark.parametrize("args", [
    {}, {"tour": "W"}, {"tour": "X"}, {"week": "2012-07-09"}, {"week": "garbage"}, {"week": "1066-10-14"}, {"week": "2999-01-01"}, {"players": "M104925,,W200033"}, {"players": ",,"}, {"players": "nobody"},
    {"view": "ranking", "show": "ranks", "count": "big", "by": "age"}, {"view": "x", "show": "x", "count": "x", "by": "x"}, {"unknown": "1"}])
def test_dynamics_opens_any_address(args):
    tree = shown("dynamics", **args)
    ids = [p["id"] for p in parts(tree) if isinstance(p.get("id"), str)]
    assert len(ids) == len(set(ids)) and {"race", "top100", "weeks", "careers"} <= set(ids)


@TOURS
def test_the_date_field_ends_with_the_newest_list(tour):
    dates = queries.list_dates(tour)
    field = by_id(shown("dynamics", tour=tour), "list-date")
    assert [str(field[k])[:10] for k in ("min_date_allowed", "max_date_allowed", "date")] == [str(dates[0]), str(dates[-1]), str(dates[-1])]


def test_a_chosen_week_is_the_week_of_the_whole_page():
    tree = shown("dynamics", week="2010-07-05")
    assert str(by_id(tree, "race")["data-week"])[:10] == str(by_id(tree, "list-date")["date"])[:10] == "2010-07-05"
    assert not by_id(shown("dynamics"), "race").get("data-week")      # the newest list is no choice: the race plays


@TOURS
def test_the_other_tour_keeps_a_chosen_week(tour):
    other, dynamics = "MW".replace(tour, ""), page("dynamics")
    newest = {t: queries.list_dates(t)[-1] for t in "MW"}
    day = dynamics.start(tour, "2010-07-05", str(newest[other]))[5:]
    assert str(day[0]) == "2010-07-05" and day[2] == newest[tour]
    assert dynamics.start(tour, str(newest[other]), str(newest[other]))[5] == newest[tour]
    assert dynamics.start(tour, "1066-10-14", str(newest[other]))[5] == queries.list_dates(tour)[0]


@TOURS
def test_ten_rows_first(tour):
    dynamics = page("dynamics")
    for box in (dynamics.ranking(tour, "2015-02-02"), dynamics.weeks_card(tour)[1]):
        props = list(parts(json.loads(json.dumps(box, default=lambda c: c.to_plotly_json() if hasattr(c, "to_plotly_json") else str(c)))))
        assert any("cut" in (p.get("className") or "").split() for p in props)
        assert any(re.match(r"Show all \d+ players", str(p.get("children"))) for p in props)
    rows = [p for p in parts(json.loads(json.dumps(dynamics.ranking(tour, "2015-02-02"), default=lambda c: c.to_plotly_json()))) if p.get("className") == "rest"]
    assert len(rows) == 90


def test_estimated_lists_say_so_once():
    ranking, newest = page("dynamics").ranking, queries.list_dates("M")[-1]
    assert "Official list of 8 Jun 2026" in str(ranking("M", str(OFFICIAL))) and "Estimated" not in str(ranking("M", str(OFFICIAL)))
    if newest > OFFICIAL:
        assert str(ranking("M", None)).count("Estimated") == 1 and "8 Jun 2026" in str(ranking("M", None))
        assert ui.how_sure() in str(ranking("M", None)) and "/about#estimated" in str(ranking("M", None))      # how sure it is, where it is read
        assert ui.how_sure(short=True) in str(page("latest").top_ten("M", "men"))
    assert "~" not in str(ranking("M", str(OFFICIAL)))
    assert "Estimated" not in str(ranking("W", None))


def test_players_keep_their_colours_in_both_views():
    slots = [None, "M104745", None, "W200033"]
    drawn = {p["id"]: p["slot"] for p in lines(players=",".join(p or "" for p in slots))["players"]}
    assert drawn == {"M104745": 2, "W200033": 4}      # men and women in one chart
    fig, key = page("dynamics").rank_lines(slots, "ranking")
    assert {t.name: t.line.color for t in fig.data} == {"Rafael Nadal": page("dynamics").theme.SERIES[1], "Serena Williams": page("dynamics").theme.SERIES[3]}
    assert "var(--s2)" in str(key[0]) and "var(--s4)" in str(key[1]) and not fig.layout.showlegend


def test_only_the_visible_view_is_drawn():
    import dash
    dynamics = page("dynamics")
    with pytest.raises(dash.exceptions.PreventUpdate):
        dynamics.slam_lines(["M104925"], "ranking", "year", "slams")
    with pytest.raises(dash.exceptions.PreventUpdate):
        dynamics.rank_lines(["M104925"], "titles")
    assert dynamics.rank_lines([], "ranking")[1] == []


@pytest.mark.parametrize("args,view", [({}, "place"), ({"view": "country"}, "country"), ({"tour": "W"}, "country"), ({"tour": "W", "view": "place"}, "country"), ({"tour": "X", "view": "moon"}, "place")])
def test_geotennis_opens_any_address(args, view):
    tree = shown("geotennis", region="World", date="2001-10-01", **args)
    chart, choice = by_id(tree, "geo-map"), by_id(tree, "geo-view")
    assert (chart["data-view"], choice["value"], chart["data-region"], chart["data-date"]) == (view, view, "World", "2001-10-01")
    assert choice["options"][0]["disabled"] is (args.get("tour") == "W")
    assert by_id(tree, chart["data-list"])["href"].endswith("#top100")      # the map puts its date into this link
