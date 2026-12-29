"""All Players and the profiles."""

import os
import re
import sys

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import db, queries, ui

DJOKOVIC, SWIATEK, SERENA, LAVER, BORG = "M104925", "W216347", "W200033", "M100029", "M100437"
NAVRATILOVA, EVERT, GRAF, VENUS, NADAL = "W200293", "W200259", "W200414", "W200748", "M104745"
LONG = {"Serena Williams": SERENA, "Venus Williams": VENUS, "Federer": "M103819", "Nadal": NADAL, "Connors": "M100284", "Rosewall": "M100016", "King": "W200190", "Navratilova": NAVRATILOVA}
KANTER, PAYN = "WL-anita-kanter", "M114323"      # without a country or a birth date; from 1896 to 1904


def pages():
    return sys.modules["pages.player"]


def every(root, name):
    """All components of one kind, in the order of the page."""
    return [x for x in root._traverse() if type(x).__name__ == name]


def words(node):
    """All text of a page."""
    if isinstance(node, (list, tuple)):
        return " ".join(words(x) for x in node)
    return words(node.children) if hasattr(node, "children") else "" if node is None else str(node)


def heads(root):
    return [words(h) for h in every(root, "H2")]


def tiles(root):
    box = next(x for x in root._traverse() if "pl-tiles" in str(getattr(x, "className", "")))
    return {t.children[0].children: t.children[1].children.children for t in box.children}


def below(root):
    """{label of a tile at the top: the line below its number}"""
    box = next(x for x in root._traverse() if "pl-tiles" in str(getattr(x, "className", "")))
    return {t.children[0].children: t.children[2].children if len(t.children) > 2 else None for t in box.children}


def few():
    """A player with exactly three matches, all of them below the tour."""
    return db.rows("select player_id from players where all_wins+all_losses=3 and wins+losses=0 and best_rank is not null order by last_date desc, player_id limit 1")[0]["player_id"]


# ---- profiles ----

def test_who_plays_now_begins_with_now():
    now, then = heads(pages().page(DJOKOVIC)), heads(pages().page(BORG))
    assert now[:3] == ["Where he stands now", "Latest matches", "Grand Slam results"]
    assert then[:2] == ["Grand Slam results", "Titles by season"] and "Last matches" in then and not any("stands now" in h for h in then)
    assert heads(pages().page(SWIATEK))[0] == "Where she stands now"
    assert heads(pages().page(SERENA))[0] == "Grand Slam results"        # one match in 2026 is not playing again


@pytest.mark.parametrize("pid", [DJOKOVIC, SWIATEK, SERENA, LAVER, BORG, KANTER, PAYN])
def test_the_head_has_few_numbers_and_no_zero(pid):
    numbers = tiles(pages().page(pid))
    assert 2 <= len(numbers) <= 5 and "Won-lost" in numbers and not {"0", "–", "None"} & set(numbers.values())


def test_the_numbers_of_the_head():
    p, numbers = queries.player(DJOKOVIC), tiles(pages().page(DJOKOVIC))
    assert (numbers["Grand Slams"], numbers["Titles"], numbers["Best ranking"], numbers["Weeks at No. 1"]) == (str(p["slams"]), str(p["titles"]), "1", "428")
    assert tiles(pages().page(PAYN))["Best Grand Slam result"] == "Quarterfinal"


def test_a_ranking_says_its_day():
    text = words(pages().page(SWIATEK))
    day = ui.official_end("W")
    assert f"Official list, {day}" in text and f"The newest official list is of {day}." in text


