import datetime as dt
import json

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, ctx, dcc, html

from tennisvis import metrics, queries, ui
from tennisvis.charts import compare, theme
from tennisvis.charts.lines import short_names

dash.register_page(__name__, name="Stats Visualization", title="Stats Visualization: compare up to eight players | TennisVis")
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
GRAPH = {"displayModeBar": False, "responsive": True}

# id: (title, tabs or None, first tab, wide)
CARDS = {
    "titles": ("Titles", {"all": "Overview", "gs": "Grand Slams", "1000": "1000 events"}, True),
    "win": ("Win percentage", {"surface": "Surface", "slam": "Slams", "round": "Slam rounds", "level": "Level"}, True),
    "versus": ("Against each other", None, False),
    "averages": ("Averages", None, False),
    "form": ("Moving win percentage", {"10": "10", "25": "25", "50": "50", "100": "100", "200": "200"}, True),
    "serve": ("Serve", {"ace_pct": "Aces", "df_pct": "Double faults", "first_in_pct": "1st in", "first_won_pct": "1st won", "second_won_pct": "2nd won"}, False),
    "points": ("Points", {"dominance": "Dominance ratio", "points_won_pct": "All points", "return_won_pct": "Return points"}, False),
    "breaks": ("Break points", {"saved": "Saved", "won": "Won", "faced": "Faced", "earned": "Earned"}, False),
    "thrill": ("Thrillers", {"wl": "Wins and losses", "gswl": "At the Slams", "bigheart": "Big Heart", "crystalheart": "Crystal Heart"}, False),
}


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
    """The players with their colours: a list with remove buttons, and the short strip that stays on top on phones."""
    known, found = names(chosen(slots)), chosen(slots)
    taken = [(n, i) for n, i in enumerate(slots or []) if i in known]
    rows = [html.Li([dot(n), ui.flag(found[i]["ioc"]), html.Span(known[i], className="st-name"),
                     html.Button("×", id={"type": "st-drop", "slot": n}, title=f"Remove {known[i]}", **{"aria-label": f"Remove {known[i]}"})]) for n, i in taken]
    return rows or [html.Li("Nobody yet. Add a player below.", className="st-nobody")], [html.Span([dot(n), known[i]]) for n, i in taken]


@callback(Output(SLOTS, "data"), Output(PICK, "value"), Input(PICK, "value"), Input({"type": "st-drop", "slot": ALL}, "n_clicks"), State(SLOTS, "data"), prevent_initial_call=True)
def change(added, _, slots):
    slots = [*(slots or []), *[None] * theme.MAX_PLAYERS][:theme.MAX_PLAYERS]
    if isinstance(ctx.triggered_id, dict) and ctx.triggered_id.get("type") == "st-drop":
        if not ctx.triggered[0]["value"]:       # the button was only drawn, not pressed
            raise dash.exceptions.PreventUpdate
        slots[ctx.triggered_id["slot"]] = None
        return slots, dash.no_update
    if not added:
        raise dash.exceptions.PreventUpdate
    if added not in slots and None in slots and queries.player(added):
        slots[slots.index(None)] = added
    return slots, None


@callback(Output("st-list", "children"), Output("st-strip", "children"), Output(PICK, "disabled"), Output(PICK, "placeholder"), Input(SLOTS, "data"))
def show_lineup(slots):
    full = len(chosen(slots)) >= theme.MAX_PLAYERS
    return *lineup(slots), full, "Eight is the most" if full else "Add a player"


# ---- the page ----

def switch(id, options, value, **kw):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value, inline=True, className="switch", **kw)


