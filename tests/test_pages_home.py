"""Home and Latest: what an address opens, and what the page of the news says and leads to."""

import json
import os
import re
import sys
import threading
from pathlib import Path

os.environ["TENNISVIS_OFFLINE"] = "1"

import pytest
from werkzeug.serving import make_server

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


def test_home_shows_one_thing():
    """A title, one line that tells the meaning, two choices and the network. The second sentence is a part of its own: only wide screens have room for it."""
    with site.server.test_request_context("/"):
        page = json.loads(json.dumps(HOME.layout(), default=lambda x: x.to_plotly_json()))
    parts = list(everything(page))
    assert words(page) == "Grand Slam Champions Each stands between the Slams they won.  Bigger means more titles."
    assert " Bigger means more titles." in [x.get("children") for x in parts]
    assert [x["id"] for x in parts if "data-src" in x] == ["network"] and [x["id"] for x in parts if "options" in x] == ["net-tour", "net-era"]


def test_the_champions_know_what_else_stands_on_the_stage():
    """data-clear names the parts of the page that no champion may cover. A new class name in the bar or on the page would silently end that."""
    with site.server.test_request_context("/"):
        found = {c for x in everything([site.app.layout() if callable(site.app.layout) else site.app.layout, HOME.layout()]) for c in (x.get("className") or "").split()}
        named = next(x["data-clear"] for x in everything(HOME.layout()) if "data-clear" in x)
    assert {"brand", "group-button", "find", "session", "home-caption"} == set(re.findall(r"\.([\w-]+)", named)) <= found


def test_the_page_and_the_network_use_the_same_states():
    """The network tells the page by a class what it shows: the years, the list, or the list in little room."""
    assets = Path(site.__file__).parent / "assets"
    script, styles = (assets / "chart-network.js").read_text("utf8"), "".join((assets / f).read_text("utf8") for f in ("chart-network.css", "page-home.css"))
    states = {"net-timed", "net-listing", "net-tight"}
    assert set(re.findall(r"classList\.toggle\('(net-[\w-]+)'", script)) == states
    assert all("." + s in styles for s in states)
    sheets = re.search(r"const sheets = matchMedia\('([^']+)'\)", script).group(1)
    assert f"@media {sheets} {{" in styles       # where the list is a sheet from below


@pytest.fixture
def visitor():
    """A real browser at the site: visitor(width=..., has_touch=...) gives a page and its address. Needs: uv run --with playwright pytest -k "tap or typing" """
    play = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    server = make_server("127.0.0.1", 0, site.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with play.sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="msedge")
            except play.Error:
                pytest.skip("no browser")
            yield lambda **how: (browser.new_page(reduced_motion="reduce", **how), f"http://127.0.0.1:{server.server_port}")       # everything is at its place at once
            browser.close()
    finally:
        server.shutdown()


