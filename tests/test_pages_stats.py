"""Stats Visualization, Records Search and About the data: what the pages say, and what their addresses open."""

import os
import re
import sys

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest

import app as site
from tennisvis import config, db, live, metrics, queries, ui

NADAL, FEDERER, DJOKOVIC, SWIATEK = "M104745", "M103819", "M104925", "W216347"
NO_FILTER = [None] * 8


def page(name):
    return sys.modules[f"pages.{name}"]


def walk(node):
    """Every component and every text below a node."""
    if isinstance(node, (list, tuple)):
        for x in node:
            yield from walk(x)
    elif node is not None:
        yield node
        yield from walk(getattr(node, "children", None))


def words(node):
    return re.sub(r"\s+", " ", "".join(str(x) for x in walk(node) if isinstance(x, (str, int, float)))).strip()


def by_id(node, name):
    return next(x for x in walk(node) if getattr(x, "id", None) == name)


def title(*chosen):
    """The sentence above the answer of Records Search."""
    chosen = [*chosen, *NO_FILTER][:9] + ["tour"]
    return words(page("records").summary(queries.records(*chosen), chosen)[0])


# ---- Records Search ----

@pytest.mark.parametrize("chosen,said", [
    ((NADAL, FEDERER), "Rafael Nadal won 24 of 40 matches against Roger Federer"),
    ((NADAL, FEDERER, None, None, None, None, None, "2008-01-01", "2008-12-31"), "Rafael Nadal won all 4 matches against Roger Federer in 2008"),
    (("M100284", None, None, "Australian Open", None, None, None, "1973-12-26", "1973-12-26"), "Jimmy Connors won all 6 matches at the Australian Open in 1974"),
    ((DJOKOVIC, NADAL, None, "Roland Garros"), "Novak Djokovic won 2 of 10 matches against Rafael Nadal at Roland Garros"),
    ((DJOKOVIC, NADAL, None, "Roland Garros", None, None, None, "2014-01-01", "2014-12-31"), "Novak Djokovic lost the only match against Rafael Nadal at Roland Garros in 2014"),
    ((NADAL, "W200033"), "No matches of Rafael Nadal against Serena Williams"),
    (("W200414", None, None, "GS", "F"), "Steffi Graf won 22 of 31 matches in finals at Grand Slams"),
])
def test_the_answer_is_a_sentence(chosen, said):
    assert title(*chosen) == said


def test_a_streak_and_a_result_have_their_own_sentence():
    assert re.fullmatch(r"Longest winning streak of Serena Williams: \d+ matches", title("W200033", None, None, None, None, None, "Longest Wins"))
    assert re.fullmatch(r"Rafael Nadal lost \d+ matches on clay", title(NADAL, None, "Clay", None, None, "Lose"))


def test_a_streak_is_a_run_among_all_results():
    """With the filter "Won" the streak was once every match he ever won."""
    alone = queries.records(DJOKOVIC, streak="Longest Wins")
    assert len(alone) == 43 and all(alone.won) and all(len(queries.records(DJOKOVIC, streak="Longest Wins", result=r)) == 43 for r in ("Win", "Lose"))
    assert not queries.records(DJOKOVIC, streak="Longest Losses", result="Win").won.any()
    body = page("records").layout(player=DJOKOVIC, result="Win", streak="Longest Wins")
    assert by_id(body, "rec-result").value is None and by_id(body, "rec-result").disabled


def test_the_level_is_named_if_it_matters():
    """Sinner and Alcaraz also met at a Challenger, so the sentence says which matches it counts."""
    records = page("records")

    def said(a, b, level):
        chosen = [a, b, *[None] * 7, level]
        return words(records.summary(queries.records(*chosen), chosen)[0])
    assert said("M206173", "M207989", "tour").endswith("against Carlos Alcaraz, at tour level")
    assert said("W200003", "W200079", "pro") == "Justine Henin won 12 of 25 matches against Kim Clijsters, at all professional levels"
    assert said(DJOKOVIC, NADAL, "tour") == "Novak Djokovic won 31 of 60 matches against Rafael Nadal"
    assert set(records.LEVELS) == {"tour", "pro", "all"}


@pytest.mark.parametrize("room,kind", [(16, "off"), (8, "tight")])
def test_the_names_of_the_years_do_not_touch(room, kind):
    """The chosen year always has its name. No other name stands in its place."""
    f = queries.records("M100284")       # Connors, 1970 to 1996
    first, last = int(f.season.min()), int(f.season.max())
    for year in (None, first + 1, first + 11, last - 1):
        columns = [x for x in walk(page("records").by_year(f[f.status != "W/O"], year)) if getattr(x, "className", "") == "rec-year"]
        named = [i for i, x in enumerate(columns) if kind not in x.children[2].className.split()]
        assert (year is None or year - first in named) and min(b - a for a, b in zip(named, named[1:], strict=False)) >= len(columns) / room


