import datetime as dt
from collections import Counter

import dash
from dash import ALL, ClientsideFunction, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import compare, theme

dash.register_page(__name__, name="Dynamics", title="Dynamics: how the top of tennis changed | TennisVis")


@queries.cached
def race_data(tour):
    """The race in compact form for the browser: one frame a month, each row [player, points]."""
    rows = queries.race(tour)
    names, index, frames = [], {}, []
    for r in rows:
        if r["player_id"] not in index:
            index[r["player_id"]] = len(names)
            names.append(r["name"])
        day = r["date"].isoformat()
        if not frames or frames[-1][0] != day:
            frames.append([day, int(r["kind"] != "official"), []])
        if len(frames[-1][2]) < 10:
            frames[-1][2].append([index[r["player_id"]], r["points"]])
    leaders = [w["player_id"] for w in queries.weeks_at_top(tour, 40) if w["player_id"] in index][:theme.MAX_PLAYERS]
    colors = {index[p]: c for p, c in zip(leaders, theme.SERIES, strict=False)}
    fig = theme.style(theme.go.Figure(), height=520, legend=False)
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False, ticks="", showline=False, fixedrange=True)
    fig.update_yaxes(range=[10.6, 0.4], showgrid=False, zeroline=False, tickfont=dict(color=theme.INK, size=14), fixedrange=True, automargin=False)
    fig.update_layout(margin=dict(l=170, r=20, t=8, b=8), transition=dict(duration=120, easing="linear"))
    return {"names": names, "colors": colors, "frames": frames, "layout": fig.to_plotly_json()["layout"]}


def marks(frames):
    out, seen = {}, set()
    years = sorted({int(f[0][:4]) for f in frames})
    step = 5 if len(years) > 12 else 1
    for i, f in enumerate(frames):
        y = int(f[0][:4])
        if y % step == 0 and y not in seen:
            seen.add(y)
            out[i] = str(y)
    return out


def layout(**_):
    today = dt.date.today()
    return html.Div([
        ui.heading("Dynamics", "Who led the rankings, when, and how the great careers grew."),
        ui.filters(ui.tour_switch("dyn-tour")),
        html.Div([
            ui.card(html.H2("Ranking race"), html.P(id="race-note", className="note top"), dcc.Store(id="race-data"),
                    ui.graph("race", style={"height": "520px"}),
                    html.Div([html.Button("Play", id="race-play", className="primary", n_clicks=0),
                              html.Div(dcc.Slider(id="race-at", min=0, max=1, step=1, value=0, marks=None, allow_direct_input=False, updatemode="drag"), className="grow")], className="player-bar"),
                    dcc.Interval(id="race-clock", interval=170, disabled=True)),
            ui.card(html.H2("Grand Slam titles over time"),
                    ui.filters(ui.field("Players", html.Div(id="slam-pick"), "wide"),
                               ui.field("Compare by", dcc.RadioItems(id="slam-by", options=[{"label": "Year", "value": "year"}, {"label": "Age", "value": "age"}], value="year", inline=True, className="switch"), "auto")),
                    ui.graph("slam-count", style={"height": "500px"})),
        ], className="grid"),
        ui.card(html.H2("Ranking history"), html.P("Any players, week by week. Number 1 is at the top.", className="note top"),
                ui.filters(ui.field("Players (up to 8)", ui.player_picker("rank", ["M104925", "M104745", "M103819", "M206173", "M207989"], multi=True), "wide")),
                ui.graph("rank-lines", style={"height": "460px"})),
        html.Div([
            ui.card(html.H2("The Top 100 on any date"),
                    ui.filters(ui.field("Date", dcc.DatePickerSingle(id="list-date", date=today, max_date_allowed=today, display_format="D MMM YYYY"), "auto")),
                    html.Div(id="list-table")),
            ui.card(html.H2("Weeks at No. 1"), ui.graph("weeks", style={"height": "700px"}),
                    html.P("Counted from the lists since 1973 (men) and 1987 (women). A list counts until the next one, and the 2020 freeze is left out.", className="note")),
        ], className="grid"),
    ], className="stack")