def test_what_the_lists_do_not_hold():
    """Women were ranked from 1975, our lists begin in 1987: whoever led then has a number that is too small, and the page says so. The men's first list is from 1973."""
    page = pages().page
    said = below(page(NAVRATILOVA))
    assert said["Weeks at No. 1 since 1987"] == "Older lists are missing" and "older lists are missing" in said["Best ranking since 1987"]
    assert "older lists are missing" in below(page(EVERT))["Best ranking since 1987"] and "Women have been ranked since 1975, but our lists begin in 1987." in words(page(EVERT))
    assert below(page(GRAF))["Weeks at No. 1"].startswith("Most since 1987") and "missing" not in str(below(page(GRAF)))        # she led for the first time after the first list
    assert below(page(LAVER))["Best ranking"] == "12 Aug 1974, rankings began in 1973"
    assert below(page(SERENA))["Best ranking"] == "8 Jul 2002" and not any("since" in label for label in below(page(SERENA)))
    assert "There is no ranking to show, because our lists begin in 1987." in words(page(LONG["King"]))


def test_a_share_needs_five_matches():
    pid = db.rows("select player_id from players where wins=1 and losses=0 and all_wins=1 and all_losses=0 and tour='W' order by player_id limit 1")[0]["player_id"]
    assert below(pages().page(pid))["Won-lost"] == "At tour level"


# ---- the Grand Slam table ----

def test_empty_years_become_one_gap():
    columns = pages().slam_seasons
    assert columns([1990, 1991, 1993, 1991]) == [1990, 1991, 1992, 1993] and columns([1990]) == [1990]
    assert columns([1991, 1994, 2004]) == [1991, (1992, 1993), 1994, (1995, 2003), 2004]


@pytest.mark.parametrize("name", LONG)
def test_every_season_of_a_long_career_fits_on_a_laptop(name):
    """The narrowest season and what stands beside the seasons are written in the style sheet. At 1366 pixels, with a scroll bar, the card has 1233."""
    body = pages().page(LONG[name])
    table = next(x for x in body._traverse() if getattr(x, "className", "") == "pl-slams")
    head = every(table, "Tr")[0]
    played = {y for _, y in pages().charts.slam_results(queries.career(LONG[name]))}
    seasons, gaps = {int(t) for t in map(words, head.children) if t.isdigit()}, sum(t.className == "gap" for t in head.children if getattr(t, "className", None))
    assert played <= seasons and (table.style["--years"], table.style["--gaps"]) == (len(seasons), gaps)
    with open("assets/page-player.css", encoding="utf-8") as f:
        style = f.read()
    least, rest, gap = (float(re.search(rf"--{k}: ([\d.]+)px", style)[1]) for k in ("least", "rest", "gap"))
    assert rest + gaps * gap + len(seasons) * least <= 1233


@pytest.mark.parametrize("pid", ["M209259", DJOKOVIC])
def test_estimates_are_never_called_official(pid):
    """The last list decides, also for men who were outside the Top 100 on the last official one."""
    ranks = queries.rank_history(pid)
    place, about = pages().standing(queries.player(pid), ranks)
    guess = ranks.kind.iloc[-1] == "estimated"
    assert guess == ("/about#estimated" in str(about)) and ("Official" in str(about)) == (ranks.kind.iloc[-1] == "official") and place
    old = (ranks.kind != "official").any()
    assert ("Dotted" in pages().about_lists(queries.player(pid), ranks, True)) == old == bool(queries.guessed_weeks())


def test_a_small_career_is_a_small_page():
    body = pages().page(few())
    assert heads(body) == ["Every match"] and len(every(body, "Li")) >= 3 and not every(body, "Graph")
    assert "Grand Slams" not in tiles(body) and "Titles" not in tiles(body)
    assert "pl-links" not in str(body)


def test_players_without_matches():
    pid = db.rows("select player_id from ranks where player_id not in (select player_id from apps) group by 1 having count(*)<5 order by 1 limit 1")[0]["player_id"]
    assert "No singles match of this player is in the data." in words(pages().page(pid))
    ranked = pages().page("M108360")
    assert heads(ranked) == ["Ranking"] and len(every(ranked, "Graph")) == 1


def test_long_lists_wait_behind_a_button():
    body = pages().page(DJOKOVIC)
    text, titles = words(body), len(queries.titles_of(DJOKOVIC))
    assert f"Show all {titles} titles" in text and "Show all 2" in text and "seasons" in text
    assert "tall" not in {c for x in body._traverse() for c in str(getattr(x, "className", "")).split()}