def test_a_chosen_year_stays_among_the_others():
    f = queries.records(NADAL, FEDERER)
    chart = page("records").by_year(f[f.status != "W/O"], 2008)
    columns = [x for x in walk(chart) if getattr(x, "className", "") == "rec-year"]
    pressed = [x for x in columns if x.to_plotly_json()["props"]["aria-pressed"] == "true"]
    assert len(columns) == 2019 - 2004 + 1 and len(pressed) == 1 and "2008: 4 won, 0 lost" in str(pressed[0])


def test_pages_of_matches():
    records = page("records")
    with site.server.test_request_context("/"):
        table, _, where, top, foot, chips, onward = records.search(1, "lite", NADAL, *NO_FILTER, "tour")
        last = records.search(9999, "lite", NADAL, *NO_FILTER, "tour")
    rows = [x for x in walk(table) if type(x).__name__ == "Tr"][1:]
    assert len(rows) == records.PAGE and [getattr(x, "className", None) == "rest" for x in rows] == [False] * records.SHORT + [True] * (records.PAGE - records.SHORT) and "Show 30 more" in words(table) and where.startswith("51 to 100 of ")
    assert [b.disabled for b in top] == [False, False] and [b.children for b in foot] == ["Newer", "Older"] and top[0].id != foot[0].id
    assert last[3][1].disabled and not last[3][0].disabled       # a page after the last one shows the last one
    assert "Djokovic v Nadal at Roland Garros" in words(chips) and "Who has the most" in words(onward)


def test_every_number_on_a_phone_has_its_name():
    records = page("records")
    f = metrics.with_rates(queries.records(NADAL, FEDERER))
    cells = [x.to_plotly_json()["props"] for x in walk(records.table(f, "all")) if getattr(x, "className", "") and x.className.startswith("c-") and "num" in x.className]
    assert cells and all(c.get("data-label") for c in cells)


def test_what_is_set_can_be_removed():
    records = page("records")
    set_ = records.chips(NADAL, FEDERER, "Clay", "GS", "F", None, None, "2008-01-01", "2008-12-31", "tour")
    assert words(set_).split("×")[:-1] == ["Grand Slams", "Clay", "Final", "2008"] and words(set_).endswith("Reset filters")


@pytest.mark.parametrize("given", [{}, {"player": "nobody", "opponent": "x", "surface": "Mud", "round": "F9", "start": "soon", "page": "x", "columns": "y", "level": "z"},
                                   {"player": NADAL, "opponent": "Top10", "event": "Roland Garros", "start": "2005-01-01", "end": "2005-12-31", "page": "2", "columns": "all"}], ids=["nothing", "nonsense", "full"])
def test_the_address_of_a_search(given):
    body = page("records").layout(**given)
    good = given.get("player") == NADAL
    assert by_id(body, "rec-columns").value == ("all" if good else "lite") and by_id(body, "rec-page").data == (1 if good else 0)
    assert by_id(body, "rec-surface").value is None and by_id(body, "rec-dates").start_date == (given["start"] if good else None)


# ---- Stats Visualization ----

def test_the_address_of_a_comparison():
    stats = page("stats")
    body = stats.layout(players=f"{NADAL},{SWIATEK}", surface="Clay", start="2010-01-01", finals="F", win="slam", match="dominance", breaks="nonsense")
    assert by_id(body, "st-surface").value == "Clay" and by_id(body, "st-dates").start_date == "2010-01-01"
    assert by_id(body, "st-win").value == "slam" and by_id(body, "st-match").value == "dominance" and by_id(body, "st-breaks").value in stats.compare.BREAKS
    ids = {x.id for x in walk(body) if isinstance(getattr(x, "id", None), str)}
    assert {x.href[1:] for x in walk(body) if str(getattr(x, "href", "")).startswith("#")} <= ids       # the index leads somewhere


def test_the_scoreboard_keeps_its_place():
    """Before the numbers are there, the board has the same rows and columns."""
    stats = page("stats")
    slots = [NADAL, None, FEDERER]
    who, frames = stats.names([NADAL, FEDERER]), stats.rows([NADAL, FEDERER], None, None, "", "tour")
    empty, full = (stats.scoreboard(who, f, slots) for f in (None, frames))
    count = lambda x: [len(r.children) for r in walk(x) if type(r).__name__ == "Tr"]     # noqa: E731
    assert count(empty) == count(full) and "22" in words(full) and "22" not in words(empty)


@pytest.mark.parametrize("pid", ["M100029", "M100016", "W200259", "M104925", "W200293"], ids=["Laver", "Rosewall", "Evert", "Djokovic", "Navratilova"])
def test_titles_are_the_titles_of_the_profile(pid):
    """Not every match called a final is one, and some events do not count."""
    stats, p = page("stats"), queries.player(pid)
    frames = stats.rows([pid], None, None, "", "tour")
    assert stats.compare.titles(frames).layout.meta["key"] == {p["name"]: f"{p['titles']:,}"}
    row = [words(x) for x in walk(stats.scoreboard(stats.names([pid]), frames, [pid])) if type(x).__name__ == "Td"]
    assert row[2:4] == [f"{p['titles']:,}", str(p["slams"])]


