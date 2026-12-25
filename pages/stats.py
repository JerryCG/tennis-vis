import datetime as dt
import json

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import metrics, queries, ui
from tennisvis.charts import compare, theme
from tennisvis.charts.lines import short_names

dash.register_page(__name__, name="Stats Visualization", title="Stats Visualization: compare up to eight players | 果子狸のTennisVis")
DEFAULT = ["M104925", "M104745", "M103819"]
GROUPS = {      # choosing one replaces the players on the page
    "@big3": ("Big Three", "Djokovic, Nadal, Federer", DEFAULT),
    "@big4": ("Big Four", "Djokovic, Nadal, Federer, Murray", [*DEFAULT, "M104918"]),
    "@now": ("Men now", "Sinner, Alcaraz, Zverev, Djokovic", ["M206173", "M207989", "M100644", "M104925"]),
    "@wnow": ("Women now", "Sabalenka, Swiatek, Gauff, Rybakina", ["W214544", "W216347", "W221103", "W214981"]),
    "@w2000": ("Women since 2000", "Serena, Venus, Sharapova, Henin, Clijsters", ["W200033", "W200748", "W201345", "W200003", "W200079"]),
    "@w1990": ("Women before 2000", "Graf, Seles, Navratilova, Evert", ["W200414", "W200652", "W200293", "W200259"]),
    "@m1990": ("Men of the 1990s", "Sampras, Agassi, Becker, Edberg", ["M101948", "M101736", "M101414", "M101222"]),
    "@m1980": ("Men of the 1980s", "Borg, Connors, McEnroe, Lendl", ["M100437", "M100284", "M100581", "M100656"]),
}
SURFACES = {"": "All", "Hard": "Hard", "Clay": "Clay", "Grass": "Grass", "Carpet": "Carpet"}
LEVELS = {"tour": "Tour level", "all": "All levels"}
PICK, SLOTS = ui.pick("stats"), "st-slots"
USUAL_WINDOW = ("50", "100")       # of the moving win percentage: longer for five players or more, because short windows make their lines cross all the time
GRAPH = {"displayModeBar": False, "responsive": True}

# id: (title, tabs or None, wide). The first tab is the usual one; another one goes into the address.
CARDS = {
    "titles": ("Titles", {"all": "Overview", "gs": "Grand Slams", "1000": "1000 events"}, True),
    "win": ("Win percentage", {"surface": "Surface", "slam": "Slams", "round": "Slam rounds", "level": "Level"}, True),
    "versus": ("Against each other", None, False),
    "thrill": ("Thrillers", {"bigheart": "Big Heart", "crystalheart": "Crystal Heart", "wl": "Won-lost", "gswl": "Slams"}, False),
    "form": ("Moving win percentage", {"10": "10", "25": "25", "50": "50", "100": "100", "200": "200"}, True),
    "averages": ("Averages", None, False),
    "breaks": ("Break points", {"saved": "Saved", "won": "Won", "faced": "Faced", "earned": "Earned"}, False),
    "match": ("Match by match", {"ace_pct": "Aces", "df_pct": "Double faults", "first_in_pct": "1st in", "first_won_pct": "1st won", "second_won_pct": "2nd won",
                                 "return_won_pct": "Return points", "points_won_pct": "All points", "dominance": "Dominance ratio"}, True),
}
PARTS = [
    ("results", "Results", "Titles, wins and turnarounds.", ("titles", "win", "versus", "thrill")),
    ("form", "Form", "The highs and lows of a career.", ("form",)),
    ("play", "Serve and return", "From match statistics, which start in 1991 for men and in 2003 for women.", ("averages", "breaks", "match")),
]


# ---- the chosen players ----

def chosen(slots):
    """{id: player} in the order of the slots."""
    return queries.players([i for i in (slots or [])[:theme.MAX_PLAYERS] if i])


