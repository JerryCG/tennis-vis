import datetime as dt

import dash
from dash import Input, Output, callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import theme

dash.register_page(__name__, name="Leaderboard", title="Leaderboard: the best at everything | TennisVis")
THIS_YEAR = dt.date.today().year
LEVELS = [("slams", "Grand Slams"), ("masters", "1000"), ("finals", "Tour Finals"), ("olympics", "Olympics")]


def layout(**_):
    return html.Div([
        ui.heading("Leaderboard", "The leaders of each tour, for any years and surface."),
        ui.filters(ui.tour_switch("lb-tour"), ui.field("Surface", ui.choice("lb-surface", ["Hard", "Clay", "Grass", "Carpet"], placeholder="All surfaces")),
                   ui.field("Seasons", html.Div(dcc.RangeSlider(id="lb-years", min=1877, max=THIS_YEAR, step=1, value=[1968, THIS_YEAR], allow_direct_input=False,
                                                                marks={y: str(y) for y in (1877, 1900, 1925, 1950, 1968, 1990, 2010, THIS_YEAR)},
                                                                tooltip={"placement": "top", "always_visible": False}), className="slider"), "wide")),
        html.Div([
            ui.card(html.H2("Big titles"), html.P("Grand Slams, 1000 events, Tour Finals and Olympics", className="note top"), ui.graph("lb-big", style={"height": "440px"}), html.Div(id="lb-big-n")),
            ui.card(html.H2("Win percentage"), ui.filters(ui.field("At least this many matches", ui.choice("lb-min", [50, 100, 200, 300, 500], 300, clearable=False), "auto")),
                    ui.graph("lb-win", style={"height": "400px"}), html.Div(id="lb-win-n")),
            ui.card(html.H2("Grand Slam titles"), ui.graph("lb-slam", style={"height": "420px"}), html.Div(id="lb-slam-n")),
            ui.card(html.H2("1000 and Tour Finals titles"), html.P("Masters 1000 since 1990. For women, Tier I until 2008 and WTA 1000 after that.", className="note top"),
                    ui.graph("lb-masters", style={"height": "420px"}), html.Div(id="lb-masters-n")),
        ], className="grid"),
        ui.card(html.H2("Choose a leaderboard"),
                ui.filters(ui.field("Statistic", ui.choice("lb-kind", {k: v[0] for k, v in queries.BOARDS.items()}, "wins", clearable=False)),
                           ui.field("Players shown", ui.choice("lb-n", [10, 20, 30], 10, clearable=False), "auto")),
                ui.graph("lb-any", style={"height": "440px"}), html.P(id="lb-note", className="note")),
    ], className="stack")


def stacked(rows, keys):
    fig = theme.go.Figure()
    names = [r["name"] for r in rows]
    for (key, label), color in zip(LEVELS, theme.SERIES, strict=False):
        if key in keys:
            fig.add_bar(y=names, x=[r[key] for r in rows], name=label, orientation="h", marker=dict(color=color, line=dict(color=theme.CARD, width=2)),
                        hovertemplate="%{y}: <b>%{x}</b><extra>" + label + "</extra>")
    theme.style(fig, height=440, legend=True)
    total = [sum(r[k] for k in keys) for r in rows]
    for n, t in zip(names, total, strict=True):
        theme.end_label(fig, t, n, f"<b>{t}</b>")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=theme.INK, size=14), ticksuffix="  ")
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False, ticks="", showline=False, range=[0, max(total) * 1.1])
    return fig


@callback(Output("lb-big", "figure"), Output("lb-big-n", "children"), Output("lb-slam", "figure"), Output("lb-slam-n", "children"), Output("lb-masters", "figure"), Output("lb-masters-n", "children"),
          Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"))
@queries.cached(keep=40)
def titles(tour, years, surface):
    rows = queries.title_counts(tour, *years, surface)

    def top(score):
        return sorted((r for r in rows if score(r)), key=lambda r: (-score(r), -r["slams"], r["name"]))[:10]
    out = []
    for score, keys in ((lambda r: r["big"], [k for k, _ in LEVELS]), (lambda r: r["slams"], ["slams"]), (lambda r: r["masters"] + r["finals"], ["masters", "finals"])):
        best = top(score)
        if not best:
            out += [theme.empty("No such titles in this selection."), None]
        elif len(keys) == 1:
            out += [theme.ranked([r["name"] for r in best], [score(r) for r in best], height=420), None]
        else:
            out += [stacked(best, keys), None]
        if best:
            out[-1] = ui.table_view({"p": "Player"} | {k: v for k, v in LEVELS if k in keys} | {"t": "Total"},
                                    [{"p": ui.player_link(r["player_id"], r["name"]), "t": score(r)} | {k: r[k] for k in keys} for r in best], numeric=(*keys, "t"))
    return out


@callback(Output("lb-win", "figure"), Output("lb-win-n", "children"), Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"), Input("lb-min", "value"))
@queries.cached(keep=40)
def win_rate(tour, years, surface, least):
    rows = queries.board("win_pct", tour, *years, surface, least)
    if not rows:
        return theme.empty("Nobody has played that many matches in this selection."), None
    fig = theme.ranked([r["name"] for r in rows], [r["value"] for r in rows], texts=[f"{r['value']:.1f}%  ({r['wins']}-{r['losses']})" for r in rows], height=400)
    fig.update_xaxes(range=[0, 125])
    return fig, ui.table_view({"p": "Player", "v": "Won", "r": "Record"}, [{"p": ui.player_link(r["player_id"], r["name"]), "v": ui.pct(r["value"]), "r": ui.record(r["wins"], r["losses"])} for r in rows], numeric=("v", "r"))


@callback(Output("lb-any", "figure"), Output("lb-any", "style"), Output("lb-note", "children"), Input("lb-kind", "value"), Input("lb-n", "value"), Input("lb-tour", "value"), Input("lb-years", "value"),
          Input("lb-surface", "value"), Input("lb-min", "value"))
@queries.cached(keep=40)
def any_board(kind, n, tour, years, surface, least):
    label, _, fmt, base = queries.BOARDS[kind]
    rows = queries.board(kind, tour, *years, surface, least, n)
    height = 60 + 34 * max(len(rows), 4)
    notes = ["Tour-level matches only."]
    if base:
        what = {"sum(deciders)": "deciding sets", "sum(breakers+opp_breakers)": "tie-breaks", "sum(served)": "matches with statistics"}.get(base, "matches")
        notes.append(f"At least {least} {what}.")
    if kind in ("aces", "ace_pct", "hold", "break", "hours"):
        notes.append("Match statistics start in 1991 for men and 2003 for women, so earlier players are missing or incomplete.")
    if kind == "top10":
        notes.append("Needs ranking lists, which start in 1973 for men and 1987 for women.")
    fig = theme.ranked([r["name"] for r in rows], [r["value"] for r in rows], fmt=fmt, height=height) if rows else theme.empty("No data for this selection.", height)
    return fig, {"height": f"{height}px"}, " ".join(notes)
