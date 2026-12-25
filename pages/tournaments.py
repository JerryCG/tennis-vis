import re
from collections import Counter

import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import moving

dash.register_page(__name__, path="/tournaments", name="Tournaments", title="Tournaments: every draw and its champion | 果子狸のTennisVis")
ROUNDS = {"R128": "Round of 128", "R64": "Round of 64", "R32": "Round of 32", "R16": "Round of 16", "QF": "Quarterfinals", "SF": "Semifinals", "AF": "All-comers final", "F": "Final"}
BIG = (*queries.SLAMS, "ATP Finals", "WTA Finals", "Olympics")
# The leaderboard for the level of an event. All other events: all titles.
LEADERS = {"Grand Slam": ("slams", "Most Grand Slam titles"), "Olympics": ("olympics", "Most Olympic titles"), **dict.fromkeys(("ATP Finals", "WTA Finals"), ("tourfinals", "Most Tour Finals titles")),
           **dict.fromkeys(("Masters 1000", "WTA 1000", "Tier I"), ("masters", "Most titles at 1000 events"))}
OF = {"M": "men’s", "W": "women’s"}
NEAR = 3        # an edition so many years away may stand for the one that was asked for
SAME = [("ATP Finals", "WTA Finals"), ("Canada Masters", "Canadian Open")]      # one event, two names
SLOTS = {"Hard": 7, "Clay": 2, "Grass": 8}      # the colours of the surfaces, as in theme.SURFACE_COLORS
SET = re.compile(r"(\d+)-(\d+)(?:\((\d+)\))?")
FAMILY = {"de", "del", "della", "di", "da", "dos", "du", "van", "von", "der", "den", "ten", "ter", "le", "la", "el", "al", "ul", "o", "o'hara", "ugo"}      # a family name begins at these words


# ---- small texts ----

def ordinal(n):
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def hours(minutes):
    return f"{int(minutes) // 60}h {int(minutes) % 60:02d}m"


def seed(text):
    """A seeding as a number. Sources also write "6/ITF", or an entry such as "Q" or "WC"."""
    found = re.match(r"\d+", str(text or ""))
    return int(found[0]) if found else None


def first_names(name):
    """How many of the words are first names: 1 in "Felix Auger Aliassime", 2 in "Juan Carlos Ferrero" and in "Juan Martin del Potro"."""
    words, known = name.split(), queries.first_names()
    n = min(1, len(words) - 1)
    while 0 < n < len(words) - 1 and words[n].lower() not in FAMILY and (words[n] in known or len(words[n]) < 3):
        n += 1
    return n


def level(event):
    return "Tour event" if event["label"] == "Tour" else event["label"]


def sets(score):
    """A score that breaks only between sets, never inside one."""
    return [part for one in (score or "").split() for part in (html.Span(one, className="tn-set"), " ")][:-1]


def link(tour, name, season):
    return ui.url("/tournaments", tour=tour, name=name, season=season)


def counterpart(name, tour, year=None):
    """The same event on one tour, under the name it has there in that year or nearest to it, or None."""
    tries = [name, name.removesuffix(" Masters"), f"{name} Masters", *(b for pair in SAME for a, b in (pair, pair[::-1]) if a == name)]
    found = {n: min(abs(r["season"] - int(year or r["season"])) for r in queries.editions(tour, n)) for n in tries if queries.editions(tour, n)}
    return min(found, key=found.get, default=None)


def with_keys(rows):
    """[(key, label, edition)] newest first. The key is the season, or the first day where a season had several editions."""
    seen, many = set(), Counter(r["season"] for r in rows)
    out = []
    for r in rows:
        key = str(r["start"]) if r["season"] in seen else str(r["season"])
        out.append((key, f"{r['season']} ({r['start']:%b})" if many[r["season"]] > 1 else str(r["season"]), r))
        seen.add(r["season"])
    return out


