import re
from collections import Counter

import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import moving


def title(name="Wimbledon", season=None, **_):
    return f"{name} {str(season or '')[:4]}".strip() + " | TennisVis"


dash.register_page(__name__, path="/tournaments", name="Tournaments", title=title)
ROUNDS = {"R128": "Round of 128", "R64": "Round of 64", "R32": "Round of 32", "R16": "Round of 16", "QF": "Quarterfinals", "SF": "Semifinals", "AF": "All-comers final", "F": "Final"}
SHORTCUTS = (*queries.SLAMS, "ATP Finals", "WTA Finals", "Olympics")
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


def link(tour, name, season):
    return ui.url("/tournaments", tour=tour, name=name, season=season)


def counterpart(name, tour):
    """The same event on the other tour, under the name it has there."""
    names = {t["name"] for t in queries.tournaments(tour)}
    tries = [name, name.removesuffix(" Masters"), f"{name} Masters", *(b for pair in SAME for a, b in (pair, pair[::-1]) if a == name)]
    return next((n for n in tries if n in names), "Wimbledon")


def with_keys(rows):
    """[(key, label, edition)] newest first. The key is the season, or the first day where a season had several editions."""
    seen, many = set(), Counter(r["season"] for r in rows)
    out = []
    for r in rows:
        key = str(r["start"]) if r["season"] in seen else str(r["season"])
        out.append((key, f"{r['season']} ({r['start']:%B})" if many[r["season"]] > 1 else str(r["season"]), r))
        seen.add(r["season"])
    return out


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
        table = {p: Counter() for p in members}
        for m in (m for m in played if m["player_id"] in members):
            for p, name, ioc, won, sets, lost in ((m["player_id"], m["name"], m["ioc"], 1, m["sets"], m["opp_sets"]), (m["opp_id"], m["opp_name"], m["opp_ioc"], 0, m["opp_sets"], m["sets"])):
                table[p].update(won=won, lost=1 - won, sets=sets or 0, sets_lost=lost or 0)
                table[p]["who"] = (name, ioc)
        rows = sorted(table.items(), key=lambda x: (x[0] not in through, -x[1]["won"], x[1]["lost"], x[1]["sets_lost"] - x[1]["sets"]))
        out.append([{"p": html.Span([ui.flag(t["who"][1]), ui.player_link(p, t["who"][0])]), "m": ui.record(t["won"], t["lost"]), "s": ui.record(t["sets"], t["sets_lost"]),
                     "t": html.Span("Through", className="tn-through") if p in through else ""} for p, t in rows])
    return out


# ---- the champion ----