def test_links_carry_the_player():
    links = {a.href for a in every(pages().page(SWIATEK), "Link")}
    assert {f"/h2h?a={SWIATEK}", f"/records?player={SWIATEK}", f"/stats?players={SWIATEK}", "/players?tour=W&country=POL", f"/?tour=W&who={SWIATEK}", "/elo?tour=W#how"} <= links
    assert any(a.startswith(f"/dynamics?tour=W&players={SWIATEK},W") and a.endswith("#careers") for a in links)


def test_below_the_tour_all_levels_count():
    """A career with few tour matches is told by all of its matches, and says so."""
    p, body = queries.player("W220662"), pages().page("W220662")
    assert not pages().on_tour(p) and "All levels" in words(body)
    assert any(a.href == "/records?player=W220662&level=all" for a in every(body, "Link"))


def test_an_unknown_player():
    with site.server.test_request_context("/"):
        assert "Player not found" in words(pages().layout("M999999999"))
    assert pages().title("M999999999") == "Player not found | 果子狸のTennisVis" and pages().title(DJOKOVIC) == "Novak Djokovic | 果子狸のTennisVis"


def test_one_name_for_the_way_to_all_matches():
    ways = {words(a) for a in every(pages().page(NADAL), "Link") if a.href == f"/records?player={NADAL}"}
    assert ways == {"All matches"}


@pytest.mark.parametrize("pid", [NADAL, SERENA, EVERT, DJOKOVIC])
def test_the_two_plots_both_have_a_note(pid):
    """Then they end at the same height."""
    cards = [x for x in every(pages().page(pid), "Section") if heads(x) in (["Ranking"], ["Elo rating"])]
    assert len(cards) == 2 and all(getattr(c.children[-1], "className", "") == "note" for c in cards)


# ---- All Players ----

def listed(**given):
    with site.server.test_request_context("/players"):
        table, count, last, note, first = pages().listed(pages().asked(**given))
    return table, "".join(words(x) for x in count), last, " ".join(words(x) for x in note), first


def names(table):
    return [words(a) for a in every(table, "Link")]


def test_the_list_begins_with_the_best_of_now():
    table, count, last, note, _ = listed()
    top = [r["name"] for r in queries.ranking("M", queries.list_dates("M")[-1], 5)]
    assert names(table)[:5] == top and len(names(table)) == 25 and "men playing now" in count and not last and ui.official_end("M") in note


def test_a_typed_name_looks_in_all_years():
    table, count, *_, first = listed(q="feder")
    assert names(table)[0] == "Roger Federer" and first == {"q": "feder", "href": "/player/M103819"} and "“feder”" in count
    assert names(listed(q="wu")[0])[0] == "Yibing Wu" and names(listed(q="serena will", tour="W")[0])[0] == "Serena Williams"


def test_a_name_of_the_other_tour_is_still_found():
    count = listed(q="serena")[1]          # one man has this name too
    assert "1 man" in count and re.search(r" Also\s+Serena Williams and \d+ other women", count) and "Also" not in listed(q="nadal")[1]
    table, count, _, note, _ = listed(q="swiatek")
    assert names(table)[0] == "Iga Swiatek" and "woman" in count and "No man has this name." in note
    table, count, last, *_ = listed(q="zzzqqq")
    assert table is None and count == "Nobody found" and last


def test_orders_and_filters():
    assert names(listed(active="all")[0])[:2] == ["Novak Djokovic", "Rafael Nadal"]
    assert names(listed(active="all", order="titles")[0])[0] == "Rod Laver"
    rows = queries.people("W", "POL", False, "elo", "", 50)
    assert rows[0]["name"] == "Iga Swiatek" and {r["ioc"] for r in rows} == {"POL"} and [r["elo"] or 0 for r in rows] == sorted((r["elo"] or 0 for r in rows), reverse=True)
    assert rows[0]["found"] == db.rows("select count(*) n from players where tour='W' and ioc='POL'")[0]["n"]