def test_a_tap_chooses_whoever_is_under_the_finger(visitor):
    """The list comes up as a sheet under the finger. The click that a browser sends after a tap must not reach it: it would open a profile or choose somebody else."""
    touch = """([x, y]) => ["pointerdown", "pointerup"].forEach(k => document.querySelector(".net-stage").dispatchEvent(
        new PointerEvent(k, { clientX: x, clientY: y, pointerType: "touch", pointerId: 9, bubbles: true })))"""       # the same without the click
    where = "location.pathname + location.search"
    page, address = visitor(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page.goto(address)
    page.wait_for_selector(".net-stage.begun")
    chosen = []
    for x, y in ((208, 473), (210, 643), (133, 443), (79, 458), (181, 504)):
        page.wait_for_timeout(800)
        page.evaluate(touch, [x, y])
        meant = page.evaluate(where)
        page.locator(".net-shut").click()
        page.wait_for_timeout(800)
        page.touchscreen.tap(x, y)
        page.wait_for_timeout(700)
        assert page.evaluate(where) == meant
        chosen.append(meant)
        page.locator(".net-shut").click()
    assert sum(c.startswith("/?who=") for c in chosen) >= 3


def test_typing_on_all_players_needs_no_click(visitor):
    """The page puts the focus into its search, also when a link led there. On other pages the focus goes to the title."""
    page, address = visitor(viewport={"width": 1440, "height": 900})
    page.goto(f"{address}/about")
    page.evaluate("document.body.append(Object.assign(document.createElement('i'), {id: 'same-visit'}))")
    page.get_by_role("button", name="Players", exact=True).click()
    page.get_by_role("link", name="All Players").first.click()
    page.wait_for_selector("#pl-q")
    page.wait_for_timeout(900)
    page.keyboard.type("nadal", delay=60)
    page.wait_for_timeout(900)
    assert page.input_value("#pl-q") == "nadal" and page.locator("#same-visit").count() == 1
    page.get_by_role("button", name="Rankings", exact=True).click()
    page.get_by_role("link", name="Elo").first.click()
    page.wait_for_function("document.activeElement.matches('#content h1')")


def test_a_tap_on_back_leads_to_the_lists_as_they_were(visitor):
    """The Back button opens the lists again that were open when the visitor left, and no others."""
    page, address = visitor(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    lists = lambda: page.evaluate("[...document.querySelectorAll('#content .show-all')].map(b => b.getAttribute('aria-expanded'))")       # noqa: E731

    page.goto(f"{address}/latest")              # opened without scrolling
    page.wait_for_selector("#champions .show-all")
    page.locator("#champions .show-all").evaluate("b => b.click()")
    open_ones = lists()
    page.evaluate("document.querySelector('#champions li:last-child a[href^=\"/player/\"]').click()")
    page.wait_for_selector(".pl-grid")
    page.go_back()
    page.wait_for_function("document.querySelector('#champions .show-all')?.getAttribute('aria-expanded') === 'true'")
    assert lists() == open_ones and open_ones.count("true") == 1

    page.goto(f"{address}/dynamics")            # the weeks at No. 1 are opened, and closed again by a choice before leaving
    page.wait_for_selector("#weeks-body .show-all")
    page.locator("#weeks-body .show-all").evaluate("b => b.click()")
    page.locator("#content label", has_text="Women").first.click()
    page.wait_for_timeout(900)
    link = page.evaluate("[...document.querySelectorAll('#content a[href^=\"/geotennis\"]')].at(-1).getAttribute('href')")
    page.locator(f"#content a[href='{link}']").last.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    before, was = lists(), page.evaluate("scrollY")
    page.locator(f"#content a[href='{link}']").last.evaluate("a => a.click()")
    page.wait_for_function("location.pathname === '/geotennis' && !document.querySelector('#weeks-body')")
    page.go_back()
    page.wait_for_selector("#weeks-body .show-all")
    page.wait_for_function(f"Math.abs(scrollY - {was}) < 3")
    assert lists() == before and "true" not in before


def test_a_tap_on_a_link_changes_the_title_of_the_window(visitor):
    """Plotly gives its buttons the same attribute from which two pages take their title."""
    page, address = visitor(viewport={"width": 1440, "height": 900})
    page.goto(f"{address}/dynamics")
    page.wait_for_selector(".js-plotly-plot .modebar-btn", state="attached", timeout=15000)
    for href, title in (("/elo", "Elo"), ("/dynamics", "Dynamics"), ("/player/M104745", "Rafael Nadal"), ("/h2h?a=M104745&b=M103819", "Rafael Nadal v Roger Federer")):
        page.evaluate(f"TV.go('{href}')")
        page.wait_for_function(f"document.title.startsWith('{title}')")
        page.wait_for_timeout(500)
        assert page.title().startswith(title)


def test_a_tap_that_gets_no_answer_says_so(visitor):
    """One board is lost and the others come: the notice stays until this board is there or another page opens."""
    page, address = visitor(viewport={"width": 1440, "height": 900})
    lose = lambda r: r.fulfill(status=500) if "rec-table" in (r.request.post_data or "") else r.continue_()       # noqa: E731
    page.route("**/_dash-update-component*", lose)
    page.goto(f"{address}/records")
    page.wait_for_selector(".tv-lost")
    page.wait_for_timeout(900)
    assert page.locator(".tv-lost").count() == 1
    page.unroute("**/_dash-update-component*")
    page.evaluate("TV.go('/about')")
    page.wait_for_function("document.title.startsWith('About') && !document.querySelector('.tv-lost')")

    held = []                   # a board that fails after its page was left says nothing on the next one
    page.route("**/_dash-update-component*", lambda r: held.append(r) if "rec-table" in (r.request.post_data or "") else r.continue_())
    page.evaluate("TV.go('/records')")
    page.wait_for_function("document.title.startsWith('Records')")
    page.wait_for_timeout(900)
    page.evaluate("TV.go('/about')")
    page.wait_for_function("document.title.startsWith('About')")
    assert held
    for r in held:
        r.fulfill(status=500)
    page.wait_for_timeout(500)
    assert page.locator(".tv-lost").count() == 0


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
    assert "official list" in women and ui.official_end("W") in women and "/elo?tour=W" in links(latest["women"]) and "/dynamics?tour=W#top100" in links(latest["women"])
    assert "/dynamics?tour=M#top100" in links(latest["men"])
    assert ("estimated" in men and ui.day(estimated) in men and "/about#estimated" in links(latest["men"])) if estimated else f"official list, {ui.official_end('M')}" in re.sub(" +", " ", men)
    for tour in ("men", "women"):
        rows = json.loads(next(x["data-json"] for x in everything(latest[tour]) if "data-json" in x))["rows"]
        assert len(rows) == 10 and [r["value"] for r in rows] == sorted((r["value"] for r in rows), reverse=True)


def test_latest_says_who_won_where_and_when(latest):
    news = queries.latest_champions(8)
    assert [h for h in links(latest["champions"]) if "season=" in h] == [ui.url("/tournaments", tour=r["tour"], name=r["name"], season=r["season"]) for r in news]
    text = words(latest["champions"])
    assert all(r["champion"] in text and ui.day(r["start"])[:-5] in text for r in news)
    assert "Men’s Finals" not in text and "’s Slam" not in text       # a level only where the name does not say it
    surprises = queries.biggest_upsets(8)
    shares = [int(s) for s in re.findall(r"(\d+)%", words(latest["upsets"]))]
    assert len(shares) == 8 and shares == sorted(shares) and shares[-1] < 50 and "/elo#lead" in links(latest["upsets"])
    assert all(r["opp_name"] in words(latest["upsets"]) for r in surprises)