def section(key, first=None):
    """One card with its tabs. `first` is the tab to start with, if not the first one."""
    title, modes, wide = CARDS[key]
    head = [html.H2(title, id=f"st-{key}-title")]
    if modes:
        head.append(html.Div([html.Span("Matches in the window", className="label") if key == "form" else None,
                              switch(f"st-{key}", modes, first or next(iter(modes))),
                              dcc.Checklist(id="st-finals", options=[{"label": "Finals only", "value": "F"}], value=[], className="st-finals") if key == "win" else None], className="st-modes"))
    body = [html.Div(id=f"st-{key}-table")] if key in ("versus", "averages") else [
        html.Div(id=f"n-{key}", className="st-about"),
        dcc.Graph(id=f"g-{key}", figure=theme.empty("Loading…", height=430), config=GRAPH, className="st-graph", style={"height": "430px"}), html.Div(id=f"t-{key}")]
    return html.Section([html.Div(head, className="st-head"), *body], className="card st-card" + (" wide" if wide else ""), id=f"at-{key}")


def valid(day):
    try:
        return dt.date.fromisoformat(day).isoformat() if day else None
    except ValueError:
        return None


def layout(players=None, surface=None, level=None, start=None, end=None, **_):
    slots = [p if p and queries.player(p) else None for p in (players or "").split(",")][:theme.MAX_PLAYERS]
    slots = slots if any(slots) else DEFAULT
    listed, strip = lineup(slots)
    many = len(chosen(slots)) > 4
    return html.Div([
        ui.heading("Stats Visualization", "Compare up to eight players, men or women, over their careers or any dates.", at="/stats"),
        dcc.Store(id=SLOTS, data=slots), dcc.Store(id="st-small"), html.Div(id="st-url", hidden=True),
        html.Div([
            html.Aside([
                html.Section([
                    html.H2("Players"), html.Ul(listed, id="st-list"),
                    ui.player_picker("stats", None, placeholder="Add a player"),
                    dcc.Dropdown(id="st-group", placeholder="Or start from a group", searchable=False, clearable=False, maxHeight=360,
                                 options=[{"label": html.Span([title, html.Span(who, className="hint")], className="st-group"), "value": k} for k, (title, who, _) in GROUPS.items()]),
                ], className="st-players"),
                html.Details([
                    html.Summary("Dates, surface and level"),
                    html.Div([
                        ui.field("Dates", dcc.DatePickerRange(id="st-dates", clearable=True, display_format="D MMM YYYY", start_date=valid(start), end_date=valid(end), start_date_placeholder_text="Start", end_date_placeholder_text="End")),
                        html.Div([html.Div("Surface", className="label"), switch("st-surface", SURFACES, surface if surface in SURFACES else "")], className="field"),
                        html.Div([html.Div("Level", className="label"), switch("st-level", LEVELS, level if level in LEVELS else "tour")], className="field"),
                    ], className="st-fields"),
                ], className="st-filters", open=True),
                html.Nav([html.A(t.replace("percentage", "%") if k == "form" else t, href=f"#at-{k}") for k, (t, *_) in CARDS.items()], className="st-index", **{"aria-label": "Charts on this page"}),
            ], className="card st-side", id="st-side"),
            html.Div([html.Div(strip, id="st-strip"), html.A("Change", href="#st-side")], className="st-strip"),
            html.Div([html.Section([html.H2("Scoreboard"), html.Div(id="st-board")], className="card wide st-card"), *[section(k, {"form": "100" if many else "50"}.get(k)) for k in CARDS]], className="st-main"),
        ], className="st-page", id="st-page", **{"data-small": "st-small"}),
    ], className="stack")