def test_who_shares_the_best_number_shares_the_bold_type():
    stats, slots = page("stats"), [NADAL, FEDERER, DJOKOVIC]
    who, frames = stats.names(slots), stats.rows(slots, None, None, "", "tour")
    body = next(x for x in walk(stats.averages(who, frames, slots)) if type(x).__name__ == "Tbody")
    shared = 0
    for row in body.children[3:]:
        cells = [(words(c), any(type(x).__name__ == "B" for x in walk(c))) for c in row.children[1:]]
        bold = {text for text, strong in cells if strong}
        assert len(bold) <= 1 and all(strong for text, strong in cells if text in bold), words(row)
        shared += sum(strong for _, strong in cells) > 1
    assert shared        # Djokovic and Nadal won the same share of all points


def test_words_of_the_comparison():
    stats, slots = page("stats"), [NADAL, FEDERER]
    who, frames = stats.names(slots), stats.rows(slots, None, None, "", "tour")
    said = words([stats.scoreboard(who, frames, slots), stats.versus(who, frames, slots), stats.opponents(NADAL, frames["Rafael Nadal"])])
    assert "24-16" in said and "24–16" not in said and "Won-lost" in said and "Won and lost" not in said
    seles = stats.rows(["W200652"], None, None, "", "tour")
    assert "1 match, 2003" in words(stats.about({"key": {"Monica Seles": "1"}, "note": ""}, ["W200652"], stats.compare.coverage(seles), False))
    cell = [words(x) for x in walk(stats.numbers({"table": {"A": ["67.3% (4,331/6,437)", "–"]}, "cats": ["All", "Finals"]})) if type(x).__name__ == "Td"]
    assert cell == ["All", "67.3%4,331 of 6,437", "Finals", "–"]


def test_scores_are_those_of_head_to_head():
    """Also for women who met below tour level, which the usual matches of this page leave out."""
    stats = page("stats")
    for a, b in (("W200003", "W200079"), (NADAL, FEDERER), ("W200293", "W200259")):
        f = queries.career(a)
        real = f[f.scored & (f.opp_id == b)]
        board, _, _, table, _ = stats.together([a, b], None, None, "", "tour")
        links = {x.children for x in walk(table) if getattr(x, "href", "").endswith(f"a={a}&b={b}")}
        assert links == {f"{int(real.won.sum())}-{int((~real.won).sum())}"}


def test_players_come_and_go_in_the_browser():
    """The server would answer with the list from the moment of the click, and two quick clicks would undo each other."""
    site.app.server.test_client().get("/_dash-dependencies")        # Dash fills the list at the first request
    changes = [c for c in site.app._callback_list if c["output"].split("@")[0].strip(".").startswith("st-slots.data")]
    assert changes and all(c["clientside_function"] for c in changes)


# ---- About the data ----

def test_about_has_its_sections_and_dates():
    body, meta = page("about").layout(), live.meta()
    ids = {x.id for x in walk(body) if isinstance(getattr(x, "id", None), str)}
    assert {"new", "coverage", "estimated", "sources", "made"} <= ids
    text = words(body)
    assert f"{meta['matches']:,} matches" in text and f"the names of {meta['players']:,}" in text and all(ui.official_end(t) in text for t in "MW")
    assert (ui.guessed_weeks() or "every ranking list here is official") in text and "non-commercial use only" in text
    newer = max(queries.official_end(t) for t in "MW") > config.ARCHIVE_END         # the base alone has nothing from the tours
    assert ("ATP Tour, Inc." in text) == ("WTA Tour, Inc." in text) == ("not connected with either tour" in text) == newer
    for name in ("Cormorant Garamond", "Source Sans 3", "Archivo", "Jerry Cheng", "Special thanks to my best friend Jerry Zhang for suggestions", "chengguojerry@gmail.com", "CC BY-NC-SA 4.0"):
        assert name in text
    with open("assets/LICENCES.txt", encoding="utf-8") as f:
        parts = re.findall(r"^==== ([A-Za-z0-9-]+)", f.read(), re.M)
    assert parts and all(p.lower() in text.lower() for p in parts)      # every part we ship is named


def test_about_says_true_things():
    """The years and days in the text of the page, against the data."""
    one = lambda sql, *given: db.rows(sql, *given)[0]["x"]      # noqa: E731
    assert [one("select min(season) x from apps where player_id like ?", f"{tour}%") for tour in "MW"] == [1877, 1915]
    assert one("select count(*) x from apps where player_id like 'M%' and season < 1957 and tier not in ('G', 'D')") == 0
    assert one("select min(season) x from apps where played is not null") in (2026, None)       # the archive alone has no days
    assert [one("select min(season) x from apps where player_id like ? and svpt > 0", f"{tour}%") for tour in "MW"] == [1991, 2003]
    assert all(str(live.meta()["through"][tour]["ranking"])[:10] == str(queries.official_end(tour)) for tour in "MW")
