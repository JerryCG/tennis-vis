"""Building blocks shared by every page."""

import datetime as dt
import json
from urllib.parse import urlencode

import dash
import pandas as pd
from dash import ALL, MATCH, Input, Output, State, callback, clientside_callback, dcc, html

from . import feeds, menu, queries
from .charts import theme
from .config import ESTIMATES
from .countries import country_name
from .live import meta, newest

GRAPH_CONFIG = {"displaylogo": False, "responsive": True, "showSendToCloud": False, "displayModeBar": "hover",
                "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "sendDataToCloud"]}
TOUR_NAMES = {"M": "Men", "W": "Women"}
NBSP = "\u00a0"       # keeps words on one line


# ---- text ----

def day(d):
    return "" if d is None or pd.isna(d) else pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")


def as_date(d):
    return None if not d else pd.Timestamp(d).date()


def pct(x, digits=1):
    return "–" if x is None or pd.isna(x) else f"{x:.{digits}f}%"


def record(w, lo):
    return f"{int(w):,}-{int(lo):,}"


def rank_text(rank, kind="official"):
    """Estimated ranks say how sure they are: exact for the first five, "~23" to 50, a range after that. assets/chart-map.js does the same."""
    if rank is None or pd.isna(rank):
        return "–"
    rank = int(rank)
    if kind != "estimated" or rank <= ESTIMATES["sure"]:
        return str(rank)
    if rank <= 50:
        return f"~{rank}"
    low = max(51, (rank - 1) // 10 * 10 + 1)
    return f"{low}-{low + 9 if low > 51 else 60}"


def how_sure(short=False):
    """What tests say about the estimated lists. It stands where such a list is read."""
    e = ESTIMATES
    right = f"In tests the Top 10 was right on {e['right']} of {e['lists']} lists."
    return right if short else f"{right} {e['miss']}"


def official_end(tour):
    """The day of the newest official list, as text."""
    return day(queries.official_end(tour))


def guessed_weeks():
    """Which men's lists are estimated: "15 Jun and 27 Jul to 3 Aug 2026", "since 4 Jan 2027", or nothing."""
    out, later = [], None        # from the end, because a year stands only once
    for first, last in reversed(queries.guessed_weeks()):
        if last > queries.official_end("M"):
            out.append(f"since {day(first)}")
            continue
        end = day(last) if last.year != later else day(last)[:-5]
        out.append(end if first == last else f"{day(first)[:-5] if first.year == last.year else day(first)} to {end}")
        later = last.year
    out.reverse()
    return " and ".join([", ".join(out[:-1]), out[-1]] if len(out) > 1 else out)


def rankings():
    """How new the ranking lists are, in one sentence."""
    men, women = (official_end(t).replace(" ", NBSP) for t in "MW")
    return f"Official rankings of {men}." if men == women else f"Official rankings of {men} (men) and {women} (women)."


def results():
    """How new the tour results are, in one sentence. The archive alone knows only the first day of a tournament, so then it names that."""
    men, women = (day(meta()["through"][t]["tour"]) for t in "MW")
    days = [men] if men == women else [f"{men} (men)", f"{women} (women)"]
    start = "Results through" if meta()["source"] != "archive" else "Results of tournaments that began by"
    return f"{start} {' and '.join(d.replace(' ', NBSP) for d in days)}."


MISSING = {"M": ("itf", ("I",), "ITF events"), "W": ("challenger", ("C", "I", "Q"), "WTA 125, ITF and qualifying events")}


def missing(tour):
    """Levels below the tour whose results end long before the newest result: (the levels, a sentence about it, the last day), or nothing."""
    level, tiers, what = MISSING[tour]
    end = as_date(meta()["through"][tour][level])
    return (tiers, f"Since {end:%B %Y} we have no results of {what}.", end) if (as_date(newest(tour)) - end).days > 60 else None


def age(dob, on=None):
    if dob is None or pd.isna(dob):
        return None
    return int(((pd.Timestamp(on) if on else pd.Timestamp(dt.date.today())) - pd.Timestamp(dob)).days / 365.25)


# ---- links ----

def player_link(pid, name, **kw):
    return dcc.Link(name or "Unknown", href=f"/player/{pid}", **kw) if pid else (name or "Unknown")


def mine(text, href, **kw):
    """A link from a page without a switch between men and women: it opens the tour that the visitor chose last, as the menu does (TV.mine in assets/16-menu.js)."""
    return dcc.Link(text, href=href, id={"type": "mine", "href": href}, **kw)


def url(path, **query):
    query = {k: v for k, v in query.items() if v not in (None, "")}
    return path + ("?" + urlencode(query) if query else "")


# ---- layout ----

def graph(id=None, figure=None, className="", style=None, **kw):
    """A Plotly chart in a box that is as high as the chart from the first moment, so what stands below never moves when the chart arrives.
    The class and the style belong to the box, the id to the chart. An empty style leaves the height to the style sheet."""
    extra = {"id": id} if id else {}
    chart = dcc.Graph(figure=figure if figure is not None else theme.empty("Loading…"), config=GRAPH_CONFIG, **extra, **kw)
    return html.Div(chart, className=f"graph-box {className}".strip(), style={"height": "440px"} if style is None else style)


def live(kind, src=None, data=None, *, height, label, id=None, **kw):
    """A moving chart, drawn in the browser by assets/chart-<kind>.js. `label` says what it shows, for screen readers.
    Give it an address from feeds.url(), or small data directly. Callbacks change its "data-src" or "data-json" (use ui.pack)."""
    extra = {"id": id} if id else {}
    if src:
        extra["data-src"] = src
    if data is not None:
        extra["data-json"] = pack(data)
    return html.Div(className=f"tv-live tv-{kind}", role="group", style={"minHeight": f"{height}px"}, **{"data-tv": kind, "aria-label": label}, **extra, **kw)


def pack(data):
    """Data for a live chart, as text."""
    return json.dumps(data, default=feeds.plain, separators=(",", ":"), ensure_ascii=False)


def flag(ioc):
    """A small round flag, named for screen readers. An unknown country may be None or, from a frame, nan."""
    ioc = ioc if isinstance(ioc, str) else None
    return html.Img(src=f"/assets/flags/{ioc if ioc and len(ioc) == 3 else 'none'}.svg", alt=flag_name(ioc), title=flag_name(ioc), className="flag", width=20, height=20)


def field(label, control, size=""):
    """A labelled control. The label is real text, so the control still makes sense when a value is set."""
    target = getattr(control, "id", None)
    head = html.Label(label, htmlFor=target) if isinstance(target, str) else html.Div(label, className="label")
    return html.Div([head, control], className=f"field {size}".strip())


def filters(*controls):
    return html.Div(controls, className="filters", role="group")


def card(*children, wide=False, **kw):
    return html.Section(children, className="card wide" if wide else "card", **kw)


def trail(at):
    """The small line above a title: the group of the page, and links to the other pages in it."""
    group, pages = menu.siblings(at)
    return group and html.Nav([html.Span(group, className="trail-group"), *[dcc.Link(name, href=href, id={"type": "near", "href": href}, className="here" if href == at else "") for name, href, *_ in pages]],
                              className="trail", **{"aria-label": f"{group}, pages"})


def heading(title, lede=None, at=None, *choice):
    """The top of every page: its group, the title with one line about it, and at the right end what the whole page follows, usually men or women.
    `at` is the address of the page, for the line that names its group."""
    words = html.Div([html.H1(title), html.P(lede, className="lede") if lede else None], className="court-words")
    return html.Div([trail(at), html.Div([words, html.Div(choice, className="court-choice") if choice else None], className="court-row")], className="court")


def onward(*links):
    """One quiet line at the foot of a page: where a visitor may want to go next. links: dcc.Link."""
    return html.Nav([html.Span("Next"), *links], className="onward", **{"aria-label": "Where to go next"})


def fold(label, *controls, **kw):
    """Controls that are open on wide screens and wait behind one button on phones. See assets/10-core.js."""
    return html.Div([html.Button(label, className="fold-button", type="button", **{"aria-expanded": "false"}), html.Div(controls, className="fold-body")], className="fold", **{"data-open": "false"}, **kw)


def tile(label, value, sub=None):
    parts = [html.Div(label, className="label"), html.Div(value, className="value")]
    if sub:
        parts.append(html.Div(sub, className="sub"))
    return html.Div(parts, className="tile")


def table(columns, rows, numeric=(), first=None, what="rows"):
    """Plain HTML table. columns: {key: heading}; rows: list of dicts. With `first`, only so many rows show at first, and a button below shows all."""
    cut = bool(first) and len(rows) > first + 2

    def cls(k):
        return "num" if k in numeric else None

    def cell(v):
        return "" if v is None or (isinstance(v, float) and pd.isna(v)) else v
    head = html.Thead(html.Tr([html.Th(h, className=cls(k), scope="col") for k, h in columns.items()]))
    body = html.Tbody([html.Tr([html.Td(cell(r.get(k)), className=cls(k)) for k in columns], className="rest" if cut and i >= first else None) for i, r in enumerate(rows)])
    box = html.Div(html.Table([head, body], className="data"), className="scroll cut" if cut else "scroll", tabIndex=0)
    return html.Div([box, show_all(len(rows), what)]) if cut else box


def show_all(n, what="rows"):
    """A button that opens the element before it: there the class "cut" hides everything with the class "rest". See assets/10-core.js."""
    return html.Button(f"Show all {n:,} {what}", className="plain show-all", type="button", **{"aria-expanded": "false"})


def table_view(columns, rows, numeric=(), label="Show the numbers"):
    """The accessible twin of a chart: same data, as a table, folded away by default."""
    return html.Details([html.Summary(label), table(columns, rows, numeric)], className="table-view")


# ---- controls ----

def tour_switch(id, value="M"):
    """Men or women, for the right end of the title row. The browser remembers the choice for the links to other pages, see assets/16-menu.js."""
    return html.Div(dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in TOUR_NAMES.items()], value=value, inline=True, className="switch"), className="tour-choice", **{"data-name": "Men or women"})