def board(now, final):
    """The final as a scoreboard, the champion large."""
    sets = SET.findall(now["final_score"] or "")
    status = final["status"] if final else ""

    def side(pid, name, ioc, number, me):
        cells = []
        for s in sets:
            mine, theirs = int(s[me]), int(s[1 - me])
            cells.append(html.Span([str(mine), html.Sup(s[2]) if s[2] and mine < theirs else None], className=" ".join(["win"] * (mine > theirs) + ["tens"] * (max(mine, theirs) > 9)) or None))
        return html.Div([html.Img(src=f"/assets/flags/{ioc if ioc and len(ioc) == 3 else 'none'}.svg", alt=ui.flag_name(ioc), title=ui.flag_name(ioc)),
                         html.Div([html.Span("Runner-up" if me else "Champion", className="tn-role"),
                                   html.Span([ui.player_link(pid, name), html.Span(f"Seed {seed(number)}", className="tn-seed") if seed(number) else None], className="tn-who")]),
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
    return html.Div(out, className="tiles tn-facts")


# ---- the page ----

def layout(tour="M", name="Wimbledon", season=None, **_):
    return page(tour, name, season)


@queries.cached(keep=6)
def page(tour, name, season):
    tour = tour if tour in ui.TOUR_NAMES else "M"
    known = queries.tournaments(tour)
    name = name if queries.editions(tour, name) else "Wimbledon"
    rows = queries.editions(tour, name)
    keyed = with_keys(rows)
    at = next((i for i, (k, _, _) in enumerate(keyed) if k == str(season)), 0)
    key, label, now = keyed[at]
    matches = queries.bracket(now["event_id"])
    final = next((m for m in matches if m["round"] == "F" and m["player_id"] == now["champion_id"]), None)

    surface = {"Hard": " on hard court", None: ""}.get(now["surface"], f" on {str(now['surface']).lower()}")
    about = [now["label"] + surface] + ([f"{entrants(matches)} players"] if entrants(matches) else []) + [f"from {ui.day(now['start'])}".replace(" ", "\u00a0")]
    return html.Div([
        ui.heading(f"{name} {label}", f"{ui.TOUR_NAMES[tour]}'s singles. {', '.join(about)}.", at="/tournaments"),
        chooser(tour, name, key, known, keyed, at),
        html.Section([board(now, final), facts(now, rows, matches), medal(name, matches)], className="card tn-final") if now["champion_id"] else None,
        *draw(name, label, matches),
        html.Div([ui.card(html.H2(f"Most titles since {min(r['season'] for r in rows)}"), titles(rows, now["surface"])), ui.card(html.H2("Champions"), html.Div(champions(tour, name, keyed, now), id="tn-past", className="tall tn-past"))], className="tn-two"),
    ], className="stack")


def chooser(tour, name, key, known, keyed, at):
    options = [{"label": f"{t['name']} ({t['first']}–{t['last']})", "value": t["name"]} for t in known]
    if name not in {t["name"] for t in known}:
        options.insert(0, {"label": name, "value": name})

    def step(i, text, way):
        if not 0 <= i < len(keyed):
            return html.Span(text, className=f"tn-step {way}", **{"aria-disabled": "true"})
        when, alone = keyed[i][2], "(" not in keyed[i][1]
        return dcc.Link(str(when["season"]) if alone else f"{when['start']:%b} {when['season']}", href=link(tour, name, keyed[i][0]), className=f"tn-step {way}", title=f"{name} {keyed[i][1]}")
    offered = {t["name"] for t in known}
    quick = []
    for n in SHORTCUTS:
        if n in offered:
            has = {k for k, _, _ in with_keys(queries.editions(tour, n))}
            quick.append(dcc.Link(n, href=link(tour, n, key[:4] if key[:4] in has else None), className="tn-chip" + (" on" if n == name else "")))
    return html.Div([
        ui.filters(ui.tour_switch("tn-tour", tour), ui.field("Tournament", dcc.Dropdown(id="tn-name", options=options, value=name, clearable=False, maxHeight=400), "wide"),
                   html.Div([html.Label("Season", htmlFor="tn-season"),
                             html.Div([step(at + 1, "First", "back"), ui.choice("tn-season", {k: t for k, t, _ in keyed}, key, clearable=False, maxHeight=400), step(at - 1, "Latest", "on")], className="tn-season")], className="field auto tn-years")),
        html.Nav(quick, className="tn-chips", **{"aria-label": "Big tournaments"}), dcc.Location(id="tn-go", refresh="callback-nav")], className="tn-pick")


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
    names = ROUNDS | {"RR": "Round robin", "BR": third_place(name)}
    rows = [{"r": names.get(m["round"], m["round"]), "w": ui.player_link(m["player_id"], m["name"]), "l": ui.player_link(m["opp_id"], m["opp_name"]), "s": m["score"], "t": hours(m["minutes"]) if m["minutes"] else ""} for m in reversed(matches)]
    columns = {"r": "Round", "w": "Winner", "l": "Loser", "s": "Score", "t": "Time"}
    if data:
        cards.append(html.Section([html.H2("The draw"),
                                   html.P("The results are exact. Which section stands above which is not in the data, so that order is only an estimate.", className="note top") if data["guess"] else None,
                                   ui.live("bracket", data=data, height=300, label=f"The draw of {name} {label}, round by round"),
                                   ui.table_view(columns, rows, label=f"All {len(matches)} matches in a list") if len(data["matches"]) < len(matches) else None], className="card tn-draw"))
    elif matches:
        cards.append(ui.card(html.H2("Matches"), html.Div(ui.table(columns, rows), className="tall")))
    beside = data and len(cards) == 2 and len(stage) <= 2 and len(data["rounds"]) <= 2      # the finals of eight players
    return [html.Div(cards, className="tn-beside")] if beside else cards


def titles(rows, surface):
    """Who won it most, as moving bars."""
    won = {}
    for r in rows:
        if r["champion_id"]:
            won.setdefault(r["champion_id"], {"player_id": r["champion_id"], "name": r["champion"], "ioc": r["ioc"], "years": []})["years"].append(r["season"])
    best = sorted((p for p in won.values() if len(p["years"]) > 1), key=lambda p: (-len(p["years"]), p["years"][-1]))[:12]
    if not best:
        return html.P("Nobody has won this title twice.")
    return ui.live("bars", data=moving.bars([p | {"n": len(p["years"])} for p in best], "n", slot=SLOTS.get(surface, 1), tip=lambda p: [["", years(p["years"])]]), height=38 * len(best), label="Players with the most titles here")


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
             "f": ui.player_link(r["finalist_id"], r["finalist"]) if r["finalist_id"] else "", "s": r["final_score"], "u": r["surface"]} for key, label, r in keyed]
    return ui.table({"y": "Season", "c": "Champion", "f": "Runner-up", "s": "Final"} | ({"u": "Surface"} if several else {}), rows)


@callback(Output("tn-go", "href"), Input("tn-tour", "value"), Input("tn-name", "value"), Input("tn-season", "value"), State("tn-tour", "value"), prevent_initial_call=True)
def go(_tour, name, season, tour):
    """Another event or tour keeps the season, if there was an edition."""
    if dash.ctx.triggered_id == "tn-season":
        return link(tour, name, season)
    name = counterpart(name, tour)
    year = str(season or "")[:4]
    return link(tour, name, year if any(str(r["season"]) == year for r in queries.editions(tour, name)) else None)


# The list of champions opens at the season that is shown.
clientside_callback("""season => {
    const list = document.getElementById('tn-past'), row = list.querySelector('tr:has(.here)');
    if (row) list.scrollTop = row.offsetTop - (list.clientHeight - row.offsetHeight) / 2;
    return season;
}""", Output("tn-past", "data-season"), Input("tn-season", "value"))