def names(ids):
    """{id: name to show}. Namesakes get their country added."""
    found = queries.players(ids)
    all_ = [p["name"] for p in found.values()]
    return {i: p["name"] if all_.count(p["name"]) == 1 else f"{p['name']} ({p['ioc'] or i})" for i, p in found.items()}


def colors(slots):
    """{name: colour}. The colour belongs to the slot, so it stays when others leave."""
    known = names(chosen(slots))
    return {known[i]: theme.SERIES[n] for n, i in enumerate(slots or []) if i in known}


def dot(n):
    return html.I(className="st-dot", style={"background": f"var(--s{n + 1})"})


def lineup(slots):
    """The players with their colours: chips with remove buttons, and the short strip that stays on top on small screens."""
    known = names(chosen(slots))
    taken = [(n, i) for n, i in enumerate(slots or []) if i in known]
    chips = [html.Li([dot(n), html.Span(known[i], className="st-name"), html.Button("×", id={"type": "st-drop", "slot": n}, title=f"Remove {known[i]}", **{"aria-label": f"Remove {known[i]}"})],
                     style={"--c": f"var(--s{n + 1})"}) for n, i in taken]
    short = short_names([known[i] for _, i in taken])
    return chips or [html.Li("Nobody yet. Add a player.", className="st-nobody")], [html.Span([dot(n), *named(known[i], s)]) for (n, i), s in zip(taken, short, strict=True)]


def named(name, short):
    """A name for wide and for narrow screens."""
    return html.Span(name, className="long"), html.Span(short, className="short")


# Players come and go in the browser: there the list is always the newest, so quick clicks do not undo each other.
clientside_callback("""(picked, _drop, _rival, was) => {
    const none = dash_clientside.no_update, by = dash_clientside.callback_context.triggered[0], id = dash_clientside.callback_context.triggered_id;
    if (!by || !by.value) return [none, none];       // a button was only drawn, not pressed
    const slots = Array.from({ length: MOST }, (_, i) => (was || [])[i] || null);
    if (id.type === 'st-drop') {        // the keyboard goes on with the next player, or to the menu
        slots[id.slot] = null;
        setTimeout(() => {
            const left = [...document.querySelectorAll('#st-list button')], at = slots.slice(0, id.slot).filter(Boolean).length;
            if (document.activeElement === document.body) (left[Math.min(at, left.length - 1)] || document.querySelector('.st-side .dash-dropdown')).focus({ preventScroll: true });
        }, 400);
        return [slots, none];
    }
    const added = id.type === 'st-rival' ? id.id : picked;
    if (!slots.includes(added) && slots.includes(null)) slots[slots.indexOf(null)] = added;
    return [slots, null];
}""".replace("MOST", str(theme.MAX_PLAYERS)), Output(SLOTS, "data"), Output(PICK, "value"), Input(PICK, "value"), Input({"type": "st-drop", "slot": ALL}, "n_clicks"), Input({"type": "st-rival", "id": ALL}, "n_clicks"),
                    State(SLOTS, "data"), prevent_initial_call=True)


@callback(Output("st-list", "children"), Output("st-strip", "children"), Output(PICK, "disabled"), Output(PICK, "placeholder"), Output("st-next", "children"), Input(SLOTS, "data"))
def show_lineup(slots):
    found = chosen(slots)
    full = len(found) >= theme.MAX_PLAYERS
    return *lineup(slots), full, "Eight is the most" if full else "Add a player", onward(found)


def onward(found):
    """Where these players lead: the meetings of the first two, and the careers of all who play the same tour."""
    ids = list(found)
    if not ids:
        return None
    mine = [i for i in ids if i[0] == ids[0][0]]
    first = short_names([found[i]["name"] for i in mine[:2]])
    return ui.onward(dcc.Link(f"{first[0]} v {first[1]}, every match" if len(mine) > 1 else "Head to Head", href=ui.url("/h2h", a=mine[0], b=mine[1] if len(mine) > 1 else None)),
                     dcc.Link("Careers year by year", href=ui.url("/dynamics", tour=ids[0][0], players=",".join(mine)) + "#careers"),
                     dcc.Link("What goes with winning", href=ui.url("/ds", tour=ids[0][0])))


