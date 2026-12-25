"""Elo, Head to Head and DSTennis: what a visitor reads there."""

import json
import os
import re
import sys
from urllib.parse import unquote

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import queries

DJOKOVIC, NADAL, SWIATEK = "M104925", "M104745", "W216347"


def page(name):
    return sys.modules[f"pages.{name}"]


def build(name, **given):
    with site.server.test_request_context("/"):
        return page(name).layout(**given)


def words(x):
    """The text of a part of a page, in reading order."""
    return x if isinstance(x, str) else str(x) if isinstance(x, (int, float)) else " ".join(map(words, x)) if isinstance(x, (list, tuple)) else words(x.children) if getattr(x, "children", None) is not None else ""


def links(x):
    return [unquote(y.href) for y in x._traverse() if getattr(y, "href", None)]


def titles(x):
    return [words(y) for y in x._traverse() if type(y).__name__ == "H2"]


# ---- Head to Head ----

def test_two_players_in_order():
    found = build("h2h", a=DJOKOVIC, b=NADAL)
    assert titles(found)[:4] == ["Every meeting", "By their last ratings", "Elo ratings over time", "Careers side by side"]
    assert {"#meetings", f"/stats?players={DJOKOVIC},{NADAL}", f"/records?player={DJOKOVIC}&opponent={NADAL}", f"/records?player={DJOKOVIC}&opponent={NADAL}&surface=Clay", f"/h2h?a={NADAL}&b={DJOKOVIC}", "/elo#lead", "/elo#how"} <= set(links(found))
    assert "Olympics, July 2024" in words(found)
    assert next(x for x in found._traverse() if getattr(x, "id", None) == "meetings")


def test_the_score_adds_up():
    f = queries.career(DJOKOVIC)
    f = f[(f.opp_id == NADAL) & (f.status != "W/O")]
    assert queries.rivalries(((DJOKOVIC, NADAL), (NADAL, DJOKOVIC))) == {(DJOKOVIC, NADAL): (31, 29), (NADAL, DJOKOVIC): (29, 31)}
    assert (int(f.won.sum()), int((~f.won).sum())) == (31, 29)
    rows = page("h2h").meetings(f, "A", "B")._traverse()
    assert re.search(r"31-29", " ".join(words(x) for x in rows if type(x).__name__ == "Td"))


def test_only_active_players_play_today():
    h2h, year = page("h2h"), page("h2h").dt.date.today().year
    for last, title in ((year, "Who would win today?"), (year - 5, "By their last ratings")):
        both = [{**queries.player(p), "last_season": last} for p in (DJOKOVIC, NADAL)]
        assert titles(h2h.chance(*both)) == [title]
    assert h2h.chance(queries.player("W225712"), queries.player("WL-anita-kanter"))      # enough rated matches, long ago


def test_no_names_yet():
    found = build("h2h")
    assert titles(found) == ["Great rivalries"] and len([x for x in links(found) if x.startswith("/h2h?a=")]) == 16
    assert "Choose two different players." not in words(found) and "Choose two different players." in words(build("h2h", a=DJOKOVIC, b=DJOKOVIC))
    assert all(sum(score) >= 13 for pairs in page("h2h").GREAT.values() for score in queries.rivalries(pairs).values())


def test_the_likely_opponents_come_first():
    h2h = page("h2h")
    first = h2h.options(DJOKOVIC)
    assert first[0]["value"] == NADAL and "60 meetings" in words(first[0]["label"]) and len({x["value"] for x in first}) == len(first)
    assert [x["value"] for x in h2h.opponents(DJOKOVIC, None)] == [x["value"] for x in first] and all(x["value"][0] == "W" for x in h2h.options(SWIATEK))


def test_other_tours_and_names():
    assert "Men and women have separate tours. Here is Iga Swiatek against her main rival." in words(build("h2h", a=SWIATEK, b=DJOKOVIC))
    same = words(build("h2h", a="W225712", b="WL-anita-kanter"))
    assert "Anita Kanter (from 1953) and Anita Kanter (from 1949) have never played each other" in same and "None" not in same