def choice(id, options, value=None, placeholder=None, clearable=True, **kw):
    """A dropdown. options: list, or {value: label}."""
    opts = [{"label": v, "value": k} for k, v in options.items()] if isinstance(options, dict) else [{"label": str(o), "value": o} for o in options]
    return dcc.Dropdown(id=id, options=opts, value=value, placeholder=placeholder or "All", clearable=clearable, searchable=len(opts) > 8, **kw)


def pick(name, tour=""):
    """The id of a player picker, for use in callbacks."""
    return {"type": "player", "name": name, "tour": tour if tour is ALL else tour or ""}


def _options(found, typed=""):
    out = []
    for r in found:
        years = f"{r['first_season'] or '?'}–{r['last_season'] or '?'}"
        out.append({"label": html.Span([r["name"], html.Span(f" {TOUR_NAMES[r['tour']][0]} · {r['ioc'] or '–'} · {years}", className="hint")]),
                    "value": r["player_id"], "search": f"{typed} {r['name']}"})
    return out


def player_picker(name, value=None, multi=False, tour="", placeholder="Type a name", extra=()):
    chosen = value if isinstance(value, list) else [value] if value else []
    found = list(queries.players(c for c in chosen if c not in dict(extra)).values())
    found += [r for r in queries.search("", tour or None, 30) if r["player_id"] not in chosen]
    fixed = [{"label": label, "value": v, "search": label} for v, label in extra]
    return dcc.Dropdown(id=pick(name, tour), options=fixed + _options(found), value=value, multi=multi, placeholder=placeholder,
                        clearable=multi or bool(extra) or value is None, maxHeight=360, debounce=False)


