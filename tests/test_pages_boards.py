"""Leaderboard and Tournaments: what the addresses ask for, and what the two pages say about it."""

import datetime as dt
import json

import pytest
from test_app import page, site, texts

from tennisvis import queries

NOW = dt.date.today().year
ALL = [1877, NOW]


def parts(node):
    """Every component of a page, with those inside it."""
    if isinstance(node, (list, tuple)):
        return [p for n in node for p in parts(n)]
    return [node, *parts(getattr(node, "children", None))] if hasattr(node, "to_plotly_json") else []


def values(layout):
    return {p.id: getattr(p, "value", None) for p in parts(layout) if isinstance(getattr(p, "id", None), str)}


def links(node):
    return {" ".join(texts(p)): p.href for p in parts(node) if getattr(p, "href", None)}


# ---- Leaderboard ----

def board(kind, tour="M", years=ALL, surface="All", level=None, least="auto", n=10):
    names = ("data", "title", "about", "notes", "next", "no_surface", "no_level", "no_least", "no_near", "near", "clears")
    out = dict(zip(names, page("leaderboard").board(kind, tour, list(years), surface, level, least, n), strict=True))
    return out | {"rows": json.loads(out["data"])["rows"], "notes": " ".join(texts(out["notes"]))}


def leaderboard(**args):
    return values(page("leaderboard").layout(**args))


def test_leaderboard_opens_on_grand_slams_of_all_years():
    chosen = leaderboard()
    assert (chosen["lb-kind"], chosen["lb-tour"], chosen["lb-years"], chosen["lb-span"]) == ("slams", "M", ALL, f"1877-{NOW}")
    first = board("slams")
    assert first["title"] == "Most Grand Slam titles" and first["about"] == "Men, all years since 1877"
    assert (first["rows"][0]["name"], first["rows"][0]["value"]) == ("Novak Djokovic", 24)
    top = [r["id"] for r in first["rows"][:5]]
    assert links(first["next"])["Compare the first five"] == "/stats?players=" + ",".join(top)


def test_leaderboard_reads_old_and_wrong_addresses():
    old = leaderboard(tour="W", board="aces", years="2000-2010", surface="Clay", show="20", least="200")
    assert (old["lb-tour"], old["lb-kind"], old["lb-years"], old["lb-surface"], old["lb-n"], old["lb-least"], old["lb-span"]) == ("W", "aces", [2000, 2010], "Clay", 20, "200", "other")
    wins = leaderboard(board="slam_wins")
    assert (wins["lb-kind"], wins["lb-level"]) == ("wins", "GS")
    wrong = leaderboard(tour="X", board="nope", years="soon", surface="Ice", level="Moon", show="7", least="5")
    assert (wrong["lb-tour"], wrong["lb-kind"], wrong["lb-years"], wrong["lb-surface"], wrong["lb-level"], wrong["lb-n"], wrong["lb-least"]) == ("M", "slams", ALL, "All", None, 10, "auto")


@pytest.mark.parametrize("tour", ["M", "W"])
def test_every_board_has_bars_and_words(tour):
    boards = page("leaderboard")
    for kind in boards.BOARDS:
        b = board(kind, tour)
        amounts = [r["value"] for r in b["rows"]]
        assert len(amounts) >= 9 and amounts == sorted(amounts, reverse=True) and all(amounts), kind
        assert b["title"] and b["about"].startswith("Men, " if tour == "M" else "Women, ") and b["no_near"]
        assert b["no_level"] == (kind in boards.FIXED) and b["no_surface"] == (kind == "weeks")
    for level in boards.LEVELS:
        assert board("wins", tour, level=level)["rows"], level


def test_titles_agree_between_the_boards():
    """The Grand Slam titles of the title board, and all titles counted at the level Grand Slams."""
    for tour in "MW":
        for surface in ("All", "Grass"):
            a, b = board("slams", tour, surface=surface), board("titles", tour, surface=surface, level="GS")
            assert [r["value"] for r in a["rows"][:8]] == [r["value"] for r in b["rows"][:8]]


@pytest.mark.parametrize("tour", ["M", "W"])
def test_weeks_at_the_top_of_some_years(tour):
    """Decades add up to the whole, and no player leads for more weeks than a year has."""
    whole = {r["player_id"]: r for r in queries.weeks_at_top(tour)}
    decades = [r for y in range(1970, NOW + 10, 10) for r in queries.weeks_at_top(tour, y, y + 9)]
    for pid, r in whole.items():
        assert abs(sum(d["n"] for d in decades if d["player_id"] == pid) - r["n"]) <= 2
    assert all(r["n"] <= 53 for r in queries.weeks_at_top(tour, 2015, 2015))
    if tour == "M":
        assert whole["M104925"]["official"] == 428 and whole["M103819"]["official"] == 310
    else:
        assert whole["W200414"]["official"] == 377


