"""The site itself: every page renders, and every callback copes with ordinary and awkward input."""

import json
import os
import re
import struct
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["TENNISVIS_OFFLINE"] = "1"

import dash
import pytest

import app as site
from tennisvis import config, db, feeds, live, menu, metrics, queries, ui
from tennisvis.charts import compare

MEN, WOMEN = ["M104925", "M104745", "M103819"], ["W200033", "W200414", "W216347"]
LAVER, NOBODY = "M100029", "M999999999"


def page(name):
    return sys.modules[f"pages.{name}"]


def hrefs(part):
    return [x.href for x in part._traverse() if isinstance(getattr(x, "href", None), str)]


def press(output, changed, **values):
    """What a callback answers when a visitor changes one thing, asked the way browsers ask. output: the start of its name in Dash. changed: "id.property".
    values: the other values by id with _ for -, and for buttons that come in any number {id as JSON: clicks}."""
    client = site.server.test_client()
    client.get("/")       # Dash collects its callbacks at the first request
    name, call = next((k, v) for k, v in site.app.callback_map.items() if k.startswith(output))

    def given(x):
        value = values.get(x["id"].replace("-", "_")) if "{" not in x["id"] else None
        if "ALL" in x["id"]:
            kind = json.loads(x["id"])["type"]
            return [{"id": json.loads(i), "property": x["property"], "value": n} for i, n in values.get("buttons", {}).items() if json.loads(i)["type"] == kind]
        return {"id": json.loads(x["id"]) if "{" in x["id"] else x["id"], "property": x["property"], "value": values.get("picked") if x["id"] + "." + x["property"] == changed else value}
    outputs = [{"id": json.loads(i) if "{" in i else i, "property": p} for i, p in (o.rsplit(".", 1) for o in name.strip(".").split("..."))]
    body = {"output": name, "outputs": outputs if name.startswith("..") else outputs[0], "inputs": [given(x) for x in call["inputs"]], "state": [given(x) for x in call["state"]], "changedPropIds": [changed]}
    answer = client.post("/_dash-update-component", json=body)
    return answer.get_json()["response"] if answer.status_code == 200 else None


ADDRESSES = {p["path"] for p in site.dash.page_registry.values() if not p["path_template"] and not p["module"].endswith("not_found_404")}


def test_every_page_of_the_menu_is_there():
    pages = [p for _, group in menu.GROUPS for p in group]
    assert {p[1] for p in [*pages, menu.ABOUT]} | {"/"} == ADDRESSES


@pytest.mark.parametrize("name,args", [
    ("home", {}), ("latest", {}), ("dynamics", {}), ("geotennis", {}), ("leaderboard", {}), ("elo", {}), ("ds", {}), ("about", {}), ("stats", {}), ("records", {"player": MEN[0]}), ("records", {}), ("players", {}),
    ("player", {"pid": MEN[0]}), ("player", {"pid": WOMEN[0]}), ("player", {"pid": NOBODY}), ("h2h", {}), ("h2h", {"a": NOBODY}), ("tournaments", {}), ("tournaments", {"name": "No such event"}), ("not_found_404", {}), ("app", {})])
def test_links_lead_to_pages(name, args):
    """Every address inside the site belongs to a page."""
    with site.server.test_request_context("/"):
        found = hrefs(site.layout() if name == "app" else page("player").index() if name == "players" else page(name).layout(**args))
    assert found or name == "home"      # the front page is one chart
    for href in {h for h in found if h.startswith("/")}:
        path = re.split("[?#]", href)[0]
        assert path in ADDRESSES or re.fullmatch(r"/player/[MW]N?\d+", path) or (Path(site.app.config.assets_folder).parent / path[1:]).is_file(), href


def test_the_site_can_be_installed_as_an_app():
    client = site.server.test_client()
    answer = client.get("/manifest.webmanifest")
    told = answer.get_json()
    assert answer.mimetype == "application/manifest+json" and told["display"] == "standalone" and told["start_url"] == told["scope"] == "/"
    for icon in told["icons"]:
        picture = client.get(icon["src"]).data
        assert picture[:4] == b"\x89PNG" and icon["sizes"] == "{}x{}".format(*struct.unpack(">2I", picture[16:24])), icon["src"]