def find(tour, name, season):
    """What an address asks for: the tour, the name of the event there, its editions with their keys, which of them is asked for or nearest, how many years
    away that is, and a sentence if the name is unknown. No editions: only the other tour has the event."""
    tour, note, year = tour if tour in ui.TOUR_NAMES else "M", None, re.match(r"\d{4}", str(season or ""))
    known = name and (counterpart(name, tour, year and year[0]) or next((name for t in ui.TOUR_NAMES if queries.editions(t, name)), None))
    if not known:
        newest = queries.newest_slam(tour)
        note = name and "We have no tournament of that name. Here is the newest Grand Slam."
        known, season = newest["name"], None if name else season
        season = season or newest["season"]
    keyed = with_keys(queries.editions(tour, known))
    at = next((i for i, (k, _, _) in enumerate(keyed) if k == str(season)), None)
    if at is None and year and keyed:
        at = min(range(len(keyed)), key=lambda i: abs(keyed[i][2]["season"] - int(year[0])))
    return tour, known, keyed, at or 0, abs(keyed[at or 0][2]["season"] - int(year[0])) if keyed and year and not note else 0, note


# ---- the draw ----

def entrants(matches):
    """How many played, if every match is known: in a knockout all but one lose once. The draw sizes in the sources are often rounded up."""
    players = {p for m in matches for p in (m["player_id"], m["opp_id"])}
    lost = sum(m["round"] not in ("RR", "BR") for m in matches)
    return len(players) if None not in players and (lost == len(players) - 1 or any(m["round"] == "RR" for m in matches)) else None


def tree(matches):
    """The knockout draw, followed back from the final, for the bracket chart: rounds, players, and matches from top to bottom.
    "guess" says that the order from top to bottom is not in the data."""
    rounds = [r for r in ROUNDS if any(m["round"] == r for m in matches)]
    finals = [m for m in matches if m["round"] == "F"]
    if len(finals) != 1 or len(rounds) < 2:
        return None
    won = {(m["round"], m["player_id"]): m for m in matches if m["player_id"]}

    def node(m, r):
        came = [next(((won[rounds[i], p], i) for i in range(r - 1, -1, -1) if (rounds[i], p) in won), None) for p in (m["player_id"], m["opp_id"])]
        kids = [node(*c) for c in came if c]
        seeds = [s for s in (seed(m["seed"]), seed(m["opp_seed"])) if s]
        numbers = [n for k in kids for n in (k["low"], k["high"])] or [m["match_num"] or 0]
        return {"m": m, "r": r, "kids": kids, "low": min(numbers), "high": max(numbers), "seed": min([k["seed"] for k in kids] + seeds, default=999)}
    top = node(finals[0], len(rounds) - 1)
    every, todo = [], [top]
    while todo:
        n = todo.pop()
        every.append(n)
        todo += n["kids"]
    pairs = [sorted(n["kids"], key=lambda k: k["low"]) for n in every if len(n["kids"]) == 2]
    numbered = 10 * sum(a["high"] > b["low"] for a, b in pairs) <= len(pairs)       # do match numbers follow the places in the draw?

    by_round, found = [[] for _ in rounds], {}

    def place(n, outside_first):
        if numbered:
            n["kids"].sort(key=lambda k: k["low"])
        else:               # as in a real draw: the best seeds at the outer ends
            n["kids"].sort(key=lambda k: k["seed"], reverse=not outside_first)
        for i, k in enumerate(n["kids"]):
            place(k, i == 0)
        by_round[n["r"]].append(n)
    place(top, True)
    for i, n in enumerate(n for r in by_round for n in r):
        n["i"] = i

    def who(m, side):
        pid = m[side + ("id" if side else "player_id")]
        mark = seed(m[side + "seed"]) or m[side + "entry"] or m[side + "seed"]
        if pid not in found:
            name = m[side + "name"] or "Unknown"
            found[pid] = [pid, name, m[side + "ioc"], mark, first_names(name)]
        return list(found).index(pid)
    out = []
    for n in (n for r in by_round for n in r):
        m = n["m"]
        pair = [who(m, ""), who(m, "opp_")]
        flip = len(n["kids"]) == 2 and n["kids"][0]["m"]["player_id"] == m["opp_id"]
        chance = queries.elo_chance(m["elo"], m["opp_elo"], m["player_id"][0], m["best_of"]) if m["elo"] and m["opp_elo"] else None
        out.append([n["r"], -1, pair[::-1] if flip else pair, int(flip), m["score"] or "", m["status"], m["minutes"], chance and round(100 * chance)])
        for k in n["kids"]:
            out[k["i"]][1] = n["i"]
    return {"rounds": [[r, ROUNDS[r]] for r in rounds], "players": list(found.values()), "matches": out, "guess": not numbered}