# ---- the page ----

def switch(id, options, value, **kw):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value, inline=True, className="switch", **kw)


def section(key, tab, finals=False):
    """One card with its tabs. `tab` is the one to start with."""
    title, modes, wide = CARDS[key]
    head = [html.H3(title, id=f"st-{key}-title")]
    if modes:
        head.append(html.Div([html.Span("Matches in the window", className="label") if key == "form" else None, switch(f"st-{key}", modes, tab), dcc.Checklist(id="st-finals", options=[{"label": "Finals only", "value": "F"}], value=["F"] if finals else [], className="st-finals") if key == "win" else None], className="st-modes"))
    body = [html.Div(id=f"st-{key}-table")] if key in ("versus", "averages") else [
        html.Div(id=f"n-{key}", className="st-about"),
        html.Div(dcc.Graph(id=f"g-{key}", figure=theme.empty("Loading…", height=430), config=GRAPH, className="st-graph", style={"height": "430px"}), className="graph-box"), html.Div(id=f"t-{key}", className="st-numbers")]
    return html.Section([html.Div(head, className="st-head"), *body], className="card st-card" + (" wide" if wide else ""), id=f"at-{key}")


def valid(day):
    try:
        return dt.date.fromisoformat(day).isoformat() if day else None
    except ValueError:
        return None


def layout(players=None, surface=None, level=None, start=None, end=None, finals=None, **tabs):
    slots = [p if p and queries.player(p) else None for p in (players or "").split(",")][:theme.MAX_PLAYERS]
    slots = slots if any(slots) else DEFAULT
    found, (listed, strip) = chosen(slots), lineup(slots)
    start, end, surface, level = valid(start), valid(end), surface if surface in SURFACES else "", level if level in LEVELS else "tour"
    usual = {k: next(iter(modes)) for k, (_, modes, _) in CARDS.items() if modes} | {"form": USUAL_WINDOW[len(found) > 4]}
    tab = {k: tabs[k] if tabs.get(k) in CARDS[k][1] else first for k, first in usual.items()}
    return html.Div([
        ui.heading("Stats Visualization", "Compare up to eight players, men or women, over their careers or any dates.", "/stats"),
        dcc.Store(id=SLOTS, data=slots), dcc.Store(id="st-small"), html.Div(id="st-url", hidden=True),
        html.Div([
            html.Aside([
                html.Div([html.H2("Players and filters"), html.Button("Done", className="primary st-done", type="button")], className="st-sheet-head"),
                html.Section([
                    html.H2("Players"), html.Ul(listed, id="st-list"),
                    ui.player_picker("stats", None, placeholder="Add a player"),
                    dcc.Dropdown(id="st-group", placeholder="Or start from a group", searchable=False, clearable=False, maxHeight=360, className="st-quiet",
                                 options=[{"label": html.Span([title, html.Span(who, className="hint")], className="st-group"), "value": k} for k, (title, who, _) in GROUPS.items()]),
                ], className="st-players"),
                html.Section([
                    html.H2("Matches"),
                    ui.field("Dates", dcc.DatePickerRange(id="st-dates", clearable=True, display_format="D MMM YYYY", start_date=start, end_date=end, start_date_placeholder_text="From", end_date_placeholder_text="To")),
                    html.Div([html.Div("Surface", className="label"), switch("st-surface", SURFACES, surface)], className="field"),
                    html.Div([html.Div("Level", className="label"), switch("st-level", LEVELS, level)], className="field"),
                ], className="st-fields"),
                html.Nav([html.A("Scoreboard", href="#at-board", className="st-part-link"), *[html.Div([html.A(name, href=f"#part-{part}", className="st-part-link"),
                          html.Div([html.A(CARDS[k][0], href=f"#at-{k}") for k in keys])]) for part, name, _, keys in PARTS]], className="st-index", **{"aria-label": "On this page"}),
            ], className="st-side", id="st-side", **{"aria-label": "Players and filters", "data-open": "false"}),
            html.Div([html.Div(strip, id="st-strip"), html.Button("Change", className="plain st-change", type="button", **{"aria-label": "Change players and filters", "aria-expanded": "false", "aria-controls": "st-side"})], className="st-strip"),
            html.Div([
                html.Section([html.Div([html.H2("Scoreboard"), html.P(scope(start, end, surface, level), id="st-scope")], className="st-head"), html.Div(scoreboard(names(found), None, slots), id="st-board")], className="card wide st-card", id="at-board"),
                *[x for part, name, about, keys in PARTS for x in (html.Div([html.H2(name), html.P(about)], className="st-part", id=f"part-{part}"), *[section(k, tab.get(k), finals == "F") for k in keys])],
            ], className="st-main"),
        ], className="st-page", id="st-page", **{"data-small": "st-small"}),
        html.Div(onward(found), id="st-next"),
    ], className="stack")


