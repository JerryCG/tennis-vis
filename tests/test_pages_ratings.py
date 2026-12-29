"""Elo, Head to Head and DSTennis: what a visitor reads there."""

import json
import os
import re
import sys
from urllib.parse import parse_qsl, unquote

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import queries, ui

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
    assert titles(found)[:4] == ["Every meeting", "Who would win, by their last ratings?", "Elo ratings over time", "Careers side by side"]
    assert {"#meetings", f"/stats?players={DJOKOVIC},{NADAL}", f"/records?player={DJOKOVIC}&opponent={NADAL}", f"/records?player={DJOKOVIC}&opponent={NADAL}&surface=Clay", f"/h2h?a={NADAL}&b={DJOKOVIC}", "/elo#lead", "/elo#how"} <= set(links(found))
    assert "Olympics, Jul 2024" in words(found)
    assert next(x for x in found._traverse() if getattr(x, "id", None) == "meetings")


def test_the_score_adds_up():
    f = queries.career(DJOKOVIC)
    f = f[(f.opp_id == NADAL) & (f.status != "W/O")]
    assert queries.rivalries(((DJOKOVIC, NADAL), (NADAL, DJOKOVIC))) == {(DJOKOVIC, NADAL): (31, 29), (NADAL, DJOKOVIC): (29, 31)}
    assert (int(f.won.sum()), int((~f.won).sum())) == (31, 29)
    rows = page("h2h").meetings(f, "A", "B")._traverse()
    assert re.search(r"31-29", " ".join(words(x) for x in rows if type(x).__name__ == "Td"))


# Finished rivalries, as the tours count them. Laver and Rosewall met mostly as professionals, outside the old Grand Slams.
KNOWN = {("M104925", "M104745"): (31, 29), ("M104925", "M103819"): (27, 23), ("M104745", "M103819"): (24, 16), ("M101948", "M101736"): (20, 14), ("M101414", "M101222"): (25, 10), ("M100437", "M100581"): (7, 7),
         ("M100029", "M100016"): (93, 70), ("W200033", "W200748"): (19, 12), ("W200003", "W200079"): (12, 13), ("W200748", "W200001"): (10, 11), ("W200414", "W200293"): (9, 9), ("W200293", "W200259"): (43, 37)}


def test_the_scores_everybody_knows():
    found = queries.rivalries(tuple(KNOWN))
    for two, score in KNOWN.items():
        a, b = (queries.player(p)["name"] for p in two)
        assert found[two] == score, (a, b, found[two])


@pytest.mark.parametrize("a,b", [*KNOWN, ("M206173", "M207989"), ("W216347", "W214544")], ids=lambda p: p)
def test_every_number_opens_its_matches(a, b):
    """The score in the header, in the great rivalries and on the profiles is one number, and each link to Records Search opens exactly the matches behind it."""
    f = queries.career(a)
    real = f[(f.opp_id == b) & f.scored]
    whole = (int(real.won.sum()), int((~real.won).sum()))
    assert queries.rivalries(((a, b),))[a, b] == whole and not (real.status == "W/O").any() and not real.tier.isin(["E", "J"]).any()
    body, checked = build("h2h", a=a, b=b), 0

    def opened(href):
        given = dict(parse_qsl(href.split("?")[1]))
        g = queries.records(given["player"], given["opponent"], given.get("surface"), given.get("event"), given.get("round"), level=given.get("level", "tour"))
        g = g[g.status != "W/O"]
        return int(g.won.sum()), int((~g.won).sum())
    for part in next(x for x in body._traverse() if getattr(x, "className", None) == "hh-cuts").children:
        if getattr(part, "href", None):
            assert re.findall(r"\d+", words(part)) == [str(n) for n in opened(part.href)], part.href
            checked += 1
    assert checked > 2 and opened(next(x for x in links(body) if x.startswith("/records?") and not re.search("surface|event|round", x))) == whole


def test_meetings_that_do_not_count_say_so():
    """Alcaraz won their first match, a Challenger in 2019. The list has it, the score has not."""
    said = words(build("h2h", a="M206173", b="M207989"))
    f = queries.career("M206173")
    f = f[f.opp_id == "M207989"]
    assert len(f) == f.scored.sum() + 1 and "Plus one Challenger match, won by Carlos Alcaraz." in said and said.count("Challenger, not counted") == 1 and f"{f.scored.sum()} meetings" in said
    assert "Plus one walkover." in words(build("h2h", a=NADAL, b="M103819")) and "not counted" not in words(build("h2h", a="W214981", b="W214544")).split("Every meeting")[0]
    assert "were below tour level." in words(build("h2h", a="W200003", b="W200079"))


def test_only_active_players_play_today():
    """A player plays if there was a match in the year before the newest result. Kvitova and Halep stopped in 2025."""
    h2h, newest = page("h2h"), queries.dt.date.fromisoformat(queries.live.newest("M"))
    for days, title in ((300, "Who would win now?"), (400, "Who would win, by their last ratings?")):
        both = [{**queries.player(p), "last_date": newest - queries.dt.timedelta(days=days)} for p in (DJOKOVIC, NADAL)]
        assert titles(h2h.chance(*both)) == [title]
    assert not queries.playing(queries.player(NADAL)) and queries.playing(queries.player("M206173"))
    assert h2h.chance(queries.player("W225712"), queries.player("WL-anita-kanter"))      # enough rated matches, long ago


def test_a_place_says_how_sure_it_is():
    h2h = page("h2h")
    one = {**queries.player("M206173"), "rank_now": 2, "rank_kind": "official"}
    assert h2h.standing(one) == f"No. 2 on {ui.official_end('M')}" and h2h.standing({**one, "rank_kind": "estimated"}).endswith("(estimated)") and h2h.standing({**one, "rank_now": None}).startswith("2018 to ")
    assert "our lists begin in 1987" in words(build("h2h", a="W200293", b="W200259")) and "the lists began" not in words(build("h2h", a="W200293", b="W200259"))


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


def test_elo_names_the_surface_and_the_newest_result():
    for tour in "MW":
        note, best, now, ever = page("elo").lists(tour, "Clay", 10)[4:]
        assert (now, ever) == ("Strongest now on clay", "Highest ratings ever on clay") and best.endswith(".")
        day, tours = queries.live.newest(tour), queries.live.meta()["through"][tour]["tour"]
        assert f"Results through {ui.day(day)}{', Challengers included' if day > tours else ''}." in words(note)
    assert page("elo").lists("M", "All", 10)[6] == "Strongest now"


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