# Is the screen small? Also marks cards as seen, so that bars grow when they come into view, shows the place in the index, and goes to the card named in the address.
clientside_callback(
    """() => {
        const page = document.getElementById('st-page');
        const links = new Map([...page.querySelectorAll('.st-index a')].map(a => [a.hash.slice(1), a]));
        page.classList.add('watched');
        const seen = new IntersectionObserver(list => list.forEach(x => { if (x.isIntersecting) { x.target.classList.add('seen'); seen.unobserve(x.target); } }), { rootMargin: '0px 0px -18% 0px' });
        const here = new IntersectionObserver(list => list.forEach(x => { const a = links.get(x.target.id); if (a) x.isIntersecting ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'); }), { rootMargin: '-30% 0px -69% 0px' });
        page.querySelectorAll('.st-card').forEach(c => { seen.observe(c); here.observe(c); });
        if (TV.small()) page.querySelector('.st-filters').open = false;
        const at = location.hash && document.getElementById(location.hash.slice(1));
        if (at) {       // the cards above it still grow while their charts arrive: stay with it until the visitor takes over
            const go = new ResizeObserver(() => at.scrollIntoView()), stop = () => go.disconnect(); go.observe(page); setTimeout(stop, 5000);
            for (const by of ['wheel', 'pointerdown', 'keydown']) addEventListener(by, stop, { once: true });
        }
        // Moving win percentage: the player whose name or line is pointed at comes forward. A click keeps him or her there.
        const card = document.getElementById('at-form'); let kept = null, over = null;
        const lead = name => {
            const plot = card.querySelector('.js-plotly-plot'), data = plot && plot.data || []; if (!data.some(t => t.name === name)) name = null;
            data.forEach(t => plot.querySelectorAll('.scatterlayer .trace' + t.uid).forEach(g => { g.classList.toggle('back', !!name && t.name !== name); g.classList.toggle('front', t.name === name); }));
            card.querySelectorAll('[data-name]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.name === kept)));
        };
        const keep = name => { kept = name === kept ? null : name; lead(kept); };
        const near = (e, plot) => { const p = e.points.map(p => [Math.abs(p.y - e.yvals[0]) * (plot.clientHeight - 66), p.data.name]).sort((a, b) => a[0] - b[0])[0]; return p && p[0] < 20 ? p[1] : null; };
        const key = e => e.target.closest('[data-name]');
        for (const on of ['pointerover', 'focusin']) card.addEventListener(on, e => {
            const plot = card.querySelector('.js-plotly-plot'), b = key(e);
            if (plot && plot.on && !plot.armed) {
                plot.armed = true;
                plot.on('plotly_hover', e => { over = near(e, plot); lead(over || kept); }); plot.on('plotly_unhover', () => lead(kept)); plot.on('plotly_afterplot', () => lead(kept));
                plot.on('plotly_click', () => keep(over));
            }
            if (b) lead(b.dataset.name);
        });
        for (const off of ['pointerout', 'focusout']) card.addEventListener(off, e => { if (key(e)) lead(kept); });
        card.addEventListener('click', e => { const b = key(e); if (b) keep(b.dataset.name); });
        return TV.small();
    }""", Output("st-small", "data"), Input("st-page", "id"))
# A group takes the place of the whole list. That is a step of its own in the browser's history, so the back button brings the old list back.
clientside_callback(
    "group => { if (!group) return [dash_clientside.no_update, dash_clientside.no_update]; document.getElementById('st-page').step = true; return [" + json.dumps({k: ids for k, (*_, ids) in GROUPS.items()}) + "[group], null]; }",
    Output(SLOTS, "data", allow_duplicate=True), Output("st-group", "value"), Input("st-group", "value"), prevent_initial_call=True)

# The address follows the choices, so the page can be shared or reloaded.
clientside_callback(
    """(slots, surface, level, start, end) => {
        const q = new URLSearchParams(), ids = (slots || []).map(x => x || '').join(',').replace(/,+$/, '');
        if (ids) q.set('players', ids);
        if (surface) q.set('surface', surface);
        if (level && level !== 'tour') q.set('level', level);
        if (start) q.set('start', start);
        if (end) q.set('end', end);
        const page = document.getElementById('st-page');
        if (location.pathname === '/stats') TV.note('/stats' + (String(q) ? '?' + String(q).replaceAll('%2C', ',') : '') + location.hash, page && page.step);
        if (page) page.step = false;
        return '';
    }""", Output("st-url", "children"), Input(SLOTS, "data"), Input("st-surface", "value"), Input("st-level", "value"), Input("st-dates", "start_date"), Input("st-dates", "end_date"), prevent_initial_call=True)


# ---- charts ----

BASE = [Input(SLOTS, "data"), Input("st-dates", "start_date"), Input("st-dates", "end_date"), Input("st-surface", "value"), Input("st-level", "value")]


