"""TennisVis. Run `python app.py` and open http://127.0.0.1:8050/ in your browser."""

import dash
from dash import ALL, Dash, Input, Output, State, clientside_callback, dcc, html
from flask import has_request_context, jsonify

from tennisvis import __version__, live, ui
from tennisvis.config import ATTRIBUTION

NAV = [("Home", "/"), ("Dynamics", "/dynamics"), ("GeoTennis", "/geotennis"), ("Leaderboard", "/leaderboard"), ("Players", "/players"),
       ("Head to Head", "/h2h"), ("Tournaments", "/tournaments"), ("Elo", "/elo"), ("Records Search", "/records"), ("Stats Visualization", "/stats"),
       ("DSTennis", "/ds")]

app = Dash(__name__, use_pages=True, title="TennisVis", update_title=None, compress=True, suppress_callback_exceptions=True, meta_tags=[
    {"name": "viewport", "content": "width=device-width, initial-scale=1"},
    {"name": "description", "content": "Tennis careers, rankings, records and ratings of the men's and women's tours since 1877, in interactive charts."},
])
server = app.server


def layout():
    if not has_request_context():       # Dash calls this once at import, before the server forks: open no database there
        return html.Div()
    through = live.meta()["through"]
    newest = max(through[t][k] for t in "MW" for k in ("tour", "challenger"))
    return html.Div([
        html.A("Skip to the content", href="#content", className="skip"),
        html.Header([
            html.Img(src=app.get_asset_url("logo.png"), alt=""),
            dcc.Link("TennisVis", href="/", className="brand"),
            html.Div(f"Results through {ui.day(newest)}", className="updated"),
        ], className="masthead"),
        html.Nav([dcc.Link(name, href=href, id={"type": "nav", "href": href}) for name, href in NAV], id="menu", **{"aria-label": "Main"}),
        html.Main(dash.page_container, id="content"),
        html.Footer(className="site", children=[
            html.Div(ATTRIBUTION),
            html.Div(["Men's rankings after 8 June 2026 are estimated from match results. ", dcc.Link("About the data", href="/about")]),
            html.Div([f"TennisVis {__version__}, made with heart for tennis lovers by Jerry Cheng. Suggestions or comments: ",
                      html.A("chengguo@uchicago.edu", href="mailto:chengguo@uchicago.edu")]),
        ]),
    ])


app.layout = layout

clientside_callback(
    """(path, ids) => ids.map(i => {
        const at = i.href === '/' ? path === '/' : (path || '').startsWith(i.href) || (i.href === '/players' && (path || '').startsWith('/player/'));
        return at ? 'active' : '';
    })""",
    Output({"type": "nav", "href": ALL}, "className"), Input("_pages_location", "pathname"), State({"type": "nav", "href": ALL}, "id"),
)


@server.get("/healthz")
def health():
    """For uptime checks: which data is being served."""
    meta = live.meta()
    return jsonify(status="ok", version=__version__, built=meta["built"], through=meta["through"], matches=meta["matches"])


if __name__ == "__main__":
    app.run(debug=True)
