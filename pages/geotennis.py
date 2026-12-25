import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import feeds, ui
from tennisvis.charts import map as maps  # noqa: F401  (registers the data of the map)

dash.register_page(__name__, name="GeoTennis", title="GeoTennis: where the Top 100 come from | TennisVis")


def layout(tour="M", view="place", region=None, date=None, **_):
    """The map writes these four into the address itself, and knows which regions and dates there are."""
    tour = tour if tour in ui.TOUR_NAMES else "M"
    view = "country" if tour == "W" or view == "country" else "place"
    return html.Div([
        ui.heading("GeoTennis", "Where the Top 100 come from, and how that has changed.", at="/geotennis"),
        ui.filters(ui.tour_switch("geo-tour", tour), ui.field("Show", dcc.RadioItems(id="geo-view", options=views(tour), value=view, inline=True, className="switch"), "auto")),
        html.Section(ui.live("map", feeds.url("map", tour=tour), height=600, id="geo-map", label="Map of the Top 100 at any date", **{"data-view": view, "data-region": region, "data-date": date}), className="card geo-map"),
        html.Div([ui.card(html.H2("Countries with most players"), html.P("At the date of the map. Choose a country to see it there.", className="note top"),
                          ui.live("map-bars", data={}, height=444, label="Countries with most players in the Top 100 at the date of the map")),
                  ui.card(html.H2("The leading countries over time"), html.P("Their places in the Top 100, smoothed over a year. The line marks the date of the map.", className="note top"),
                          ui.live("map-trend", data={}, height=444, label="Players in the Top 100 of the leading countries over time"))], className="grid"),
    ], className="stack")


def views(tour):
    women = tour == "W"
    return [{"label": "Birthplaces" + (" (men only)" if women else ""), "value": "place", "disabled": women}, {"label": "Countries", "value": "country"}]


@callback(Output("geo-map", "data-src"), Output("geo-view", "options"), Output("geo-view", "value"), Input("geo-tour", "value"), State("geo-view", "value"), prevent_initial_call=True)
def start(tour, view):
    """Women have no birthplaces in the data, so they are only shown by country."""
    return feeds.url("map", tour=tour), views(tour), "country" if tour == "W" else view


clientside_callback("view => view", Output("geo-map", "data-view"), Input("geo-view", "value"))