def test_the_top_100_of_the_list_is_marked_as_estimated():
    dates = queries.list_dates("M")
    newest = {r["player_id"]: r["kind"] for r in queries.ranking("M", dates[-1])}
    assert all(r["kind"] == newest[r["player_id"]] for r in queries.people("M", limit=80) if r["player_id"] in newest)


def test_best_places_before_the_lists_have_a_star():
    table, _, _, note, _ = listed(tour="W", active="all")
    assert "2 *" in words(table) or "2*" in words(table)       # Chris Evert led before the first women's list
    assert "Began before 1987, so a better place may be missing." in note


def test_estimates_hang_outside_the_column():
    cell = pages().rank_cell("~23")
    assert words(cell).split() == ["~", "23"] and [type(x).__name__ for x in cell.children][0] == "I" and words(pages().rank_cell("61-70")).strip() == "61-70"


def test_the_way_on_keeps_the_tour():
    with site.server.test_request_context("/players"):
        links = {a.id: a.href for a in every(pages().index(tour="W"), "Link") if isinstance(getattr(a, "id", None), str)}
    assert links == {"pl-to-board": "/leaderboard?tour=W", "pl-to-map": "/geotennis?tour=W"}


@pytest.mark.parametrize("given,wanted", [
    ({}, ("M", None, "now", "rank", "", 25)), ({"q": "  roger   federer "}, ("M", None, "all", "slams", "roger federer", 25)), ({"q": "roger", "active": "now"}, ("M", None, "now", "rank", "roger", 25)),
    ({"tour": "W", "country": "POL", "active": "all", "order": "elo", "show": "75"}, ("W", "POL", "all", "elo", "", 75)),
    ({"tour": "X", "country": "ZZZ", "active": "maybe", "order": "no", "show": "1e9"}, ("M", None, "now", "rank", "", 25)), ({"show": "99999"}, ("M", None, "now", "rank", "", 200)),
])
def test_addresses_of_the_list(given, wanted):
    a = pages().asked(**given)
    assert tuple(a[k] for k in ("tour", "country", "active", "order", "q", "show")) == wanted


@pytest.mark.parametrize("text", ["%", "_", "'; drop table players; --", "ß", "李娜", "o'connell", "-", "/"])
def test_awkward_names(text):
    listed(q=text)


@pytest.mark.parametrize("address", ["/players?tour=W&tour=M&q=a&q=b", "/players?show=&country=&order=", "/players?show=²", "/players?show=³&tour=W", f"/player/{DJOKOVIC}?tour=W"])
def test_addresses_answer(address):
    path, search = address.split("?")
    outputs = [{"id": "_pages_content", "property": "children"}, {"id": "_pages_store", "property": "data"}]
    body = {"output": ".._pages_content.children..._pages_store.data..", "outputs": outputs, "changedPropIds": ["_pages_location.pathname"], "state": [],
            "inputs": [{"id": "_pages_location", "property": "pathname", "value": path}, {"id": "_pages_location", "property": "search", "value": "?" + search}]}
    assert site.server.test_client().post("/_dash-update-component", json=body).status_code == 200


def test_a_season_opens_exactly_its_matches():
    """Two seasons of Connors overlap in January 1973, so those have no link."""
    for who in ("M100284", DJOKOVIC, SERENA):
        table = pages().seasons_table(queries.career(who), queries.rank_history(who), queries.titles_of(who))
        rows = [r.children for r in every(table, "Tr")[1:]]
        assert len(rows) > 15 and [words(r[0]) for r in rows if not every(r[0], "Link")] == (["1973", "1972"] if who == "M100284" else [])
        for r in rows:
            for link in every(r[0], "Link"):
                start, end = re.findall(r"(?:start|end)=([\d-]+)", link.href)
                f = queries.records(who, start=start, end=end)
                f = f[f.status != "W/O"]
                assert words(r[1]) == f"{int(f.won.sum())}-{int((~f.won).sum())}"