@callback(Output({"type": "player", "name": MATCH, "tour": MATCH}, "options"), Input({"type": "player", "name": MATCH, "tour": MATCH}, "search_value"),
          State({"type": "player", "name": MATCH, "tour": MATCH}, "value"), State({"type": "player", "name": MATCH, "tour": MATCH}, "options"),
          prevent_initial_call=True)
def _search(typed, value, options):
    typed = (typed or "").strip()
    if len(typed) < 2:
        raise dash.exceptions.PreventUpdate
    fixed = [o for o in options or [] if isinstance(o["label"], str)]
    chosen = [v for v in (value if isinstance(value, list) else [value]) if v and v not in {o["value"] for o in fixed}]
    tour = dash.callback_context.triggered_id["tour"] or None
    found = queries.search(typed, tour, 40)
    ids = {r["player_id"] for r in found}
    kept = [r for i, r in queries.players(chosen).items() if i not in ids]
    return fixed + _options(kept) + _options(found, typed)


clientside_callback(        # a chart has eight colours: a ninth player is not taken
    f"v => Array.isArray(v) && v.length > {theme.MAX_PLAYERS} ? v.slice(0, {theme.MAX_PLAYERS}) : dash_clientside.no_update",
    Output({"type": "player", "name": MATCH, "tour": MATCH}, "value"), Input({"type": "player", "name": MATCH, "tour": MATCH}, "value"), prevent_initial_call=True)


def flag_name(ioc):
    return country_name(ioc) if ioc else "Country unknown"