@callback(Output("race-data", "data"), Output("race-at", "max"), Output("race-at", "marks"), Output("race-at", "value"), Output("race-note", "children"), Output("slam-pick", "children"),
          Output("weeks", "figure"), Input("dyn-tour", "value"))
@queries.cached(keep=40)
def start(tour):
    data = race_data(tour)
    n = len(data["frames"]) - 1
    top = Counter(r["player_id"] for r in queries.slam_titles(tour))
    order = [p for p, _ in top.most_common()]
    active = [p for p in order if (queries.player(p)["last_season"] or 0) >= dt.date.today().year - 1]
    best = [*order[:5], *[p for p in active if p not in order[:5]][:2]]        # the all-time best and the best still playing
    note = f"Top 10 by ranking points, month by month since {data['frames'][0][0][:4]}. Colours mark the eight players with the most weeks at No. 1."
    if tour == "M":
        note += " Points were about doubled in 2009."
    weeks = queries.weeks_at_top(tour, 20)
    fig = theme.ranked([w["name"] for w in weeks], [w["n"] for w in weeks], height=700)
    return data, n, marks(data["frames"]), n, note, ui.player_picker("slams", best, multi=True, tour=tour), fig


clientside_callback(ClientsideFunction("race", "draw"), Output("race", "figure"), Input("race-at", "value"), Input("race-data", "data"))
clientside_callback(ClientsideFunction("race", "tick"), Output("race-at", "value", allow_duplicate=True), Input("race-clock", "n_intervals"), State("race-at", "value"),
                    State("race-at", "max"), prevent_initial_call=True)
clientside_callback(ClientsideFunction("race", "toggle"), Output("race-clock", "disabled"), Output("race-play", "children"), Output("race-at", "value", allow_duplicate=True),
                    Input("race-play", "n_clicks"), State("race-at", "value"), State("race-at", "max"), State("race-clock", "disabled"), prevent_initial_call=True)
clientside_callback(ClientsideFunction("race", "stop"), Output("race-clock", "disabled", allow_duplicate=True), Output("race-play", "children", allow_duplicate=True),
                    Input("race-at", "value"), State("race-at", "max"), State("race-clock", "disabled"), prevent_initial_call=True)


@callback(Output("slam-count", "figure"), Input(ui.pick("slams", ALL), "value"), Input("slam-by", "value"), State("dyn-tour", "value"))
def slam_lines(ids, by, tour):
    if not ids:         # the picker is not on the page yet
        raise dash.exceptions.PreventUpdate
    names = [p["name"] for p in queries.players((ids[0] or [])[:theme.MAX_PLAYERS]).values()]
    return compare.slam_count(queries.slam_titles(tour, False), names, by)


@callback(Output("rank-lines", "figure"), Input(ui.pick("rank"), "value"))
@queries.cached(keep=40)
def rank_lines(ids):
    found = queries.players((ids or [])[:theme.MAX_PLAYERS])
    return compare.rank_lines({p["name"]: queries.rank_history(i) for i, p in found.items()}) if found else theme.empty("Choose at least one player.")


@callback(Output("list-table", "children"), Input("dyn-tour", "value"), Input("list-date", "date"))
@queries.cached(keep=40)
def ranking(tour, date):
    day = queries.nearest_list(tour, ui.as_date(date) or dt.date.today())
    rows = queries.ranking(tour, day)
    guess = any(r["kind"] == "estimated" for r in rows)
    note = f"List of {ui.day(day)}. " + ("Estimated from match results; the last official list is from 8 June 2026." if guess or day > dt.date(2026, 6, 8) else "Official list.")
    return [html.P(note, className="note top"), html.Div(ui.table(
        {"r": "Rank", "p": "Player", "c": "Country", "a": "Age", "pts": "Points"},
        [{"r": ui.rank_text(r["rank"], r["kind"]), "p": ui.player_link(r["player_id"], r["name"]), "c": ui.flag_name(r["ioc"]), "a": ui.age(r["dob"], day), "pts": f"{r['points']:,}" if r["points"] else ""}
         for r in rows], numeric=("r", "a", "pts")), className="tall")]
