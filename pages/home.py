import dash
from dash import Input, Output, State, clientside_callback, dcc, html

from tennisvis import feeds, queries, ui
from tennisvis.charts import network  # noqa: F401  (registers its feed)

dash.register_page(__name__, path="/", name="Home", title="果子狸のTennisVis: tennis careers in charts")


def layout(tour=None, era=None, **_):
    return page(tour if tour in ui.TOUR_NAMES else "M", era if era == "all" else "open")


@queries.cached(keep=4)
def page(tour, era):
    """The front page is a stage with one thing on it: the network. Below it stands the desk with play, the choices and the colours."""
    start = {t: queries.slam_titles(t, False)[0]["season"] for t in ui.TOUR_NAMES}
    urls = {t + e: feeds.url("network", tour=t, era=e) for t in ui.TOUR_NAMES for e in ("open", "all")}
    return html.Div([
        html.Div([html.H1("Grand Slam Champions"), html.P("Each stands between the Slams they won. Bigger dots and thicker lines mean more titles.")], className="home-caption"),
        html.Div([
            html.Div(dcc.RadioItems(id="net-tour", options=[{"label": v, "value": k} for k, v in ui.TOUR_NAMES.items()], value=tour, inline=True, className="switch"), role="group", **{"aria-label": "Tour"}),
            html.Div(dcc.RadioItems(id="net-era", options=eras(start[tour]), value=era, inline=True, className="switch"), role="group", **{"aria-label": "Period"}),
        ], className="home-choice"),
        dcc.Store(id="net-urls", data={"urls": urls, "eras": {t: eras(y) for t, y in start.items()}}),
        # data-clear: the champions keep away from these parts of the page, which stand on the stage too
        ui.live("network", src=urls[tour + era], height=420, id="network", label="Network of Grand Slam champions and the Slams they won", **{"data-clear": ".brand, .home-caption"}),
    ], className="home")


def eras(first):
    return [{"label": "Open Era", "value": "open"}, {"label": f"Since {first}", "value": "all"}]


clientside_callback(        # the address keeps the choices, so a link or the back button brings them back
    """(tour, era, d) => {
        const q = [tour !== 'M' && 'tour=' + tour, era !== 'open' && 'era=' + era].filter(Boolean).join('&');
        if (location.pathname === '/') TV.note('/' + (q && '?' + q) + location.hash);
        return [d.urls[tour + era], d.eras[tour]];
    }""", Output("network", "data-src"), Output("net-era", "options"),
                    Input("net-tour", "value"), Input("net-era", "value"), State("net-urls", "data"), prevent_initial_call=True)
