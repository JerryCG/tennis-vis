import dash
from dash import Input, Output, State, clientside_callback, dcc, html

from tennisvis import feeds, queries, ui
from tennisvis.charts import network

dash.register_page(__name__, path="/", name="Home", title="果子狸のTennisVis: tennis careers in charts")

CLEAR = ".brand, #menu .group-button, #menu .find, #menu .session, .home-caption h1, .home-caption p"


def layout(tour=None, era=None, who=None, **_):
    """who: the id of a champion, or a Slam (ao, rg, wc, us). The champion decides what the address leaves open: a woman, or a time before the Open Era."""
    who = who or ""
    tour = next((t for t in (tour, who[:1]) if t in ui.TOUR_NAMES), "M")
    return page(tour, "all" if era == "all" or who in network.old_champions(tour) else "open")


@queries.cached(keep=4)
def page(tour, era):
    """The front page is a stage with one thing on it: the network. One quiet row stands below it; the timeline comes when the years are played."""
    first = {t: queries.slam_titles(t, False)[0]["season"] for t in ui.TOUR_NAMES}
    urls = {t + e: feeds.url("network", tour=t, era=e) for t in ui.TOUR_NAMES for e in network.ERAS}
    return html.Div([
        html.Div([
            html.Div([html.H1("Grand Slam Champions"), html.P(["Each stands between the Slams they won.", html.Span(" Bigger means more titles.")])], className="home-caption"),
            html.Div([
                ui.tour_switch("net-tour", tour),
                html.Div(dcc.RadioItems(id="net-era", options=eras(first[tour]), value=era, inline=True, className="switch"), role="group", **{"aria-label": "Period"}),
            ], className="home-choice"),
        ], className="home-top"),
        dcc.Store(id="net-urls", data={"urls": urls, "eras": {t: eras(y) for t, y in first.items()}}),
        # data-clear: the champions keep away from these parts of the page, which stand on the stage too. The browser measures each of them
        ui.live("network", src=urls[tour + era], height=420, id="network", label="Network of Grand Slam champions and the Slams they won", **{"data-clear": CLEAR}),
    ], className="home")


def eras(first):
    return [{"label": "Open Era", "value": "open"}, {"label": f"Since {first}", "value": "all"}]


# assets/chart-network.js writes the choices into the address
clientside_callback("(tour, era, d) => [d.urls[tour + era], d.eras[tour]]", Output("network", "data-src"), Output("net-era", "options"),
                    Input("net-tour", "value"), Input("net-era", "value"), State("net-urls", "data"), prevent_initial_call=True)
