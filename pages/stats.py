import dash
from dash import Input, Output, callback, dcc, html

from tennisvis import metrics, queries, ui
from tennisvis.charts import compare, theme

dash.register_page(__name__, name="Stats Visualization", title="Stats Visualization: compare up to eight players | TennisVis")
DEFAULT = ["M104925", "M104745", "M103819"]


def tabs(id, options, value):
    return dcc.Tabs(id=id, value=value, children=[dcc.Tab(label=v, value=k) for k, v in options.items()])


def layout(players=None, **_):
    ids = [p for p in (players or "").split(",") if queries.player(p)][:theme.MAX_PLAYERS] or DEFAULT
    return html.Div([
        ui.heading("Stats Visualization", "Compare up to eight players, men or women, over their careers or any dates."),
        ui.card(ui.filters(ui.field("Players", ui.player_picker("stats", ids, multi=True), "wide"),
                           ui.field("Dates", dcc.DatePickerRange(id="st-dates", clearable=True, display_format="D MMM YYYY", start_date_placeholder_text="Start", end_date_placeholder_text="End"), "auto"),
                           ui.field("Surface", ui.choice("st-surface", ["Hard", "Clay", "Grass", "Carpet"], placeholder="All surfaces")),
                           ui.field("Level", ui.choice("st-level", {"tour": "Tour level", "all": "All levels"}, "tour", clearable=False), "auto"))),
        html.Div([
            ui.card(html.H2("Titles"), tabs("st-titles", {"all": "Overview", "gs": "Grand Slams", "1000": "1000 events"}, "all"), ui.graph("g-titles"), html.Div(id="n-titles")),
            ui.card(html.H2("Against each other"), html.P("Wins and losses of the player on the left against the player above.", className="note top"), ui.graph("g-versus", style={"height": "480px"})),
            ui.card(html.H2("Moving win percentage"), ui.field("Matches in the window", dcc.Slider(id="st-window", min=10, max=200, step=10, value=50, marks={10: "10", 50: "50", 100: "100", 150: "150", 200: "200"}, allow_direct_input=False)),
                    ui.graph("g-moving"), wide=True),
            ui.card(html.H2("Win percentage"), tabs("st-win", {"surface": "By surface", "slam": "At each Slam", "round": "Slam rounds", "level": "By level"}, "surface"),
                    dcc.Checklist(id="st-finals", options=[{"label": "Finals only", "value": "F"}], value=[], className="check"), ui.graph("g-win"), html.Div(id="n-win")),
            ui.card(html.H2("Break points"), tabs("st-bp", {"saved": "Saved", "faced": "Faced", "won": "Won", "earned": "Earned"}, "saved"), ui.graph("g-bp"), html.Div(id="n-bp")),
            ui.card(html.H2("Serve"), tabs("st-serve", {"ace_pct": "Aces", "df_pct": "Double faults", "first_in_pct": "1st in", "first_won_pct": "1st won", "second_won_pct": "2nd won"}, "ace_pct"), ui.graph("g-serve")),
            ui.card(html.H2("Points"), tabs("st-points", {"dominance": "Dominance ratio", "points_won_pct": "All points won", "return_won_pct": "Return points won"}, "dominance"), ui.graph("g-points"),
                    html.P("Dominance ratio: share of return points won divided by share of service points lost. Above 1 usually wins.", className="note")),
            ui.card(html.H2("Thrillers"), tabs("st-thrill", {"wl": "Wins and losses", "gswl": "At the Slams", "bigheart": "Big Heart", "crystalheart": "Crystal Heart"}, "wl"), ui.graph("g-thrill"), html.Div(id="n-thrill"),
                    html.P("Big Heart counts comebacks and tie-breaks won. Crystal Heart counts leads and tie-breaks lost.", className="note")),
            ui.card(html.H2("Averages"), html.P("All points added up over the selected matches", className="note top"), html.Div(id="st-averages")),
        ], className="grid"),
    ], className="stack")


BASE = [Input(ui.pick("stats"), "value"), Input("st-dates", "start_date"), Input("st-dates", "end_date"), Input("st-surface", "value"), Input("st-level", "value")]


@queries.cached(keep=8)
def rows(ids, start, end, surface, level):
    """{name: match rows, oldest first} in the chosen order. Namesakes get their country added."""
    found = queries.players((ids or [])[:theme.MAX_PLAYERS])
    names = [p["name"] for p in found.values()]
    return {p["name"] if names.count(p["name"]) == 1 else f"{p['name']} ({p['ioc'] or i})": queries.records(i, surface=surface, start=start, end=end, level=level).iloc[::-1] for i, p in found.items()}


def chart(graph, tab, draw, table=None):
    """Register one chart: it redraws when the filters or its own tab change."""
    outputs = [Output(graph, "figure")] + ([Output(table, "children")] if table else [])
    extra = [Input(*t) for t in (tab if isinstance(tab, list) else [tab])] if tab else []

    @callback(*outputs, *BASE, *extra)
    @queries.cached
    def update(ids, start, end, surface, level, *mode):
        frames = rows(ids, start, end, surface, level)
        fig = draw(frames, *mode) if frames else theme.empty("Choose at least one player.")
        return (fig, ui.numbers(fig)) if table else fig


chart("g-titles", ("st-titles", "value"), compare.titles, "n-titles")
chart("g-moving", ("st-window", "value"), compare.moving_win_rate)
chart("g-win", [("st-win", "value"), ("st-finals", "value")], lambda f, by, finals: compare.win_rate(f, by, bool(finals) and by != "round"), "n-win")
chart("g-serve", ("st-serve", "value"), compare.distribution)
chart("g-points", ("st-points", "value"), compare.distribution)
chart("g-bp", ("st-bp", "value"), compare.break_points, "n-bp")
chart("g-thrill", ("st-thrill", "value"), compare.thrill, "n-thrill")


@callback(Output("g-versus", "figure"), Output("st-averages", "children"), *BASE)
@queries.cached
def together(ids, *rest):
    frames = rows(ids, *rest)
    if not frames:
        return theme.empty("Choose at least one player."), None
    order = dict(zip(frames, queries.players(ids[:theme.MAX_PLAYERS]), strict=True))
    fig = compare.versus_grid(order, frames) if len(frames) > 1 else theme.empty("Choose two or more players.")
    totals = {n: metrics.total_rates(f) for n, f in frames.items()}
    body = [{"_": label} | {n: f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k]) for n, t in totals.items()} if any(t[k] == t[k] for t in totals.values()) else None for k, (label, _, _) in metrics.RATES.items()]
    counts = {"_": "Matches with statistics"} | {n: f"{int((f.svpt.fillna(0) > 0).sum()):,}" for n, f in frames.items()}
    return fig, ui.table({"_": ""} | {n: ui.player_link(i, n) for n, i in order.items()}, [counts, *[b for b in body if b]], numeric=tuple(frames))