@pytest.mark.parametrize("path,line", [("/", "Tennis careers"), ("/elo", "A rating after every match. Tennis careers"), ("/player/" + MEN[0], "Tennis careers")])
def test_a_shared_link_has_a_picture_and_a_description(path, line):
    client = site.server.test_client()
    head = client.get(path).get_data(as_text=True).split("</head>")[0]
    assert re.findall('name="description" content="([^"]*)', head) == re.findall('og:description" content="([^"]*)', head) and f'og:description" content="{line}' in head
    for file in ["/assets/app.png", *re.findall('<link rel="(?:icon|apple-touch-icon|manifest)"[^>]* href="([^"?]*)', head)]:
        assert file in head and client.get(file).status_code == 200, file


def test_the_foot_of_the_page_dates_both_tours():
    through = live.meta()["through"]
    with site.server.test_request_context("/"):
        foot = " ".join(texts(site.layout())).replace(ui.NBSP, " ")
    men, women = (ui.day(through[t]["tour"]) for t in "MW")
    assert (f"{men} (men) and {women} (women)" if men != women else men) in foot
    assert ("Results through" in foot) == (live.meta()["source"] != "archive")      # the archive knows only the first day of a tournament
    assert all(ui.official_end(t) in foot for t in "MW") and ("are estimated" in foot) == bool(queries.guessed_weeks())


def test_the_browser_knows_the_same_limits():
    """assets/chart-map.js repeats a value of tennisvis/config.py."""
    code = (Path(site.app.config.assets_folder) / "chart-map.js").read_text(encoding="utf-8")
    assert f"r.rank <= {config.ESTIMATES['sure']} ?" in code
    assert [ui.rank_text(r, "estimated") for r in (1, 5, 6, 10, 50, 51, 97)] == ["1", "5", "~6", "~10", "~50", "51-60", "91-100"] and ui.rank_text(4) == "4"


def test_every_font_has_its_licence():
    """tools/make_assets.py writes the licences new, so it must know every font."""
    root = Path(site.app.config.assets_folder).parent
    code, licences = ((root / f).read_text(encoding="utf-8") for f in ("tools/make_assets.py", "assets/LICENCES.txt"))
    fonts = {f for f in re.findall(r"url\(fonts/(.+?)\)", (root / "assets/style.css").read_text(encoding="utf-8"))}
    assert fonts == {f.name for f in (root / "assets/fonts").iterdir()}
    for family in re.findall(r"==== (Archivo|Cormorant Garamond|Source Sans 3|Noto Serif SC)", licences):
        assert family in code
    assert len(set(re.findall(r"^==== (.+?) ====$", licences, re.M))) == 8
    assert licences.rstrip().endswith(code.split('SLAM_LOGOS = """')[1].split('"""')[0])


def test_a_chart_keeps_its_place():
    """A Plotly chart stands in a box with a height, and callbacks still find it by its id."""
    box = ui.graph("some-chart")
    assert box.style["height"] and box.className == "graph-box" and box.children.id == "some-chart"


# ---- a visitor chooses something ----

def test_the_year_menu_of_tournaments():
    href = press("tn-go", "tn-season.value", tn_tour="M", tn_name="Wimbledon", tn_at=["Wimbledon", "2024"], picked="2012")["tn-go"]["href"]
    assert href == "/tournaments?tour=M&name=Wimbledon&season=2012"
    assert "name=US+Open&season=2024" in press("tn-go", "tn-name.value", tn_tour="M", tn_season="2024", tn_at=["Wimbledon", "2024"], picked="US Open")["tn-go"]["href"]


def test_older_and_newer_matches():
    older = '{"at":"foot","by":1,"type":"rec-turn"}'
    assert press("rec-page.data", older + ".n_clicks", rec_page=2, buttons={older: 1})["rec-page"]["data"] == 3
    newer = '{"at":"foot","by":-1,"type":"rec-turn"}'
    assert press("rec-page.data", newer + ".n_clicks", rec_page=2, buttons={newer: 1})["rec-page"]["data"] == 1