clientside_callback("() => TV.stats()", Output("st-small", "data"), Input("st-page", "id"))       # assets/page-stats.js. Says also if the screen is small
clientside_callback(        # a group takes the place of the whole list
    "group => group ? [" + json.dumps({k: ids for k, (*_, ids) in GROUPS.items()}) + "[group], null] : [dash_clientside.no_update, dash_clientside.no_update]",
    Output(SLOTS, "data", allow_duplicate=True), Output("st-group", "value"), Input("st-group", "value"), prevent_initial_call=True)

# The address follows the choices, so the page can be shared or reloaded. Two or more new players at once are a step of their own in the browser's history, so the back button brings the old ones back.
clientside_callback(
    """(slots, start, end, surface, level, finals, ...tabs) => {
        if (location.pathname !== '/stats') return '';
        const q = new URLSearchParams(), put = (name, value, usual) => { if (value && value !== usual) q.set(name, value); }, ids = (slots || []).map(x => x || '').join(',').replace(/,+$/, '');
        const before = (new URLSearchParams(location.search).get('players') || DEFAULT).split(','), many = (slots || []).filter(x => x).length > 4;
        put('players', ids); put('surface', surface); put('level', level, 'tour'); put('start', start); put('end', end); put('finals', (finals || [])[0]);
        USUAL.forEach(([name, first], i) => put(name, tabs[i], name === 'form' ? WINDOW[+many] : first));
        TV.note('/stats' + (q.size ? '?' + String(q).replaceAll('%2C', ',') : '') + location.hash, (slots || []).filter(x => x && !before.includes(x)).length > 1);
        return '';
    }""".replace("DEFAULT", json.dumps(",".join(DEFAULT))).replace("USUAL", json.dumps([[k, next(iter(modes))] for k, (_, modes, _) in CARDS.items() if modes])).replace("WINDOW", json.dumps(USUAL_WINDOW)),
    Output("st-url", "children"), Input(SLOTS, "data"), Input("st-dates", "start_date"), Input("st-dates", "end_date"), Input("st-surface", "value"), Input("st-level", "value"), Input("st-finals", "value"),
    *[Input(f"st-{k}", "value") for k, (_, modes, _) in CARDS.items() if modes], prevent_initial_call=True)


# ---- charts ----

BASE = [Input(SLOTS, "data"), Input("st-dates", "start_date"), Input("st-dates", "end_date"), Input("st-surface", "value"), Input("st-level", "value")]


@queries.cached(keep=6)
def rows(ids, start, end, surface, level):
    """{name: match rows, oldest first} in the chosen order."""
    return {n: queries.records(i, surface=surface or None, start=start, end=end, level=level).iloc[::-1] for i, n in names([i for i in ids or [] if i][:theme.MAX_PLAYERS]).items()}


