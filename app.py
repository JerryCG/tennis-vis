"""TennisVis. Run `python app.py` and open http://127.0.0.1:8050/ in your browser."""

import os
from functools import wraps
from urllib.parse import quote

import dash
from dash import ALL, Dash, Input, Output, State, clientside_callback, dcc, html
from flask import has_request_context, jsonify, request

from tennisvis import __version__, answers, feeds, live, menu, ui
from tennisvis.charts import theme
from tennisvis.config import ATTRIBUTION

NAME, ABOUT = "果子狸のTennisVis", "Tennis careers, rankings, records and ratings of the men's and women's tours since 1877, in interactive charts."
app = Dash(__name__, use_pages=True, title=NAME, update_title=None, compress=True, suppress_callback_exceptions=True, meta_tags=[
    {"name": "viewport", "content": "width=device-width, initial-scale=1"},
])
server = app.server


def once(layout):
    """An address can name something twice (?tour=M&tour=W), and Dash then passes a list. Pages expect one value: the first."""
    @wraps(layout)
    def with_single_values(**given):
        return layout(**{k: v[0] if isinstance(v, list) else v for k, v in given.items()})
    return with_single_values


LINES = {href: about for _, href, about, _ in [*(page for _, pages in menu.GROUPS for page in pages), menu.ABOUT]}
for page in dash.page_registry.values():
    page["description"] = f"{LINES[page['path']]}. {ABOUT}" if page["path"] in LINES else ABOUT       # for search engines, and under a shared link beside assets/app.png
    if callable(page["layout"]):
        page["layout"] = once(page["layout"])
server.config["MAX_CONTENT_LENGTH"] = 1 << 20           # the largest request of a page is a few KB. Else one large body fills the memory
server.config["SEND_FILE_MAX_AGE_DEFAULT"] = 7 * 86400     # flags, fonts and the map; scripts and styles carry their own version
feeds.register(server)