def groups(matches):
    """Round-robin groups, found from who played whom, with their standings."""
    played = [m for m in matches if m["round"] == "RR" and m["opp_id"]]
    group = {}
    for m in played:
        a, b = group.setdefault(m["player_id"], {m["player_id"]}), group.setdefault(m["opp_id"], {m["opp_id"]})
        if a is not b:
            a |= b
            for p in b:
                group[p] = a
    through = {p for m in matches if m["round"] in ("SF", "F") for p in (m["player_id"], m["opp_id"])}
    out = []
    for members in {id(g): g for g in group.values()}.values():
        table = {p: Counter() for p in sorted(members)}        # a set has another order after every start
        for m in (m for m in played if m["player_id"] in members):
            for p, name, ioc, won, sets, lost in ((m["player_id"], m["name"], m["ioc"], 1, m["sets"], m["opp_sets"]), (m["opp_id"], m["opp_name"], m["opp_ioc"], 0, m["opp_sets"], m["sets"])):
                table[p].update(won=won, lost=1 - won, sets=sets or 0, sets_lost=lost or 0)
                table[p]["who"] = (name, ioc)
        rows = sorted(table.items(), key=lambda x: (x[0] not in through, -x[1]["won"], x[1]["lost"], x[1]["sets_lost"] - x[1]["sets"]))
        out.append([{"p": html.Span([ui.flag(t["who"][1]), ui.player_link(p, t["who"][0])]), "m": ui.record(t["won"], t["lost"]), "s": ui.record(t["sets"], t["sets_lost"]),
                     "t": html.Span("Through", className="tn-through") if p in through else ""} for p, t in rows])
    return out


# ---- the champion ----

def scoreboard(now, final):
    """The final as a scoreboard, the champion large."""
    sets = SET.findall(now["final_score"] or "")
    status = final["status"] if final else ""

    def side(pid, name, ioc, number, me):
        cells = []
        for s in sets:
            mine, theirs = int(s[me]), int(s[1 - me])
            cells.append(html.Span([str(mine), html.Sup(s[2]) if s[2] and mine < theirs else None], className=" ".join(["win"] * (mine > theirs) + ["tens"] * (max(mine, theirs) > 9)) or None))
        return html.Div([html.Img(src=f"/assets/flags/{ioc if ioc and len(ioc) == 3 else 'none'}.svg", alt=ui.flag_name(ioc), title=ui.flag_name(ioc)),
                         html.Div([html.Div([html.Span("Runner-up" if me else "Champion"), html.Small(f"Seed {seed(number)}") if seed(number) else None], className="tn-role"),
                                   ui.player_link(pid, name, className="tn-who")]),
                         html.Div(cells, className="tn-sets")], className="tn-line second" if me else "tn-line")
    note = {"RET": "The runner-up retired.", "W/O": "The final was not played: a walkover.", "DEF": "The runner-up was defaulted."}.get(status)
    return html.Div([side(now["champion_id"], now["champion"], now["ioc"], final and final["seed"], 0),
                     side(now["finalist_id"], now["finalist"], final and final["opp_ioc"], final and final["opp_seed"], 1) if now["finalist_id"] else None,
                     html.P(note, className="note") if note else None], className="tn-board")