def about(info, slots, cover, lead):
    """What the chart measures, and one number per player beside their colour. With `cover` also the matches behind that number. With `lead` a name can be pressed."""
    slot = {c: n + 1 for n, c in enumerate(theme.SERIES)}
    tints = colors(slots)
    behind = {n: f"{known:,} match{'' if known == 1 else 'es'}, {when}" for n, (known, _, when, few) in cover.items() if known and (few or len(tints) <= 4)}
    key = [(html.Button if lead else html.Span)([html.I(style={"background": f"var(--s{slot[tints[n]]})"}), n, html.B(v), html.Small(behind[n]) if n in behind else None], **({"data-name": n, "aria-pressed": "false"} if lead else {}))
           for n, v in info["key"].items() if n in tints]
    return [html.P(info["note"], className="note top"), html.Div(key, className="tv-key") if key else None]


def numbers(info):
    """The table below a chart. The counts behind a percentage stand on a line of their own, so three players fit into half a card."""
    who = {str(i): n for i, n in enumerate(info["table"])}

    def cell(text):
        share, _, counts = text.partition(" (")
        return [share, html.Small(counts.removesuffix(")").replace("/", " of "))] if counts else text
    return ui.table_view({"_": ""} | who, [{"_": c} | {i: cell(info["table"][n][k]) for i, n in who.items()} for k, c in enumerate(info["cats"])], numeric=set(who)) if info["cats"] else None


def chart(key, draw, *more):
    """Register one chart: it redraws when the players, a filter or its own tab change."""
    @callback(Output(f"g-{key}", "figure"), Output(f"g-{key}", "style"), Output(f"n-{key}", "children"), Output(f"t-{key}", "children"), *BASE, Input("st-small", "data"), Input(f"st-{key}", "value"), *more)
    @queries.cached(keep=2)        # with many players one answer is about 250 KB
    def update(slots, start, end, surface, level, small, *mode):
        if small is None:       # the browser has not said yet
            raise dash.exceptions.PreventUpdate
        frames = rows(slots, start, end, surface, level)
        fig = draw(frames, *mode, colors=colors(slots), small=small) if frames else theme.empty("Choose at least one player.", height=140)
        info = fig.layout.meta
        fig.update_layout(meta=None)
        size = {"height": f"{fig.layout.height}px"}         # on a resize Plotly takes the height of the box
        return (fig, size, about(info, slots, compare.coverage(frames) if key == "breaks" else {}, key == "form"), numbers(info)) if info else (fig, size, None, None)


chart("titles", compare.titles)
chart("win", lambda f, by, finals, **kw: compare.win_rate(f, by, bool(finals) and by != "round", **kw), Input("st-finals", "value"))
chart("form", lambda f, window, **kw: compare.moving_win_rate(f, int(window), **kw))
chart("match", compare.distribution)
chart("breaks", compare.break_points)
chart("thrill", compare.thrill)


@callback(Output("st-finals", "options"), Input("st-win", "value"))
def finals(by):
    return [{"label": "Finals only", "value": "F", "disabled": by == "round"}]


def best(values, higher=True):
    """The leading value, or None when there is nothing to compare."""
    known = [v for v in values if v is not None and v == v]
    return (max if higher else min)(known) if len(known) > 1 and len(set(known)) > 1 else None


def scope(start, end, surface, level):
    """Which matches the page counts, in words."""
    days = f"{ui.day(start)} to {ui.day(end)}" if start and end else f"Since {ui.day(start)}" if start else f"Until {ui.day(end)}" if end else "Whole careers"
    return f"{days}, {surface.lower() if surface else 'all surfaces'}, {LEVELS[level].lower()}"