@queries.cached(keep=8)
def rows(ids, start, end, surface, level):
    """{name: match rows, oldest first} in the chosen order."""
    return {n: queries.records(i, surface=surface or None, start=start, end=end, level=level).iloc[::-1] for i, n in names([i for i in ids or [] if i][:theme.MAX_PLAYERS]).items()}


def about(info, slots, cover, lead):
    """What the chart measures, and one number per player beside their colour. With `cover` also the matches behind that number. With `lead` a name can be pressed."""
    slot = {c: n + 1 for n, c in enumerate(theme.SERIES)}
    tints = colors(slots)
    behind = {n: f"{known:,} matches, {when}" for n, (known, _, when, few) in cover.items() if known and (few or len(tints) <= 4)}
    key = [(html.Button if lead else html.Span)([html.I(style={"background": f"var(--s{slot[tints[n]]})"}), n, html.B(v), html.Small(behind[n]) if n in behind else None], **({"data-name": n, "aria-pressed": "false"} if lead else {}))
           for n, v in info["key"].items() if n in tints]
    return [html.P(info["note"], className="note top"), html.Div(key, className="tv-key") if key else None]


def numbers(info):
    who = {str(i): n for i, n in enumerate(info["table"])}
    return ui.table_view({"_": ""} | who, [{"_": c} | {i: info["table"][n][k] for i, n in who.items()} for k, c in enumerate(info["cats"])], numeric=set(who)) if info["cats"] else None


def chart(key, draw, *more):
    """Register one chart: it redraws when the players, a filter or its own tab change."""
    @callback(Output(f"g-{key}", "figure"), Output(f"g-{key}", "style"), Output(f"n-{key}", "children"), Output(f"t-{key}", "children"), *BASE, Input("st-small", "data"), Input(f"st-{key}", "value"), *more)
    @queries.cached(keep=12)        # with many players one answer is about 250 KB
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
chart("serve", compare.distribution)
chart("points", compare.distribution)
chart("breaks", compare.break_points)
chart("thrill", compare.thrill)


@callback(Output("st-finals", "options"), Input("st-win", "value"))
def finals(by):
    return [{"label": "Finals only", "value": "F", "disabled": by == "round"}]


def best(values, higher=True):
    """The leading value, or None when there is nothing to compare."""
    known = [v for v in values if v is not None and v == v]
    return (max if higher else min)(known) if len(known) > 1 and len(set(known)) > 1 else None


def scoreboard(who, frames, tints):
    """One row per player, like the board on court. The best number of each column stands out."""
    lines, old = [], {n: compare.before_1000(f) for n, f in frames.items()}
    for i, n in who.items():
        f = frames[n]
        played = f[f.status != "W/O"]
        won = f[f.won & (f["round"] == "F") & f.tier.isin(compare.TITLES)]
        lines.append((i, n, [(100 * played.won.mean() if len(played) else None, "{:.1f}%"), (len(won), "{:,}"), (int((won.tier == "G").sum()), "{:,}"), (None if old[n] == "all" else int((won.tier == "M").sum()), "{:,}"),
                             (int((played.won & (played.opp_rank <= 10)).sum()), "{:,}")], ui.record(played.won.sum(), (~played.won).sum())))
    top = [best([v[k][0] for _, _, v, _ in lines]) for k in range(5)]
    slot = {c: n for n, c in enumerate(theme.SERIES)}
    head = html.Tr([html.Th("Player", scope="col"), *[html.Th(t, scope="col") for t in ("Won and lost", "Won", "Titles", "Slams", "1000 events" + (f" since {compare.FIRST_1000}" if any(old.values()) else ""), "Top 10 wins")]])
    body = [html.Tr([html.Th(html.Div([dot(slot[tints[n]]), ui.flag(queries.player(i)["ioc"]), ui.player_link(i, n)], className="st-who"), scope="row"), html.Td(record),
                     *[html.Td("–" if v is None else form.format(v), className="lead" if v is not None and v == top[k] else None) for k, (v, form) in enumerate(values)]]) for i, n, values, record in lines]
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)], className="st-board"), className="scroll", tabIndex=0)


