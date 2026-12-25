import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import feeds, ui
from tennisvis.charts import map as maps  # noqa: F401  (registers the data of the map)

dash.register_page(__name__, name="GeoTennis", title="GeoTennis: where the Top 100 come from | 果子狸のTennisVis")


def layout(tour="M", view="place", region=None, date=None, **_):
    """The map writes these four into the address itself, and knows which regions and dates there are. It also keeps the link to the whole list on its own date."""
    tour = tour if tour in ui.TOUR_NAMES else "M"
    view = "country" if tour == "W" or view == "country" else "place"
    return html.Div([
        ui.heading("GeoTennis", "Where the Top 100 come from.", "/geotennis",
                   html.Div(dcc.RadioItems(id="geo-view", options=views(tour), value=view, inline=True, className="switch"), **{"data-name": "What the map shows"}), ui.tour_switch("geo-tour", tour)),
        dcc.Store(id="geo-men", data="place"),
        html.Section(ui.live("map", feeds.url("map", tour=tour), height=400, id="geo-map", label="Map of the Top 100 at any date",
                             **{"data-view": view, "data-region": region, "data-date": date, "data-list": "geo-list"}), className="card geo-map"),
        html.Div([ui.card(html.H2("Countries with most players"), html.P("On the date of the map. Choose a country to see it there.", className="note top"),
                          ui.live("map-bars", data={}, height=426, label="Countries with most players in the Top 100 on the date of the map")),
                  ui.card(html.H2("The leading countries over time"), html.P("Places in the Top 100, smoothed over a year. The line marks the date of the map.", className="note top"),
                          ui.live("map-trend", data={}, height=426, label="Players in the Top 100 of the leading countries over time"))], className="grid geo-pair"),
        ui.onward(dcc.Link("This Top 100 with points and ages", id="geo-list", href="/dynamics#top100"), dcc.Link("Players by country", id="geo-players", href="/players"), dcc.Link("Elo ratings", id="geo-elo", href="/elo")),
    ], className="stack")


def views(tour):
    return [{"label": "Birthplaces", "value": "place", "disabled": tour == "W"}, {"label": "Countries", "value": "country"}]


@callback(Output("geo-map", "data-src"), Output("geo-view", "options"), Output("geo-view", "value"), Output("geo-men", "data"), Input("geo-tour", "value"), State("geo-view", "value"), State("geo-men", "data"), prevent_initial_call=True)
def start(tour, view, men):
    """Women have no birthplaces in the data, so they are only shown by country. The men come back in the view that they had."""
    return feeds.url("map", tour=tour), views(tour), "country" if tour == "W" else men, view if tour == "W" else men


clientside_callback("view => view", Output("geo-map", "data-view"), Input("geo-view", "value"))
clientside_callback("tour => ['/players', '/elo'].map(to => tour === 'M' ? to : to + '?tour=' + tour)", Output("geo-players", "href"), Output("geo-elo", "href"), Input("geo-tour", "value"))