def facts(now, rows, matches):
    """The way to the title in a few numbers."""
    pid, out = now["champion_id"], []
    before = [r for r in rows if r["champion_id"] == pid and r["start"] < now["start"]]
    out.append(ui.tile("Title here", ordinal(len(before) + 1), f"Last won in {before[0]['season']}" if before else "Never won it before"))
    path = [m for m in matches if m["player_id"] == pid and m["status"] != "W/O"]
    if len(path) > 1:
        lost = sum(m["opp_id"] == pid and m["status"] != "W/O" for m in matches)
        if all(m["sets"] is not None for m in path):
            out.append(ui.tile("Sets on the way", ui.record(sum(m["sets"] for m in path), sum(m["opp_sets"] or 0 for m in path)), f"in {len(path)} wins" + (f" and {lost} loss" if lost else "")))
        if all(m["minutes"] for m in path):
            total = sum(m["minutes"] for m in path)
            out.append(ui.tile("Time on court", hours(total), f"{hours(total / len(path))} a match"))
        seeds = {(seed(m["opp_seed"]), m["opp_name"]) for m in path if seed(m["opp_seed"])}
        if seeds:
            best = min(seeds)
            out.append(ui.tile("Seeds beaten", len(seeds), f"Highest: {best[1]} ({best[0]})"))
    two = (pid, now["finalist_id"])
    met = queries.rivalries((two,)).get(two)       # the same score as on Head to Head
    if met:
        n = sum(met)
        out.append(ui.tile(f"Against {now['finalist']}", ui.record(*met), dcc.Link(f"All {n} meetings" if n > 2 else "Both meetings" if n == 2 else "Their only meeting", href=ui.url("/h2h", a=pid, b=now["finalist_id"]) + "#meetings")))
    return html.Div(out, className="tiles tn-facts")


# ---- the page ----

def layout(tour="M", name=None, season=None, **_):
    return page(tour, name, season)


@queries.cached(keep=2)
def page(tour, name, season):
    asked, (tour, name, keyed, at, away, note) = season, find(tour, name, season)
    if away > NEAR or not keyed:
        theirs = find("W" if tour == "M" else "M", name, season)
        there = theirs[2] and not theirs[4] and theirs[2][theirs[3]][2]
        near = queries.events_near(tour, there["start"], there["surface"]) if there else ()
        if near or not keyed:
            return elsewhere(tour, name, keyed, at, theirs, near)
    key, label, now = keyed[at]
    if away:
        note = f"We have no {OF[tour]} {name} of {str(asked)[:4]}. Here is {label}, the nearest."
    rows, matches = [r for _, _, r in keyed], queries.bracket(now["event_id"])
    final = next((m for m in matches if m["round"] == "F" and m["player_id"] == now["champion_id"]), None)

    surface = {"Hard": "on hard court", None: ""}.get(now["surface"], f"on {str(now['surface']).lower()}")
    about = [f"{'' if now['label'] == name else level(now)} {surface}".strip()] + ([f"{entrants(matches)} players"] if entrants(matches) else []) + [f"from {ui.day(now['start'])}".replace(" ", "\u00a0")]
    board_name, board_text = LEADERS.get(now["label"], ("titles", "Most titles"))
    since, most = min(r["season"] for r in rows), titles(rows, now["surface"])
    repeated = most is not None       # a chart without children counts as empty
    return html.Div([
        ui.heading(f"{name} {label}", [f"{about[0][:1].upper()}{', '.join(about)[1:]}. ", html.A("All champions", href="#champions")], "/tournaments", ui.tour_switch("tn-tour", tour)),
        chooser(tour, name, keyed, at, key),
        note and html.P(note, className="tn-note", role="status"),
        html.Section([scoreboard(now, final), facts(now, rows, matches), medal(name, matches)], className="card tn-final") if now["champion_id"] else None,
        *draw(name, label, matches),
        html.Div([ui.card(html.H2("Most titles"), html.P(f"Since {since}", className="note top"), most) if repeated else None,
                  html.Section([html.H2("Champions"), None if repeated else html.P(f"Nobody has won it twice since {since}.", className="note top"), champions(tour, name, keyed, now)], className="card tn-past")],
                 className="tn-two" if repeated else None, id="champions"),
        ui.onward(*([dcc.Link("Compare the finalists", href=f"/stats?players={now['champion_id']},{now['finalist_id']}")] if now["champion_id"] and now["finalist_id"] else []),
                  dcc.Link(board_text, href=ui.url("/leaderboard", tour=tour, board=board_name)), dcc.Link("The newest champions", href="/latest")),
    ], className="stack")