# The session is chosen before anything is drawn, so a page never flashes in the other one.
app.index_string = """<!DOCTYPE html>
<html lang="en">
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        <link rel="icon" type="image/svg+xml" href="/assets/logo-tab.svg">
        <link rel="apple-touch-icon" href="/assets/icons/apple.png">
        <link rel="manifest" href="/manifest.webmanifest">
        <script>(function(){var s;try{s=JSON.parse(localStorage.getItem('tv-session'))}catch(e){}
        document.documentElement.dataset.theme=s||(matchMedia('(prefers-color-scheme: light)').matches?'day':'night')})()</script>
        """ + theme.head() + """
        <link rel="preload" href="/assets/fonts/cormorant-garamond-latin-600-normal.woff2" as="font" type="font/woff2" crossorigin>
        <link rel="preload" href="/assets/fonts/guozili-noto-serif-sc-600.woff2" as="font" type="font/woff2" crossorigin>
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


def page_link(page, **kw):
    name, href, about, words = page
    return dcc.Link([html.B(name, **{"data-words": words}), html.Span(about)], href=href, id={"type": "nav", "href": href}, **kw)


def group(name, pages):
    """One of the three menu groups: a button with a small panel. In the sheet on phones every panel is open and the name is only a heading. See assets/16-menu.js."""
    panel = "menu-" + name.lower()
    return html.Div([
        html.Button(name, id={"type": "nav-group", "name": name}, className="group-button", **{"aria-expanded": "false", "aria-controls": panel}),
        html.Div([html.Div(name, className="group-name"), *map(page_link, pages)], className="group-panel", id=panel),
    ], className="group")


def news():
    """How new everything is, for the foot of every page."""
    guessed = ui.guessed_weeks()
    return f"{ui.results()} {ui.rankings()}" + (f" Men's rankings {'' if guessed.startswith('since') else 'of '}{guessed} are estimated." if guessed else "")


def layout():
    if not has_request_context():       # Dash calls this once at import, before the server forks: open no database there
        return html.Div()
    return html.Div([
        html.A("Skip to the content", href="#content", className="skip-link"),
        html.Header(id="menu", children=[
            dcc.Link([html.Span(html.Img(src=app.get_asset_url("logo.svg"), alt=""), className="brand-mark"),
                      html.Span([html.Span("果子狸の", className="brand-own"), html.B("TennisVis"), html.Small(" A Tennis Data Hub")], className="brand-name")], href="/", id="brand", className="brand", title="Home"),
            html.Nav([*[group(*g) for g in menu.GROUPS], page_link(menu.ABOUT, className="group-about")], className="links", id="menu-pages", **{"aria-label": "Main"}),
            html.Button([icon("find"), html.Span("Find a player"), html.Kbd("/")], className="find", title="Find a player or page (/)", **{"aria-label": "Find a player or page"}),
            html.Button([icon("moon"), icon("sun")], className="session", **{"aria-label": "Switch between night and day session"}),
            html.Button(icon("menu"), className="menu-button", **{"aria-label": "Menu", "aria-expanded": "false", "aria-controls": "menu-pages"}),
        ]),
        html.Main(dash.page_container, id="content"),
        html.Footer(className="site", children=[
            html.P([html.Span(f"TennisVis {__version__}, made with heart for tennis lovers by Jerry Cheng.", className="footer-made"), html.Span([
                dcc.Link("About the data", href="/about"), html.A("Code on GitHub", href="https://github.com/JerryCG/tennis-vis", target="_blank", rel="noopener"),
                html.A("chengguojerry@gmail.com", href="mailto:chengguojerry@gmail.com", title="Suggestions or comments")], className="footer-links")]),
            html.P(f"{news()} {ATTRIBUTION}"),
        ]),
    ], className="hall")


app.layout = layout

clientside_callback(
    """(path, ids, groups) => {
        const base = i => i.href === '/about' ? 'group-about' : '', at = i => (path || '').startsWith(i.href) || (i.href === '/players' && (path || '').startsWith('/player/'));
        const here = ids.find(at), a = here && [...document.querySelectorAll('#menu .links a')].find(x => x.getAttribute('href').split('?')[0] === here.href), group = a && a.closest('.group');
        const name = group && group.querySelector('button').textContent;
        document.querySelectorAll('#menu .links a').forEach(x => x === a ? x.setAttribute('aria-current', 'page') : x.removeAttribute('aria-current'));
        return [ids.map(i => (base(i) + (i === here ? ' active' : '')).trim()), groups.map(g => 'group-button' + (g.name === name ? ' active' : '')), ids.map(i => TV.mine(i.href)), TV.mine('/')];
    }""",
    Output({"type": "nav", "href": ALL}, "className"), Output({"type": "nav-group", "name": ALL}, "className"), Output({"type": "nav", "href": ALL}, "href"), Output("brand", "href"), Input("_pages_location", "pathname"),
    State({"type": "nav", "href": ALL}, "id"), State({"type": "nav-group", "name": ALL}, "id"),
)
clientside_callback("() => { TV.opened(); }", Input("_pages_content", "children"))       # where a new page opens and where the focus goes
# the pages beside this one, above its title, keep the choice between men and women too, and so do links made with ui.mine()
for kind in ("near", "mine"):
    clientside_callback("ids => ids.map(i => TV.mine(i.href))", Output({"type": kind, "href": ALL}, "href"), Input({"type": kind, "href": ALL}, "id"))


@server.before_request
def visited():
    """A visitor is here, so an update should wait. Health checks and files do not count."""
    if request.path.startswith(("/_dash-update-component", "/feed/")):
        live.visit()


answers.register(server)        # after visited(), which must see every request


@server.get("/manifest.webmanifest")
def manifest():
    """What a phone or computer needs to install the site as an app. "standalone" opens it without the bar with title and address."""
    icons = [{"src": f"/assets/icons/{kind}-{size}.png", "sizes": f"{size}x{size}", "type": "image/png", "purpose": kind} for kind in ("any", "maskable") for size in (192, 512)]
    night = theme.TOKENS["page"][0]
    return jsonify(id="/", name=NAME, short_name="TennisVis", description=ABOUT, lang="en", start_url="/", scope="/", display="standalone",
                   background_color=night, theme_color=night, icons=icons), {"Content-Type": "application/manifest+json"}


@server.get("/healthz")
def health():
    """For uptime checks: which data is being served, when it was last compared with the sources, and the memory in use (MB)."""
    meta = live.meta()
    return jsonify(status="ok", version=__version__, built=meta["built"], through=meta["through"], matches=meta["matches"],
                   checked=live.checked(), memory=live.memory(os.getpid(), os.getppid()))


if __name__ == "__main__":
    app.run(debug=True)
