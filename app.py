"""TennisVis. Run `python app.py` and open http://127.0.0.1:8050/ in your browser."""

import os
from functools import wraps
from urllib.parse import quote

import dash
from dash import ALL, Dash, Input, Output, State, clientside_callback, dcc, html
from flask import has_request_context, jsonify, request

from tennisvis import __version__, feeds, live, ui
from tennisvis.charts import theme
from tennisvis.config import ATTRIBUTION

NAV = [("Home", "/"), ("Dynamics", "/dynamics"), ("GeoTennis", "/geotennis"), ("Leaderboard", "/leaderboard"), ("Players", "/players"),
       ("Head to Head", "/h2h"), ("Tournaments", "/tournaments"), ("Elo", "/elo"), (["Records", html.Span(" Search")], "/records"), (["Stats", html.Span(" Visualization")], "/stats"),
       ("DSTennis", "/ds")]       # a second word in a span is left out where the bar is short

app = Dash(__name__, use_pages=True, title="TennisVis", update_title=None, compress=True, suppress_callback_exceptions=True, meta_tags=[
    {"name": "viewport", "content": "width=device-width, initial-scale=1"},
    {"name": "description", "content": "Tennis careers, rankings, records and ratings of the men's and women's tours since 1877, in interactive charts."},
])
server = app.server


def once(layout):
    """An address can name something twice (?tour=M&tour=W), and Dash then passes a list. Pages expect one value: the first."""
    @wraps(layout)
    def with_single_values(**given):
        return layout(**{k: v[0] if isinstance(v, list) else v for k, v in given.items()})
    return with_single_values


for page in dash.page_registry.values():
    if callable(page["layout"]):
        page["layout"] = once(page["layout"])
server.config["SEND_FILE_MAX_AGE_DEFAULT"] = 7 * 86400     # flags, fonts and the map; scripts and styles carry their own version
feeds.register(server)

# The session is chosen before anything is drawn, so a page never flashes in the other one.
app.index_string = """<!DOCTYPE html>
<html lang="en">
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        <script>(function(){var s;try{s=JSON.parse(localStorage.getItem('tv-session'))}catch(e){}
        document.documentElement.dataset.theme=s||(matchMedia('(prefers-color-scheme: light)').matches?'day':'night')})()</script>
        """ + theme.head() + """
        <link rel="preload" href="/assets/fonts/archivo.woff2" as="font" type="font/woff2" crossorigin>
        <link rel="preload" href="/assets/fonts/source-sans.woff2" as="font" type="font/woff2" crossorigin>
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>{%config%}{%scripts%}{%renderer%}</footer>
    </body>
</html>"""

ICONS = {
    "find": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
    "moon": '<path d="M20 14.2A8.3 8.3 0 0 1 9.8 4 8.3 8.3 0 1 0 20 14.2z"/>',
    "sun": '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
}


def icon(name):
    """Dash has no SVG elements of its own, so an icon is a mask coloured by the text around it."""
    svg = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{ICONS[name]}</svg>"
    image = "url(\"data:image/svg+xml," + quote(svg, safe="/:=' ") + "\")"
    return html.I(className=f"icon {name}", style={"maskImage": image, "WebkitMaskImage": image})


def layout():
    if not has_request_context():       # Dash calls this once at import, before the server forks: open no database there
        return html.Div()
    through = live.meta()["through"]
    newest = max(through[t][k] for t in "MW" for k in ("tour", "challenger"))
    return html.Div([
        html.A("Skip to the content", href="#content", className="skip-link"),
        html.Header(id="menu", children=[
            dcc.Link([html.Img(src=app.get_asset_url("logo.png"), alt=""), "TennisVis"], href="/", className="brand", title="Home"),
            html.Nav([dcc.Link(name, href=href, id={"type": "nav", "href": href}) for name, href in NAV], className="links", **{"aria-label": "Main"}),
            html.Button([icon("find"), html.Span("Find a player"), html.Kbd("/")], className="find", title="Find a player or page (/)", **{"aria-label": "Find a player or page"}),
            html.Button([icon("moon"), icon("sun")], className="session", **{"aria-label": "Switch between night and day session"}),
            html.Button([icon("menu"), html.Span("Menu")], className="menu-button", **{"aria-label": "Menu", "aria-expanded": "false"}),
        ]),
        html.Main(dash.page_container, id="content"),
        html.Footer(className="site", children=[
            html.Div(f"Results through {ui.day(newest)}."),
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


@server.before_request
def visited():
    """A visitor is here, so an update should wait. Health checks and files do not count."""
    if request.path.startswith(("/_dash-update-component", "/feed/")):
        live.visit()


@server.get("/healthz")
def health():
    """For uptime checks: which data is being served, when it was last compared with the sources, and the memory in use (MB)."""
    meta = live.meta()
    return jsonify(status="ok", version=__version__, built=meta["built"], through=meta["through"], matches=meta["matches"],
                   checked=live.checked(), memory=live.memory(os.getpid(), os.getppid()))


if __name__ == "__main__":
    app.run(debug=True)