def versus(who, frames):
    """Wins of the player in the row over the player in the column. The stronger the tint, the clearer the lead."""
    head = html.Tr([html.Td(), *[html.Th(n, scope="col") for n in who.values()], html.Th("All", scope="col")])
    body = []
    for i, n in who.items():
        f = frames[n][frames[n].status != "W/O"]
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
            cells.append(html.Td(dcc.Link(f"{w}–{lost}", href=ui.url("/h2h", a=i, b=j), title=f"{n} against {m}: every match"), style=tint))
        body.append(html.Tr([html.Th(n, scope="row"), *cells, html.Td(f"{both[0]}–{both[1]}" if sum(both) else "–", className="sum")]))
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)], className="st-versus" + (" many" if len(who) > 5 else "")), className="scroll", tabIndex=0)


def opponents(i, f):
    """For one player alone: the rivals met most often."""
    met = f[f.status != "W/O"].groupby("opp_id").agg(name=("opp_name", "first"), won=("won", "sum"), played=("won", "size")).sort_values(["played", "won"], ascending=False, kind="stable").head(11)
    lines = [{"name": ui.player_link(j, r.name), "played": r.played, "record": dcc.Link(ui.record(r.won, r.played - r.won), href=ui.url("/h2h", a=i, b=j)), "won": ui.pct(100 * r.won / r.played)}
             for j, r in zip(met.index, met.itertuples(index=False), strict=True)]
    return [html.P("The opponents met most often. Add a player to set two against each other.", className="note top"), ui.table({"name": "Opponent", "played": "Matches", "record": "Won and lost", "won": "Won"}, lines, numeric=("played", "record", "won"))]


@callback(Output("st-board", "children"), Output("st-versus-title", "children"), Output("st-versus-table", "children"), Output("st-averages-table", "children"), *BASE)
@queries.cached(keep=12)
def together(slots, *rest):
    frames, who = rows(slots, *rest), names(chosen(slots))
    if not frames:
        ask = html.P("Choose at least one player.", className="note top")
        return ask, CARDS["versus"][0], ask, ask
    alone = len(frames) == 1
    grid = opponents(*who, *frames.values()) if alone else [html.P("Wins and losses of the player on the left against the player above. Open a result to see the matches.", className="note top"), versus(who, frames)]
    totals, cover = {n: metrics.total_rates(f) for n, f in frames.items()}, compare.coverage(frames)
    body = [{"_": "Matches with statistics"} | {n: f"{known:,}" for n, (known, *_) in cover.items()}, {"_": "Share of all matches"} | {n: ui.pct(100 * known / total, 0) if total else "–" for n, (known, total, *_) in cover.items()},
            {"_": "Years"} | {n: when or "–" for n, (_, _, when, _) in cover.items()}]
    for k, (label, _, high) in metrics.RATES.items():
        lead = best([round(t[k], 4) for n, t in totals.items() if not cover[n][3]], high)
        if any(t[k] == t[k] for t in totals.values()):
            cell = {n: "–" if t[k] != t[k] else f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k]) for n, t in totals.items()}
            body.append({"_": label} | {n: html.B(v) if lead is not None and round(totals[n][k], 4) == lead and not cover[n][3] else v for n, v in cell.items()})
    rates = [html.P("All points added up over the selected matches." + ("" if alone else " The best of each row is bold.") + compare.few(cover, frames, "Not counted among the best where"), className="note top"),
             html.Div(ui.table({"_": ""} | {n: ui.player_link(i, [html.Span(n, className="long"), html.Span(s, className="short")]) for (i, n), s in zip(who.items(), short_names(list(who.values())), strict=True)}, body, numeric=tuple(frames)),
                      className="st-averages" + (" many" if len(who) > 5 else " some" if len(who) > 3 else "")),
             html.P("Dominance ratio: share of return points won divided by share of service points lost. Above 1 usually wins.", className="note")]
    return scoreboard(who, frames, colors(slots)), "Main rivals" if alone else CARDS["versus"][0], grid, rates