BOARD = [("Matches won", "Won", "{:.1f}%"), ("Titles", "Titles", "{:,}"), ("Slams", "Slams", "{:,}"), ("1000 events", "1000", "{:,}"), ("Top 10 wins", "Top 10", "{:,}")]


def scoreboard(who, frames, slots):
    """One row per player, like the board on court. The best number of each column stands out. Without frames the numbers are left empty, so the page keeps its shape until they come."""
    lines, old = [], {n: compare.before_1000(f) for n, f in (frames or {}).items()}
    for i, n in who.items():
        if not frames:
            lines.append((i, n, [None] * len(BOARD), "\u00a0"))
            continue
        f = frames[n]
        played = f[f.status != "W/O"]
        won = f[compare.title_won(f)]
        lines.append((i, n, [round(100 * played.won.mean(), 1) if len(played) else None, len(won), int((won.tier == "G").sum()), None if old[n] == "all" else int((won.tier == "M").sum()),
                             int((played.won & (played.opp_rank <= 10)).sum())], ui.record(played.won.sum(), (~played.won).sum())))
    top = [best([v[k] for _, _, v, _ in lines]) for k in range(len(BOARD))]
    since = html.Small(f"since {compare.FIRST_1000}") if any(old.values()) else None
    head = html.Tr([html.Th("Player", scope="col"), html.Th("Won-lost", scope="col", className="st-wide"), *[html.Th([*named(long, short), since if long == "1000 events" else None], scope="col") for long, short, _ in BOARD]])
    body = [html.Tr([html.Th(html.Div([dot(slots.index(i)), ui.flag(queries.player(i)["ioc"]), html.Div([ui.player_link(i, named(n, s)), html.Small(record, className="st-record")])], className="st-who"), scope="row"), html.Td(record, className="st-wide"),
                     *[html.Td(("–" if v is None else form.format(v)) if frames else None, className="lead" if v is not None and v == top[k] else None) for k, (v, (_, _, form)) in enumerate(zip(values, BOARD, strict=True))]])
            for (i, n, values, record), s in zip(lines, short_names(list(who.values())), strict=True)]
    return html.Table([html.Thead(head), html.Tbody(body)], className="st-board")


def rivals(f):
    """The opponents met most often: id, name, matches won and played."""
    met = f[f.scored].groupby("opp_id").agg(name=("opp_name", "first"), won=("won", "sum"), played=("won", "size")).sort_values(["played", "won"], ascending=False, kind="stable").head(11)
    return list(met.itertuples())


def versus(who, frames, slots):
    """Wins of the player in the row over the player in the column. The stronger the tint, the clearer the lead."""
    called = {i: named(n, s) for (i, n), s in zip(who.items(), short_names(list(who.values())), strict=True)}
    head = html.Tr([html.Td(), *[html.Th([dot(slots.index(i)), *called[i]], scope="col") for i in who], html.Th("All", scope="col", className="sum")])
    body = []
    for i, n in who.items():
        f = frames[n][frames[n].scored]
        cells, both = [], [0, 0]
        for j, m in who.items():
            r = f[f.opp_id == j]
            w, lost = int(r.won.sum()), int((~r.won).sum())
            both = [both[0] + w, both[1] + lost]
            if i == j or not w + lost:
                cells.append(html.Td("" if i == j else "–", className="same" if i == j else None))
                continue
            lean = (w - lost) / (w + lost + 2)       # one win says less than ten
            tint = {"background": f"color-mix(in oklab, var(--{'won' if lean > 0 else 'lost'}) {14 + 32 * abs(lean):.0f}%, var(--raised))"} if lean else {}
            cells.append(html.Td(dcc.Link(ui.record(w, lost), href=ui.url("/h2h", a=i, b=j), title=f"{n} against {m}: every match"), style=tint))
        body.append(html.Tr([html.Th(html.Div([dot(slots.index(i)), html.Span(called[i])]), scope="row"), *cells, html.Td(ui.record(*both) if sum(both) else "–", className="sum")]))
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)], className="st-versus" + (" many" if len(who) > 5 else " some" if len(who) > 3 else "")), className="scroll", tabIndex=0)


