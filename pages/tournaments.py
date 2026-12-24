from collections import Counter

import dash
from dash import Input, Output, State, callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import theme


def title(name="Wimbledon", season=None, **_):
    return f"{name} {season or ''}".strip() + " | TennisVis"


dash.register_page(__name__, path="/tournaments", name="Tournaments", title=title)
ROUNDS = ["R128", "R64", "R32", "R16", "QF", "SF", "F"]
LABELS = {"R128": "Round of 128", "R64": "Round of 64", "R32": "Round of 32", "R16": "Round of 16", "QF": "Quarterfinals", "SF": "Semifinals", "F": "Final"}


def tree(matches, rounds):
    """Put each round in draw order by following every player back from the final."""
    by = {r: [m for m in matches if m["round"] == r] for r in rounds}
    order = {rounds[-1]: by[rounds[-1]]}
    for later, earlier in zip(rounds[::-1], rounds[-2::-1], strict=False):
        won = {m["player_id"]: m for m in by[earlier]}
        order[earlier] = [won.get(p) for m in order[later] for p in ((m["player_id"], m["opp_id"]) if m else (None, None))]
    return order


def slot(m):
    if not m:
        return html.Div("bye or unknown", className="match empty")

    def side(pid, name, seed, won):
        return html.Div([ui.player_link(pid, name), html.Span(f" [{seed}]", className="hint") if seed else None], className="won-side" if won else "")
    return html.Div([side(m["player_id"], m["name"], m["seed"], True), side(m["opp_id"], m["opp_name"], m["opp_seed"], False), html.Div(m["score"], className="score")], className="match")


def bracket(matches):
    have = [r for r in ROUNDS if any(m["round"] == r for m in matches)]
    if not have or have[-1] != "F" or sum(m["round"] == "F" for m in matches) != 1:
        return None
    show = have[-4:]
    order = tree(matches, show)
    return html.Div([html.Div([html.H3(LABELS[r]), html.Div([slot(m) for m in order[r]], className="slots")], className="round") for r in show], className="bracket", tabIndex=0)


def layout(tour="M", name="Wimbledon", season=None, **_):
    return page(tour, name, season)


@queries.cached(keep=6)
def page(tour, name, season):
    tour = tour if tour in ui.TOUR_NAMES else "M"
    known = queries.tournaments(tour)
    names = [t["name"] for t in known]
    rows = queries.editions(tour, name) or queries.editions(tour, "Wimbledon")
    name = name if queries.editions(tour, name) else "Wimbledon"
    seasons = list(dict.fromkeys(r["season"] for r in rows))
    season = int(season) if season and str(season).isdigit() and int(season) in seasons else seasons[0]
    now = next(r for r in rows if r["season"] == season)
    options = [{"label": f"{t['name']} ({t['first']}–{t['last']})", "value": t["name"]} for t in known]
    if name not in names:
        options.insert(0, {"label": name, "value": name})
    pick = html.Div([ui.filters(ui.tour_switch("tn-tour", tour), ui.field("Tournament", dcc.Dropdown(id="tn-name", options=options, value=name, clearable=False), "wide"),
                                ui.field("Season", ui.choice("tn-season", seasons, season, clearable=False), "auto")), dcc.Location(id="tn-go", refresh="callback-nav")])
    matches = queries.draw(now["event_id"])
    draw = bracket(matches)
    champion = html.P([ui.player_link(now["champion_id"], now["champion"]), " beat ", ui.player_link(now["finalist_id"], now["finalist"]), f" {now['final_score'] or ''} in the final. {now['label']}, {(now['surface'] or 'unknown surface').lower()}."], className="lede") if now["champion_id"] and now["finalist_id"] else None
    full = ui.table_view({"r": "Round", "w": "Winner", "l": "Loser", "s": "Score"},
                         [{"r": m["round"], "w": ui.player_link(m["player_id"], m["name"]), "l": ui.player_link(m["opp_id"], m["opp_name"]), "s": m["score"]} for m in reversed(matches)], label=f"All {len(matches)} matches")
    wins = Counter((r["champion_id"], r["champion"]) for r in rows if r["champion_id"]).most_common(12)
    bars = theme.ranked([k[1] for k, _ in wins], [n for _, n in wins], height=460) if wins else theme.empty()
    past = ui.table({"y": "Season", "c": "Champion", "f": "Runner-up", "s": "Final", "u": "Surface"},
                    [{"y": dcc.Link(str(r["season"]), href=ui.url("/tournaments", tour=tour, name=name, season=r["season"])), "c": ui.player_link(r["champion_id"], r["champion"]), "f": ui.player_link(r["finalist_id"], r["finalist"]), "s": r["final_score"], "u": r["surface"]} for r in rows])
    return html.Div([ui.heading("Tournaments", "Every edition of every tour event: the draw, the champions and who won it most."), pick,
                     ui.card(html.H2(f"{name} {season}"), champion, draw, full),
                     html.Div([ui.card(html.H2("Most titles"), ui.graph(figure=bars, style={"height": "460px"})), ui.card(html.H2("Champions"), html.Div(past, className="tall wrap"))], className="grid")], className="stack")


@callback(Output("tn-go", "href"), Input("tn-tour", "value"), Input("tn-name", "value"), Input("tn-season", "value"), State("tn-tour", "value"), prevent_initial_call=True)
def go(_tour, name, season, tour):
    by = dash.ctx.triggered_id
    if by == "tn-tour":
        swap = {"ATP Finals": "WTA Finals", "WTA Finals": "ATP Finals"}.get(name, name)
        return ui.url("/tournaments", tour=tour, name=swap if queries.editions(tour, swap) else "Wimbledon")
    return ui.url("/tournaments", tour=tour, name=name, season=season if by == "tn-season" else None)