def elsewhere(tour, name, keyed, at, theirs, near):
    """An edition that only the other tour had: say so, and offer what this tour played at that time."""
    other, title, editions, i = theirs[:4]
    key, label, _ = editions[i]
    offers = [html.Div([html.H3(dcc.Link(e["name"], href=link(tour, e["name"], e["season"]))), html.P(", ".join(filter(None, [level(e), (e["surface"] or "").lower(), f"from {ui.day(e['start'])}"]))),
                        html.P([ui.flag(e["ioc"]), ui.player_link(e["champion_id"], e["champion"]), " won"])]) for e in near]
    if keyed:
        lede = [f"We have no {OF[tour]} edition of this year. The nearest is ", dcc.Link(f"{name} {keyed[at][1]}", href=link(tour, name, keyed[at][0])), "."]
    else:
        lede = f"There is no {OF[tour]} tournament of this name."
    return html.Div([
        ui.heading(f"{title} {label}", lede, "/tournaments", ui.tour_switch("tn-tour", tour)),
        chooser(tour, name, keyed, None, key),
        ui.card(html.H2(f"{ui.TOUR_NAMES[tour]}’s tournaments at that time"), html.Div(offers, className="tn-near")) if near else None,
        ui.onward(dcc.Link(f"The {OF[other]} {title} {label}", href=link(other, title, key))),
    ], className="stack")


def chooser(tour, name, keyed, at, key):
    """One row: the big events, all others in a list, and the year. `at` is None where the tour had no such edition."""
    known = queries.tournaments(tour)
    big = [n for n in BIG if any(t["name"] == n for t in known)]
    others = [{"label": f"{t['name']} ({t['first']}–{t['last']})", "value": t["name"]} for t in known if t["name"] not in big]
    if keyed and name not in big and all(o["value"] != name for o in others):
        others.insert(0, {"label": name, "value": name})

    def event(n):
        seasons = {k for k, _, _ in with_keys(queries.editions(tour, n))}
        return dcc.Link(n, href=link(tour, n, key[:4] if key[:4] in seasons else None), className="on" if n == name else "")

    def step(i, way, text):
        if at is None or not 0 <= at + i < len(keyed):
            return html.Span(className=f"tn-step {way}", **{"aria-hidden": "true"})
        return dcc.Link(html.Span(f"{text}: {keyed[at + i][1]}"), href=link(tour, name, keyed[at + i][0]), className=f"tn-step {way}", title=keyed[at + i][1])
    return html.Div([
        html.Nav([event(n) for n in big], className="tn-big", **{"aria-label": "Big tournaments"}),
        ui.field("Other tournaments", dcc.Dropdown(id="tn-name", options=others, value=name if keyed and name not in big else None, placeholder="Other events", clearable=False, maxHeight=400), "tn-other"),
        html.Div([step(1, "back", "The one before"), ui.field("Year", ui.choice("tn-season", {k: t for k, t, _ in keyed}, key if at is not None else None, placeholder="Year", clearable=False, maxHeight=400)), step(-1, "on", "The next one")], className="tn-season", hidden=not keyed),
        dcc.Store(id="tn-at", data=[name, key]), dcc.Location(id="tn-go", refresh="callback-nav")], className="tn-pick", role="group", **{"aria-label": "Tournament and year"})


def third_place(name):
    return "Bronze medal" if name == "Olympics" else "Third place"


def medal(name, matches):
    third = next((m for m in matches if m["round"] == "BR"), None)
    return third and html.P([f"{third_place(name)}:", ui.flag(third["ioc"]), ui.player_link(third["player_id"], third["name"]), " beat ", ui.player_link(third["opp_id"], third["opp_name"]), f" {third['score'] or ''}."], className="tn-medal")