def opponents(i, f):
    """For one player alone: the rivals met most often."""
    lines = [{"name": ui.player_link(r.Index, r.name), "played": r.played, "record": dcc.Link(ui.record(r.won, r.played - r.won), href=ui.url("/h2h", a=i, b=r.Index)), "won": ui.pct(100 * r.won / r.played)} for r in rivals(f)]
    return [html.P("The opponents met most often. Open a result to see the matches.", className="note top"), ui.table({"name": "Opponent", "played": "Matches", "record": "Won-lost", "won": "Won"}, lines, numeric=("played", "record", "won"))]


@callback(Output("st-board", "children"), Output("st-scope", "children"), Output("st-versus-title", "children"), Output("st-versus-table", "children"), Output("st-averages-table", "children"), *BASE)
@queries.cached(keep=2)
def together(slots, *rest):
    frames, who, said = rows(slots, *rest), names(chosen(slots)), scope(*rest)
    if not frames:
        ask = html.P("Choose at least one player.", className="note top")
        return ask, said, CARDS["versus"][0], ask, ask
    board, alone = scoreboard(who, frames, slots), len(frames) == 1
    met = frames if rest[-1] == "all" else rows.__wrapped__(slots, *rest[:-1], "all")        # who beat whom has its own rule for the levels, the one of Head to Head, so both pages show the same score
    if alone:
        (i, f), = zip(who, met.values(), strict=True)
        board = [board, html.Div([html.Span("Add a rival"), *[html.Button(r.name, id={"type": "st-rival", "id": r.Index}, className="plain") for r in rivals(f)[:3]]], className="st-rivals")]
        grid = opponents(i, f)
    else:
        grid = [html.P("Wins and losses of the player on the left against the player above. Open a result to see the matches.", className="note top"), versus(who, met, slots)]
    return board, said, "Main rivals" if alone else CARDS["versus"][0], grid, averages(who, frames, slots)


def averages(who, frames, slots):
    """Serve and return over all selected matches, one column per player."""
    totals, cover = {n: metrics.total_rates(f) for n, f in frames.items()}, compare.coverage(frames)
    body = [{"_": "Matches with statistics"} | {n: f"{known:,}" for n, (known, *_) in cover.items()}, {"_": "Share of all matches"} | {n: ui.pct(100 * known / total, 0) if total else "–" for n, (known, total, *_) in cover.items()},
            {"_": "Years"} | {n: when or "–" for n, (_, _, when, _) in cover.items()}]
    for k, (label, _, high) in metrics.RATES.items():
        digits = 2 if k == "dominance" else 1       # as many as are shown: who shares the best number shares the bold type
        lead = best([round(t[k], digits) for n, t in totals.items() if not cover[n][3]], high)
        if any(t[k] == t[k] for t in totals.values()):
            cell = {n: "–" if t[k] != t[k] else f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k]) for n, t in totals.items()}
            body.append({"_": label} | {n: html.B(v) if lead is not None and round(totals[n][k], digits) == lead and not cover[n][3] else v for n, v in cell.items()})
    head = {n: ui.player_link(i, [dot(slots.index(i)), *named(n, s)]) for (i, n), s in zip(who.items(), short_names(list(who.values())), strict=True)}
    return [html.P("All points added up over the selected matches." + ("" if len(who) == 1 else " The best of each row is bold.") + compare.few(cover, frames, "Not counted among the best where"), className="note top"),
            html.Div(ui.table({"_": ""} | head, body, numeric=tuple(frames)), className="st-averages" + (" many" if len(who) > 5 else " some" if len(who) > 3 else "")),
            html.P("Dominance ratio: share of return points won divided by share of service points lost. Above 1 usually wins.", className="note")]