@pytest.mark.parametrize("name,args", [
    ("home", {}), ("latest", {}), ("dynamics", {}), ("geotennis", {}), ("leaderboard", {}), ("elo", {}), ("ds", {}), ("about", {}), ("stats", {}),
    ("stats", {"players": ",".join(WOMEN)}), ("records", {}), ("records", {"player": MEN[0], "opponent": MEN[1]}), ("records", {"player": NOBODY}),
    ("player", {"pid": MEN[0]}), ("player", {"pid": WOMEN[0]}), ("player", {"pid": LAVER}), ("player", {"pid": NOBODY}), ("player", {}),
    ("h2h", {}), ("h2h", {"a": WOMEN[0], "b": WOMEN[1]}), ("h2h", {"a": MEN[0], "b": MEN[0]}), ("h2h", {"a": NOBODY, "b": MEN[0]}),
    ("tournaments", {}), ("tournaments", {"tour": "W", "name": "Wimbledon", "season": "1999"}), ("tournaments", {"tour": "M", "name": "No such event"}),
    ("tournaments", {"tour": "X", "season": "abc"}), ("tournaments", {"name": "ATP Finals"}), ("tournaments", {"name": "Wimbledon", "season": "1880"}),
    ("tournaments", {"tour": "W", "name": "Australian Open", "season": "1977-01-03"}), ("records", {"player": WOMEN[0], "streak": "Longest Wins"}),
    ("leaderboard", {"tour": "W", "surface": "Clay", "years": "2000-2010", "board": "aces", "show": "20"}), ("leaderboard", {"tour": "X", "surface": "Ice", "years": "abc", "board": "nope", "show": "7"}),
    ("leaderboard", {"years": "1-2-3"}), ("elo", {"tour": "W", "surface": "Clay"}), ("elo", {"tour": "X", "surface": "Ice"}), ("dynamics", {"tour": "W"}), ("dynamics", {"tour": "?"}),
    ("h2h", {"a": LAVER}), ("h2h", {"a": MEN[0], "b": WOMEN[0]}), ("h2h", {"a": MEN[0], "b": "M206909"}), ("stats", {"players": "M104925,nobody", "surface": "Mud", "start": "bad"}),
    ("dynamics", {"tour": "W", "week": "2012-07-09"}), ("dynamics", {"week": "garbage"}), ("tournaments", {"name": "ATP Finals", "season": "1971"}),
    ("tournaments", {"tour": "W", "name": "WTA Finals", "season": "1977"}), ("geotennis", {"tour": "X", "view": "moon", "region": "Atlantis", "date": "soon"}),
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
        assert len(stats.together(ids, None, None, "", "tour")) == 5


@pytest.mark.parametrize("tour,star", [("M", "M104925"), ("W", "W200033")])
def test_ds(tour, star):
    ds = page("ds")
    for x in ds.MEASURES:
        for y in ("win_pct", "log_rank", "titles"):
            assert len(ds.one(tour, 100, y, x, [star], True)) == 5 == len(ds.one(tour, 300, y, x))
    for groups in ([[], []], [["ace"], None], [["ace", "df"], ["height", "log_rank"]]):
        assert len(ds.many(tour, 100, "win_pct", groups)) == 4 == len(ds.many(tour, 100, "titles", groups, True))


def test_leaderboard_bars():
    leaders = page("leaderboard")
    big, slams = (json.loads(leaders.board(kind, "M", [1968, 2026], "All", None, "auto", 10)[0]) for kind in ("big", "slams"))
    first = big["rows"][0]
    assert first["name"] == "Novak Djokovic" and first["ioc"] == "SRB" and sum(first["parts"]) == first["value"]
    assert all(sum(int(t[1]) for t in r["tip"]) == r["value"] for r in slams["rows"])
    rows, least = leaders.leaders("win_pct", "M", [2025, 2025])
    assert len(rows) >= 30 and least < 300      # the automatic minimum fits a short period
    assert json.loads(leaders.board("win_pct", "M", [1877, 1880], None, None, "500", 10)[0])["rows"] == []


def test_elo_shows_real_ranks():
    now = json.loads(page("elo").lists("M", "All")[0])["rows"]
    assert any(r["note"] in ("ranked 1", "ranked 2", "ranked 3") for r in now)


def test_h2h_fills_in_the_opponent():
    h2h = page("h2h")
    assert h2h.pair() == (None, None) and h2h.pair(b="M104745") == ("M104925", "M104745")
    assert h2h.pair("W200033") == ("W200033", "W200748")
    assert h2h.pair(NOBODY, MEN[0]) == (NOBODY, MEN[0])


def test_career_charts():
    from tennisvis.charts import career
    f = queries.career("M104925")
    assert sum(r["name"] == "W" for r in career.slam_results(f).values()) >= 24
    rates = {name: share for group in career.win_rates(f[f.tier.isin(queries.TOUR)]) for name, share, *_ in group}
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
    dynamics.slam_lines(ids, "titles", "age", "slams")
    dynamics.ranking(tour, "1999-05-05")
    dynamics.ranking(tour, None)
    src, options, view, men = geo.start(tour, "place", "place")
    assert src.startswith(f"/feed/map?tour={tour}&v=") and view == ("place" if tour == "M" else "country") and men == "place" and options[0]["disabled"] is (tour == "W")
    for kind in leaders.BOARDS:
        for years, surface in (([1877, 2026], "All"), ([1968, 2026], "Clay"), ([1877, 1880], "Carpet")):
            leaders.board(kind, tour, years, surface, None, "100", 20)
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


def test_search_joins_names_and_invents_no_pairs():
    found = lambda q: [x["name"] for x in json.loads(feeds._feeds["search"](q=q))]      # noqa: E731
    assert found("xinyu wang") == ["Xin Yu Wang"] == [r["name"] for r in queries.people("W", text="xinyu wang", active=False)]
    assert queries.people("W", text="nadal", active=False) == []       # not Selina Dal...
    assert [queries.people("M", text=q, active=False) for q in ("justine", "amanda")] == [[], []]     # not Justin Engel: a woman has this name
    assert queries.search("a" * 100_000) == []                         # and quickly
    assert found("davis cup") == found("laver cup") == found("nobody has this name") == []
    assert found("graf seles") == ["Steffi Graf v Monica Seles"] and found("li na sharapova") == ["Na Li v Maria Sharapova"]
    assert found("sampras v alcaraz") == ["Pete Sampras v Carlos Alcaraz"]        # who never met needs the v


def test_new_tournaments_are_found():
    """Every tour event of this season has its place in the finder and in the list of tournaments, also after few editions."""
    for tour in "MW":
        played = {r["name"] for r in db.rows("select distinct name from events where tour=? and counts and champion_id is not null and season=(select max(season) from events)", tour)}
        assert played <= {r["name"] for r in queries.tournaments(tour)}


def test_a_player_below_the_tour_says_what_is_missing():
    for tour in "MW":
        text = " ".join(texts(page("about").layout()))
        assert not ui.missing(tour) or ui.missing(tour)[1][1:] in text
        if ui.missing(tour):
            levels, note, end = ui.missing(tour)
            below = f"""from players p where tour='{tour}' and rank_now is not null and wins+losses<0.3*(all_wins+all_losses) and
                exists (select 1 from apps a where a.player_id=p.player_id and a.tier in {levels if len(levels) > 1 else f"('{levels[0]}')"} and a.start>date '{end}'-150)"""
            some = [db.rows(f"select player_id {below} order by {by} limit 1")[0]["player_id"] for by in ("rank_now", "all_wins+all_losses")]       # a known one, and one with few matches
            some += [r["player_id"] for r in db.rows(f"select player_id from players where tour='{tour}' and rank_now<600 and last_date<date '{end}'-200 and wins+losses<0.3*(all_wins+all_losses) limit 1")]
            assert all(note in " ".join(texts(page("player").layout(pid=pid))) for pid in some), some
    for pid in ("W216347", "W211701", "M111460", "M209259"):        # Swiatek and Siniakova play on the tour. Halys and Fery left the ITF events before 2026
        assert "we have no results" not in " ".join(texts(page("player").layout(pid=pid)))


def test_playing_now_means_the_same_everywhere():
    """Somebody on the newest list whose last match we have is old: in the list of players and on their own page."""
    for tour in "MW":
        for r in db.rows("select player_id from players where tour=? and rank_now is not null and last_date<? order by rank_now limit 2", tour, queries.year_before(tour)):
            p = queries.player(r["player_id"])
            assert queries.playing(p) and not queries.recent(p) and queries.people(tour, text=p["name"], active=True)
            assert f" {p['first_season']} to {p['last_season']}" not in " ".join(texts(page("player").band(p)))


def test_every_match_of_a_big_draw_has_its_place():
    """A match with the number of another tournament makes a draw too large, as in Rome 2026."""
    big = db.rows("select e.tour, e.name, e.season, e.draw_size, count(*) n from events e join apps a using(event_id) where a.won and e.tier in ('G','M') and e.season>=2025 and a.round not in ('BR','RR') group by all")
    assert big and [r for r in big if r["draw_size"] and r["n"] >= r["draw_size"]] == []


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


# ---- mistakes found by the review of December 2026 ----

def texts(node):
    """Every piece of text in some page parts, in order."""
    if isinstance(node, (list, tuple)):
        return [t for n in node for t in texts(n)]
    if hasattr(node, "children"):
        return texts(node.children)
    return [] if node is None else [str(node)]


@pytest.mark.parametrize("tour", ["M", "W"])
@pytest.mark.parametrize("surface", [None, "Hard", "Clay", "Grass"])
def test_percentages_are_percentages(tour, surface):
    for kind, (label, _, form, _) in queries.BOARDS.items():
        if "%" in form:
            for first, last in ((1968, 2026), (2003, 2014)):
                assert all(0 <= r["value"] <= 100 for r in queries.leaders(kind, tour, first, last, surface, 20, 50)), (label, first)


def test_leaderboard_does_not_depend_on_its_length():
    for kind in ("win_pct", "hold", "deciders"):
        boards = [page("leaderboard").board(kind, "W", [1968, 2026], "All", None, "auto", n) for n in (10, 20, 30)]
        assert len({(b[2], tuple(r["id"] for r in json.loads(b[0])["rows"][:10])) for b in boards}) == 1


def test_open_era_starts_on_its_first_day():
    king = next(r for r in queries.title_board("W", 1968, 2026, None, True) if r["player_id"] == "W200190")
    assert king["slams"] == 8 == sum(t["player_id"] == "W200190" for t in queries.slam_titles("W"))


def test_weeks_at_the_top_keep_estimates_apart():
    men = {w["player_id"]: w for w in queries.weeks_at_top("M")}
    assert [men[p]["official"] for p in ("M104925", "M103819", "M101948")] == [428, 310, 286]
    assert all(w["official"] + w["guess"] == w["n"] for w in men.values()) and men["M104925"]["guess"] == 0
    women = {w["player_id"]: w["official"] for w in queries.weeks_at_top("W")}
    assert women["W200414"] == 377
    assert ("est." in str(page("dynamics").weeks_card("M")[1])) == any(w["guess"] for w in men.values())


@pytest.mark.parametrize("pid", [LAVER, "M100119", "M100437", "W200144", "W200033", MEN[0]])
def test_titles_agree(pid):
    f, titles = queries.career(pid), queries.titles_of(pid)
    assert queries.player(pid)["titles"] == len(titles)
    body = next(x for x in page("player").seasons_table(f, [], titles)._traverse() if type(x).__name__ == "Tbody")
    assert sum(int(t) for row in body.children for t in texts(row.children[-2]) if t) == len(titles)
    assert int(f.title.sum()) == len(titles)
    numbers = texts(page("records").summary(queries.records(pid), (pid, *[None] * 8, "tour")))
    assert numbers[numbers.index("Titles") + 1] == str(len(titles))


def test_season_links_open_the_matches_of_the_season():
    days = page("player").days
    f = queries.career(MEN[0])
    g = f[(f.season == 2019) & f.tier.isin(queries.TOUR)]
    won = queries.records(MEN[0], **days((g.day.min(), g.day.max()))).query("status != 'W/O'").won
    assert (int(won.sum()), int((~won).sum())) == (57, 11)
    f = queries.career("W200144")
    g = f[(f.season == 1973) & (f.event == "Australian Open")]
    assert len(g) == len(queries.records("W200144", event="Australian Open", **days((g.day.min(), g.day.max())))) == 5


def test_rivals_of_one_tour():
    assert page("h2h").pair(MEN[0], WOMEN[0]) == (MEN[0], MEN[1])
    evert, navratilova, graf, seles = (queries.player(p) for p in ("W200259", "W200293", "W200414", "W200652"))
    rows, note = page("h2h").tale(evert, navratilova)
    assert "1987" in note and not any("ranking" in r[0].lower() or "No. 1" in r[0] for r in rows)
    weeks = next(r for r in page("h2h").tale(graf, seles)[0] if r[0] == "Weeks at No. 1")
    assert (weeks[1], weeks[2]) == ("377", "178")


def test_draws_of_every_group_stage():
    """Finals with groups, and events played only in groups."""
    odd = db.rows("""select tour, name, event_id from events where counts and tier in ('F','O','T','D') and event_id in (select event_id from apps where round='RR')""")
    assert len(odd) > 100
    with ThreadPoolExecutor(2) as pool:
        for _ in pool.map(lambda e: page("tournaments").draw(e["name"], "", queries.bracket(e["event_id"])), odd[::max(1, len(odd) // 150)]):
            pass


def test_every_tab_carries_the_whole_name():
    assert site.app.title == "果子狸のTennisVis"
    for p in dash.page_registry.values():
        title = p["title"](**{"pid": MEN[0]}) if callable(p["title"]) else p["title"]
        assert title == "果子狸のTennisVis" if p["path"] == "/" else title.endswith(" | 果子狸のTennisVis"), p["module"]


def test_the_name_has_its_own_characters():
    with site.server.test_request_context("/"):
        text = json.dumps(site.layout().to_plotly_json(), default=lambda x: x.to_plotly_json(), ensure_ascii=False)
    assert text.index("果子狸の") < text.index("TennisVis") < text.index("A Tennis Data Hub")
    assets = Path(site.app.config.assets_folder)
    face = next(line for line in (assets / "style.css").read_text(encoding="utf-8").splitlines() if "Guozili; src" in line)
    assert (assets / re.search(r"url\((.+?)\)", face)[1]).exists() and all(f"U+{ord(c):04X}" in face for c in "果子狸の")


def test_the_finder_finds_more_than_players():
    ask = feeds._feeds["search"].__wrapped__ if hasattr(feeds._feeds["search"], "__wrapped__") else feeds._feeds["search"]
    first = {q: next(iter(json.loads(ask(q=q))), {}) for q in ("wimbledon", "french open", "rome", "nadal v federer", "swiatek vs. sabalenka", "sinner", "x v y", "")}
    assert first["wimbledon"]["event"] == "Wimbledon" and first["french open"]["event"] == "Roland Garros" and first["rome"]["event"].startswith("Rome")
    assert (first["nadal v federer"]["a"], first["nadal v federer"]["b"]) == ("M104745", "M103819") and first["swiatek vs. sabalenka"]["a"] == "W216347"
    assert first["sinner"]["id"] == "M206173" and "event" not in first[""]
    found = {q: json.loads(ask(q=q)) for q in ("wimbledon 1987", "us open 2024", "wimbledon 1943", "jimmy connors 1978", "sinner alcaraz", "carlos alcaraz jannik sinner", "nadal djokovic", "zzzz qqqq")}
    assert {(r["event"], r["season"], r["tour"]) for r in found["wimbledon 1987"]} == {("Wimbledon", 1987, "M"), ("Wimbledon", 1987, "W")} and found["us open 2024"][0]["name"] == "US Open 2024"
    assert found["wimbledon 1943"][0]["event"] == "Wimbledon" and "season" not in found["wimbledon 1943"][0]       # not played: the tournament
    assert found["jimmy connors 1978"][0]["name"] == "Jimmy Connors" and found["zzzz qqqq"] == []
    assert [[(r["a"], r["b"]) for r in found[q]] for q in ("sinner alcaraz", "carlos alcaraz jannik sinner")] == [[("M206173", "M207989")], [("M207989", "M206173")]]
    assert found["nadal djokovic"][0]["name"] == "Rafael Nadal v Novak Djokovic"


def test_search_order():
    first = {q: next(iter(queries.search(q, None, 5)), {}).get("name") for q in ("li na", "wu", "will", "%%", "__")}
    assert first == {"li na": "Na Li", "wu": "Yibing Wu", "will": "Serena Williams", "%%": None, "__": None}


def test_old_players_are_not_judged_by_a_few_late_matches():
    cover = compare.coverage({p: queries.career(p) for p in ("M100437", MEN[0])})
    assert cover["M100437"][3] and not cover[MEN[0]][3]


def test_records_say_why_there_is_nothing():
    words = " ".join(texts(page("records").summary(queries.records("W213476"), ("W213476", *[None] * 8, "tour"))))
    assert "Yanchong Chen" in words and "no match is in the data" in words and "Remove one" not in words


@pytest.mark.parametrize("pid", ["W250000", "M100028", "W230384"])
def test_opponents_without_a_country(pid):
    """A missing country is nan in a frame, and nan counts as true."""
    with site.server.test_request_context("/"):
        assert page("records").search(0, "lite", pid, *[None] * 8, "tour") is not None


def test_finals_are_finals():
    """The last round of a team event is not a final of its own, so finals agree with titles and with the leaderboard."""
    for tour, pid in (("M", MEN[1]), ("W", "W216347"), ("M", "M104925"), ("W", "W200414")):
        f = queries.career(pid)
        played = f[f.tier.isin(queries.TOUR) & queries.finals(f)]
        board = {r["player_id"]: r["value"] for r in queries.leaders("finals", tour, 1877, 2100, None, 0, 400)}
        titles = {r["player_id"]: r["value"] for r in queries.leaders("titles", tour, 1877, 2100, None, 0, 400)}
        assert len(played) == board[pid] and played.won.sum() == titles[pid] == len(queries.titles_of(pid))
        assert set(queries.records(pid, round_="F").index) == set(played.index)
    clay = queries.leaders("titles", "M", 1968, 2100, "Clay", 0, 3, True)
    assert [r["name"] for r in clay] == ["Rafael Nadal", "Guillermo Vilas", "Thomas Muster"] and clay[0]["value"] >= 63


def test_names_with_apostrophes_are_found():
    for typed in ("christopher o'connell", "o’connell", "oconnell", "O`Connell"):
        assert "Christopher O'Connell" in [r["name"] for r in queries.search(typed)]
    assert queries.search("mcenroe")[0]["name"] == "John McEnroe" and queries.search("auger-aliassime")


@pytest.mark.parametrize("address", ["/h2h?a=M104745&a=M103819&b=M104925", "/records?player=M104745&player=M103819", "/leaderboard?tour=W&tour=M", "/tournaments?name=Wimbledon&name=Rome",
                                     "/stats?players=M104925&surface=Hard&surface=Clay", "/ds?tour=W&tour=M&x2=ace&x2=df", "/?tour=W&tour=M"])
def test_an_address_that_names_something_twice(address):
    path, search = address.split("?")
    outputs = [{"id": "_pages_content", "property": "children"}, {"id": "_pages_store", "property": "data"}]
    body = {"output": ".._pages_content.children..._pages_store.data..", "outputs": outputs, "changedPropIds": ["_pages_location.pathname"], "state": [],
            "inputs": [{"id": "_pages_location", "property": "pathname", "value": path}, {"id": "_pages_location", "property": "search", "value": "?" + search}]}
    assert site.server.test_client().post("/_dash-update-component", json=body).status_code == 200


def test_ds_reads_its_address():
    def read(**given):
        found = {str(getattr(x, "id", None)): x.value for x in page("ds").layout(**given)._traverse() if hasattr(x, "value")}
        return [found[f"ds-{k}"] for k in ("tour", "min", "y", "x", "y2", "show")], [k for id, value in found.items() if "ds-x2" in id for k in value]
    with site.server.test_request_context("/"):
        assert read(tour="W", min="200", y="log_rank", x="height", y2="titles", x2="ace,df,nonsense", show="W216347,M104925") == (["W", 200, "log_rank", "height", "titles", ["W216347"]], ["ace", "df"])
        assert read(tour="X", min="7", y="?", x2="none") == (["M", 100, "win_pct", "dominance", "win_pct", []], [])


def test_elo_page_tells_the_truth():
    for tour in "MW":
        r = queries.favourites(tour, 2025)
        assert r["n"] > 2000 and 70 > r["elo"] > r["rank"] > 60