def draw(name, label, matches):
    """Groups, bracket, and a plain list of the matches that the bracket cannot show."""
    data, stage, cards = tree(matches), groups(matches), []
    if stage:
        cards.append(ui.card(html.H2("Groups" if len(stage) > 1 else "Round robin"), html.Div([ui.table({"p": "Player", "m": "Matches", "s": "Sets", "t": ""}, rows, numeric=("m", "s")) for rows in stage], className="tn-groups")))
    rows = [{"r": {"AF": ROUNDS["AF"], "BR": third_place(name)}.get(m["round"], m["round"]), "w": ui.player_link(m["player_id"], m["name"]), "l": ui.player_link(m["opp_id"], m["opp_name"]), "s": sets(m["score"]), "t": hours(m["minutes"]) if m["minutes"] else ""} for m in reversed(matches)]
    columns = {"r": "Round", "w": "Winner", "l": "Loser", "s": "Score", "t": "Time"}
    if data:
        cards.append(html.Section([html.H2("The draw"),
                                   ui.live("bracket", data=data, height=300, label=f"The draw of {name} {label}, round by round"),
                                   html.P("The results are exact. Which section stands above which is not in the data, so that order is only an estimate.", className="note") if data["guess"] else None,
                                   ui.table_view(columns, rows, label=f"All {len(matches)} matches in a list") if len(data["matches"]) < len(matches) else None], className="card tn-draw"))
    elif matches:
        cards.append(ui.card(html.H2("Matches"), ui.table(columns, rows, first=15, what="matches")))
    beside = data and len(cards) == 2 and len(stage) <= 2 and len(data["rounds"]) <= 2      # the finals of eight players
    return [html.Div(cards, className="tn-beside")] if beside else cards


def titles(rows, surface):
    """Who won it most, as moving bars. Nothing if nobody won it twice."""
    won = {}
    for r in rows:
        if r["champion_id"]:
            won.setdefault(r["champion_id"], {"player_id": r["champion_id"], "name": r["champion"], "ioc": r["ioc"], "years": []})["years"].append(r["season"])
    best = sorted((p for p in won.values() if len(p["years"]) > 1), key=lambda p: (-len(p["years"]), p["years"][-1]))
    if not best:
        return None
    data = moving.bars([p | {"n": len(p["years"])} for p in best], "n", slot=SLOTS.get(surface, 1), step=42, show=10, tip=lambda p: [["", years(p["years"])]])
    return ui.live("bars", data=data, height=42 * len(data["rows"]), label="Players with the most titles here")


def years(seasons):
    """2011, 2014–2016, 2019"""
    out = []
    for y in sorted(set(seasons)):
        if out and out[-1][1] == y - 1:
            out[-1][1] = y
        else:
            out.append([y, y])
    return ", ".join(str(a) if a == b else f"{a}, {b}" if b == a + 1 else f"{a}–{b}" for a, b in out)


def champions(tour, name, keyed, now):
    several = len({r["surface"] for _, _, r in keyed}) > 1
    rows = [{"y": dcc.Link(label, href=link(tour, name, key), className="here" if r is now else ""), "c": html.Span([ui.flag(r["ioc"]), ui.player_link(r["champion_id"], r["champion"])]) if r["champion_id"] else "",
             "f": ui.player_link(r["finalist_id"], r["finalist"]) if r["finalist_id"] else "", "s": sets(r["final_score"]), "u": r["surface"]} for key, label, r in keyed]
    return ui.table({"y": "Season", "c": "Champion", "f": "Runner-up", "s": "Final"} | ({"u": "Surface"} if several else {}), rows, first=10, what="champions")


@callback(Output("tn-go", "href"), Input("tn-tour", "value"), Input("tn-name", "value"), Input("tn-season", "value"), State("tn-at", "data"), prevent_initial_call=True)
def go(tour, other, season, at):
    """Another event keeps the year if there was an edition. Men or women keeps event and year, and the page says so if there was none."""
    name, key = at
    if dash.ctx.triggered_id == "tn-season":
        return link(tour, name, season)
    if dash.ctx.triggered_id == "tn-name":
        return link(tour, other, key[:4] if any(str(r["season"]) == key[:4] for r in queries.editions(tour, other)) else None) if other else dash.no_update
    return link(tour, counterpart(name, tour, key[:4]) or name, key[:4])


# The name of the tab and of the bookmark, a moment after Dash has written its own.
clientside_callback("at => { setTimeout(() => { const h = document.querySelector('h1'); if (h && location.pathname === '/tournaments') document.title = h.textContent + ' | 果子狸のTennisVis'; }, 60); return dash_clientside.no_update; }",
                    Output("tn-at", "modified_timestamp"), Input("tn-at", "data"))