def test_leaderboard_says_what_it_shows():
    assert board("wins", "W", (2000, 2010), "Clay", "GS")["about"] == "Women, at Grand Slams, on clay, 2000 to 2010"
    assert board("win_pct", years=(1968, NOW))["about"] == "Men, Open Era, at least 300 matches"
    assert "22 April 1968" in board("wins", years=(1968, NOW))["notes"]
    assert "8 June 2026" in board("weeks")["notes"] and "1987" in board("weeks", "W")["notes"]


def test_an_empty_board_offers_a_way_out():
    early, strict = board("hours", years=(1877, 1900)), board("wins", surface="Carpet", years=(2023, 2025))
    assert early["rows"] == [] and not early["no_near"] and early["clears"] == "years" and "1991" in early["data"]
    assert strict["rows"] == [] and strict["near"]
    assert board("win_pct", years=(2026, 2026), least="500")["clears"] == "least"


# ---- Tournaments ----

def tournament(tour="M", name=None, season=None):
    with site.server.test_request_context("/tournaments"):
        return page("tournaments").layout(tour=tour, name=name, season=season)


def title(layout):
    return next(" ".join(texts(p)) for p in parts(layout) if type(p).__name__ == "H1")


@pytest.mark.parametrize("tour", ["M", "W"])
def test_tournaments_open_on_the_newest_grand_slam(tour):
    newest = max(({"name": n} | queries.editions(tour, n)[0] for n in queries.SLAMS), key=lambda e: e["start"])
    shown = tournament(tour)
    assert title(shown) == f"{newest['name']} {newest['season']}"
    assert newest["champion"] in texts(shown)


def test_a_final_leads_to_its_players():
    shown = tournament("M", "Wimbledon", "2008")
    ways = links(shown)
    assert ways["Compare the finalists"] == "/stats?players=M104745,M103819"
    assert ways["All 40 meetings"] == "/h2h?a=M104745&b=M103819#meetings" and "24-16" in texts(shown)
    assert ways["Most Grand Slam titles"] == "/leaderboard?tour=M&board=slams"
    assert {f"/tournaments?tour=M&name=Wimbledon&season={y}" for y in (2007, 2009)} <= set(ways.values())


def test_meetings_agree_with_head_to_head():
    for a, b in (("M104745", "M103819"), ("W200033", "W200748"), ("M100437", "M100284")):
        f = queries.career(a)
        met = f[(f.opp_id == b) & (f.status != "W/O")]
        assert queries.meetings(a, b) == {"won": int(met.won.sum()), "lost": int((~met.won).sum())}


def test_other_tour_keeps_the_event():
    """Men and women have some events under different names."""
    find = page("tournaments").find
    assert find("W", "ATP Finals", "2019")[1] == "WTA Finals" and find("M", "WTA Finals", "2019")[1] == "ATP Finals"
    assert find("W", "Canada Masters", "2019")[1] == "Canadian Open"
    assert find("M", "Wimbledon", "1999")[:2] == ("M", "Wimbledon") and find("M", "Wimbledon", "1999")[4] == 0


def test_a_missing_edition_is_never_replaced_silently():
    none = tournament("W", "Halle", "2024")
    words = " ".join(texts(none))
    assert title(none) == "Halle 2024" and "no women’s edition" in words and "Women’s tournaments at that time" in words
    assert links(none)["The men’s Halle 2024"] == "/tournaments?tour=M&name=Halle&season=2024"
    assert "We have no men’s Wimbledon of 2020. Here is 2021, the nearest." in texts(tournament("M", "Wimbledon", "2020"))
    unknown = " ".join(texts(tournament("M", "No such event")))
    assert "no tournament of that name" in unknown and "Champion" in unknown


def test_champions_are_all_there():
    editions = queries.editions("W", "Roland Garros")
    shown = tournament("W", "Roland Garros", "2020")
    assert [texts(p) for p in parts(shown) if getattr(p, "className", None) == "here"][1:] == [["2020"]]      # the first is in the menu
    assert f"Show all {len(editions)} champions" in " ".join(texts(shown))
    assert "Nobody has won it twice" not in " ".join(texts(tournament("M", "US Open"))) and "Nobody has won it twice since 1920." in texts(tournament("W", "Olympics", "2024"))
