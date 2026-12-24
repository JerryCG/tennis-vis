import datetime as dt
from collections import Counter

import dash
from dash import ClientsideFunction, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import theme, worlds

dash.register_page(__name__, name="GeoTennis", title="GeoTennis: where the Top 100 come from | TennisVis")


@queries.cached
def steps(tour):
    """One list per year (the first), then the newest."""
    dates = queries.list_dates(tour)
    first = {}
    for d in dates:
        first.setdefault(d.year, d)
    return [*first.values(), dates[-1]] if dates[-1] != first[dates[-1].year] else list(first.values())


def layout(**_):
    return html.Div([
        ui.heading("GeoTennis", "Where the Top 100 come from, and how that has changed."),
        ui.filters(ui.tour_switch("geo-tour"),
                   ui.field("Show", dcc.RadioItems(id="geo-view", options=[{"label": "Birthplaces", "value": "place"}, {"label": "Countries", "value": "country"}], value="place", inline=True, className="switch"), "auto")),
        ui.card(html.H2(id="geo-title"), html.P(id="geo-note", className="note top"), ui.graph("geo-map", style={"height": "560px"}),
                html.Div([html.Button("Play", id="geo-play", className="primary", n_clicks=0),
                          html.Div(dcc.Slider(id="geo-at", min=0, max=1, step=1, value=None, marks=None, allow_direct_input=False), className="grow")], className="player-bar"),
                dcc.Interval(id="geo-clock", interval=1100, disabled=True), wide=True),
        html.Div([ui.card(html.H2("Countries with most players"), ui.graph("geo-bars", style={"height": "440px"})),
                  ui.card(html.H2("The leading countries over time"), ui.graph("geo-trend", style={"height": "440px"}))], className="grid"),
    ], className="stack")


@callback(Output("geo-at", "max"), Output("geo-at", "marks"), Output("geo-at", "value"), Output("geo-trend", "figure"), Output("geo-view", "options"), Output("geo-view", "value"),
          Input("geo-tour", "value"), State("geo-view", "value"))
@queries.cached(keep=40)
def start(tour, view):
    days = steps(tour)
    marks = {i: str(d.year) for i, d in enumerate(days) if d.year % 5 == 0 and i < len(days) - 1}
    women = tour == "W"
    options = [{"label": "Birthplaces" + (" (men only)" if women else ""), "value": "place", "disabled": women}, {"label": "Countries", "value": "country"}]
    return len(days) - 1, marks, len(days) - 1, worlds.country_trend(queries.country_counts(tour)), options, "country" if women else view


@callback(Output("geo-map", "figure"), Output("geo-title", "children"), Output("geo-note", "children"), Output("geo-bars", "figure"), Input("geo-at", "value"), Input("geo-view", "value"),
          State("geo-tour", "value"))
@queries.cached(keep=40)
def draw(at, view, tour):
    days = steps(tour)
    day = days[min(at if at is not None else len(days) - 1, len(days) - 1)]
    rows = queries.ranking(tour, day)
    who = "Men's" if tour == "M" else "Women's"
    title = f"{who} Top 100 on {ui.day(day)}"
    note = "Estimated from match results. " if day > dt.date(2026, 6, 8) and tour == "M" else ""
    if view == "place" and tour == "M":
        fig, known = worlds.birthplaces(rows)
        note += f"Each dot is a birthplace, orange if a Top 10 player was born there. Known for {known} of {len(rows)} players."
    else:
        fig = worlds.countries(rows)
        note += "Shaded by the number of players. Countries that no longer exist, such as Czechoslovakia, are counted in the bars but not on the map."
    top = Counter(ui.flag_name(r["ioc"]) for r in rows if r["ioc"]).most_common(12)
    return fig, title, note, theme.ranked([k for k, _ in top], [n for _, n in top], height=440)


clientside_callback(ClientsideFunction("race", "tick"), Output("geo-at", "value", allow_duplicate=True), Input("geo-clock", "n_intervals"), State("geo-at", "value"),
                    State("geo-at", "max"), prevent_initial_call=True)
clientside_callback(ClientsideFunction("race", "toggle"), Output("geo-clock", "disabled"), Output("geo-play", "children"), Output("geo-at", "value", allow_duplicate=True),
                    Input("geo-play", "n_clicks"), State("geo-at", "value"), State("geo-at", "max"), State("geo-clock", "disabled"), prevent_initial_call=True)
clientside_callback(ClientsideFunction("race", "stop"), Output("geo-clock", "disabled", allow_duplicate=True), Output("geo-play", "children", allow_duplicate=True),
                    Input("geo-at", "value"), State("geo-at", "max"), State("geo-clock", "disabled"), prevent_initial_call=True)