# ---- Elo ----

def test_ten_rows_then_twenty():
    elo = page("elo")
    for shown in (10, 20):
        now, best = (json.loads(x)["rows"] for x in elo.lists("W", "Clay", shown)[:2])
        assert len(now) == len(best) == shown and [r["value"] for r in best] == sorted((r["value"] for r in best), reverse=True)


def test_elo_reads_its_address():
    def read(**given):
        found = {str(getattr(x, "id", None)): x for x in build("elo", **given)._traverse()}
        return found["elo-tour"].value, found["elo-surface"].value, found["elo-rows"].data, next(x.value for i, x in found.items() if "'elo'" in i), found["elo-by"].value
    assert read(tour="W", surface="Clay", show="20", players=f"{SWIATEK},{DJOKOVIC}", by="age") == ("W", "Clay", 20, [SWIATEK], "age")
    assert read(players=SWIATEK)[0] == "W"      # the players say which tour
    tour, surface, shown, who, by = read(tour="?", surface="Ice", show="999", players="nobody", by="?")
    assert (tour, surface, shown, by) == ("M", "All", 10, "date") and DJOKOVIC in who
    found = build("elo")
    assert {"lead", "how"} <= {str(getattr(x, "id", None)) for x in found._traverse()} and "/h2h" in links(found)


# ---- DSTennis ----

@pytest.mark.parametrize("tour", "MW")
@pytest.mark.parametrize("least", [50, 100, 200, 300])
def test_yes_means_what_was_asked(tour, least):
    """The answers begin with yes, so the lines must rise, and fall where the question says that something hurts."""
    ds = page("ds")
    for text, y, x in ds.ASK:
        f = ds.data(tour, least).dropna(subset=[y, x])
        slope = ds.ols(f[y].to_numpy(float), f[[x]].to_numpy(float))[0][1]
        assert (slope < 0) == ("hurt" in text), text


def test_every_factor_is_in_one_group():
    ds = page("ds")
    assert sorted(k for keys in ds.GROUPS.values() for k in keys) == sorted(ds.MEASURES)
    assert [ds.answer(*x) for x in ((.9, True), (.2, True), (.05, True), (.05, False), (.01, True))] == ["Yes, closely.", "Yes.", "A little.", "Hardly.", "Hardly."]
    assert [ds.answer(*x, True) for x in ((.9, True), (.2, True), (.05, True), (.05, False))] == ["Closely, but in opposite directions.", "Yes, in opposite directions.", "A little, in opposite directions.", "Hardly."]
    none = ds.many("M", 100, "win_pct", [[] for _ in ds.GROUPS])
    assert "at least one factor" in none[0].layout.annotations[0].text and none[3] is None


def test_the_page_explains_itself():
    found = words(build("ds"))
    assert "not causes" in found
    options = next(x for x in build("ds")._traverse() if getattr(x, "id", None) == "ds-min").options
    assert all(o["label"].endswith("matches with statistics") for o in options)
    note = words(page("ds").one("M", 100, "win_pct", "dominance")[2])
    assert "the share of return points won, divided by the share of service points lost" in note and "Robust standard error" in note
    for tour, year in (("M", "1991"), ("W", "2003")):        # said openly, not only in the fold
        first = words(page("ds").one(tour, 100, "win_pct", "dominance")[2][0])
        assert year in first and "Careers that began earlier are shown in part." in first


@pytest.mark.parametrize("y,x,said", [("return_won", "height", "opposite"), ("win_pct", "log_rank", "Yes, closely."), ("win_pct", "dominance", "Yes, closely.")])
def test_a_line_that_falls_is_not_a_plain_yes(y, x, said):
    """More height goes with fewer return points. A smaller number is a better ranking, so there a falling line is a yes."""
    assert said in words(page("ds").one("M", 100, y, x)[3])
