import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import metrics, queries, ui

dash.register_page(__name__, name="Records Search", title="Records Search: any match of any player | TennisVis")
PAGE = 50
ROUNDS = {"F": "Final", "SF": "Semifinal", "QF": "Quarterfinal", "R16": "Round of 16", "R32": "Round of 32", "R64": "Round of 64", "R128": "Round of 128", "RR": "Round robin", "BR": "Third place"}
EVENTS = {**queries.EVENT_GROUPS, **{s: s for s in queries.SLAMS}}
OPPONENTS = [(k, {"Big2": "Big 2 (Djokovic, Nadal)", "Big3": "Big 3 (with Federer)", "Big4": "Big 4 (with Murray)"}[k]) for k in queries.GROUPS] + [(k, f"Top {n} opponents") for k, n in queries.TOPS.items()]
RESULTS = {"Win": "Won", "Lose": "Lost", "Tie-break Win": "Won a deciding tie-break", "Tie-break Lose": "Lost a deciding tie-break"}
STREAKS = {"Longest Wins": "Winning", "Longest Losses": "Losing"}
LITE = {"i": "#", "day": "Date", "event": "Tournament", "surface": "Surface", "round": "Round", "wl": "", "opp": "Opponent", "opp_rank": "Rank", "score": "Score", "time": "Time"}
FULL = LITE | {"rank": "Own rank"} | {k: html.Abbr(v[1], title=v[0]) for k, v in metrics.RATES.items()}
NUMBERS = ("i", "opp_rank", "rank", "time", *metrics.RATES)
EXAMPLES = [
    ("Djokovic v Nadal at Roland Garros", {"player": "M104925", "opponent": "M104745", "event": "Roland Garros"}),
    ("Longest winning streak of Serena Williams", {"player": "W200033", "streak": "Longest Wins"}),
    ("Federer in Wimbledon finals", {"player": "M103819", "event": "Wimbledon", "round": "F"}),
    ("Nadal on clay against the Top 10", {"player": "M104745", "opponent": "Top10", "surface": "Clay"}),
    ("Graf in Grand Slam finals", {"player": "W200414", "event": "GS", "round": "F"}),
]


# ---- the filters ----

def group(title, *fields):
    return html.Div([html.H3(title), html.Div(fields, className="rec-fields")], className="rec-group", role="group", **{"aria-label": title})


def form(player="M104925", opponent=None, event=None, surface=None, round=None, result=None, streak=None, start=None, end=None, level="tour"):
    named = EVENTS | ({event: event} if event and event not in EVENTS else {})
    return [
        group("Players", ui.field("Player", ui.player_picker("rec", player), "wide"), ui.field("Opponent", ui.player_picker("rec-opp", opponent, placeholder="All opponents", extra=OPPONENTS), "wide")),
        group("Tournament", ui.field("Tournament", dcc.Dropdown(id="rec-event", options=[{"label": v, "value": k} for k, v in named.items()], value=event, placeholder="All tournaments", maxHeight=400)),
              ui.field("Level", ui.choice("rec-level", {"tour": "Tour level", "all": "All, with ITF and qualifying"}, level, clearable=False)),
              ui.field("Surface", ui.choice("rec-surface", ["Hard", "Clay", "Grass", "Carpet"], surface, "All surfaces")),
              ui.field("Round", ui.choice("rec-round", ROUNDS, round, "All rounds", maxHeight=400))),
        group("Matches", ui.field("Result", ui.choice("rec-result", RESULTS, result, "All results")), ui.field("Longest streak", ui.choice("rec-streak", STREAKS, streak, "None")),
              ui.field("Dates", dcc.DatePickerRange(id="rec-dates", start_date=start, end_date=end, clearable=True, display_format="D MMM YYYY", start_date_placeholder_text="Start", end_date_placeholder_text="End"), "wide")),
    ]


def layout(player="M104925", opponent=None, event=None, surface=None, round=None, result=None, start=None, end=None, level="tour", streak=None, **_):
    player = player if queries.player(player) else "M104925"
    opponent = opponent if opponent in queries.GROUPS or opponent in queries.TOPS or queries.player(opponent) else None
    chosen = {"player": player, "opponent": opponent, "event": event, "surface": surface, "round": round if round in ROUNDS else None, "result": result if result in RESULTS else None,
              "streak": streak if streak in STREAKS else None, "start": start, "end": end, "level": level if level in ("tour", "all") else "tour"}
    return html.Div([
        ui.heading("Records Search", "Every match of a player, filtered any way you like.", at="/records"),
        html.Div([html.Span("Try"), *[html.Button(label, id={"type": "rec-example", "i": i}, className="rec-example", n_clicks=0) for i, (label, _) in enumerate(EXAMPLES)]], className="rec-examples"),
        html.Section([html.Div(form(**chosen), id="rec-form"), html.Button("Reset filters", id="rec-reset", className="plain", n_clicks=0)], className="card rec-card"),
        html.Section(id="rec-summary", className="card rec-summary"),
        html.Section([
            html.Div([html.Button("Newer", id="rec-prev", className="plain", n_clicks=0), html.Span(id="rec-where", role="status"), html.Button("Older", id="rec-next", className="plain", n_clicks=0),
                      html.Div([dcc.RadioItems(id="rec-columns", options=[{"label": "Main columns", "value": "lite"}, {"label": "All statistics", "value": "all"}], value="lite", inline=True, className="switch"),
                                html.Button("Copy link", id="rec-copy", className="plain", n_clicks=0, title="Copy the address of this search"), html.Button("Download CSV", id="rec-csv", className="plain", n_clicks=0)], className="rec-tools")], className="pager rec-pager"),
            dcc.Store(id="rec-page", data=0), dcc.Store(id="rec-url"), dcc.Download(id="rec-file"), html.Div(id="rec-table"),
            html.P("Scores are written from the winner's side. “From” and a date is the first day of the tournament, because the day of most matches is not known. The filter for dates and the years use it too. Walkovers are listed but not counted.", className="note"),
        ], className="card rec-list"),
    ], className="stack")


@callback(Output("rec-event", "options"), Input(ui.pick("rec"), "value"))
@queries.cached
def events(pid):
    names = queries.career(pid).query("tier in ['G','F','M','O','500','250','T','D']").event.value_counts() if pid else {}
    return [{"label": v, "value": k} for k, v in EVENTS.items()] + [{"label": n, "value": n} for n in sorted(names.index if len(names) else []) if n not in EVENTS and n]


FILTERS = [State(ui.pick("rec"), "value"), State(ui.pick("rec-opp"), "value"), State("rec-surface", "value"), State("rec-event", "value"), State("rec-round", "value"),
           State("rec-result", "value"), State("rec-streak", "value"), State("rec-dates", "start_date"), State("rec-dates", "end_date"), State("rec-level", "value")]
WATCHED = [Input(s.component_id, s.component_property) for s in FILTERS]


@callback([Output(p.component_id, prop, allow_duplicate=True) for p in FILTERS[:2] for prop in ("value", "options")] + [Output(f.component_id, f.component_property) for f in FILTERS[2:]],
          Input({"type": "rec-example", "i": ALL}, "n_clicks"), Input("rec-reset", "n_clicks"), FILTERS[0], prevent_initial_call=True)
def fill(_examples, _reset, player):
    """An example search, or only the player."""
    by = dash.ctx.triggered_id
    if not by or not dash.ctx.triggered[0]["value"]:
        raise dash.exceptions.PreventUpdate
    new = EXAMPLES[by["i"]][1] if isinstance(by, dict) else {"player": player or "M104925"}

    def picker(name, value, **kw):
        return [value, ui.player_picker(name, value, **kw).options]
    who = [dash.no_update, dash.no_update] if new["player"] == player else picker("rec", new["player"])
    return [*who, *picker("rec-opp", new.get("opponent"), extra=OPPONENTS), *(new.get(k) for k in ("surface", "event", "round", "result", "streak", "start", "end")), "tour"]


@callback(Output("rec-page", "data"), Input("rec-prev", "n_clicks"), Input("rec-next", "n_clicks"), *WATCHED, State("rec-page", "data"), prevent_initial_call=True)
def turn(_a, _b, *rest):
    page = rest[-1] or 0
    return max(0, page - 1) if dash.ctx.triggered_id == "rec-prev" else page + 1 if dash.ctx.triggered_id == "rec-next" else 0


# ---- the answer ----

def show(value, key):
    if value is None or value != value:
        return ""
    return f"{value:.2f}" if key == "dominance" else f"{value:.1f}" if key in metrics.RATES else f"{int(value)}"


def clock(minutes):
    return f"{int(minutes) // 60}:{int(minutes) % 60:02d}" if minutes == minutes and minutes else ""


def sentence(pid, opponent, surface, event, round_, result, streak, start, end, level):
    """The search in words."""
    name = queries.player(pid)["name"]
    parts = [f"Longest {STREAKS[streak].lower()} streak of {name}" if streak in STREAKS else name]
    if opponent:
        parts.append({"Big2": "against Djokovic and Nadal", "Big3": "against the Big 3", "Big4": "against the Big 4"}.get(opponent) or (f"against the Top {queries.TOPS[opponent]}" if opponent in queries.TOPS else f"v {(queries.player(opponent) or {'name': 'Unknown'})['name']}"))
    if round_:
        parts.append({"F": "in finals", "SF": "in semifinals", "QF": "in quarterfinals", "RR": "in round robin", "BR": "for third place"}.get(round_) or f"in the {ROUNDS.get(round_, round_).lower()}")
    if event:
        parts.append({"GS": "at Grand Slams", "1000": "at 1000 events", "Finals": "at the Tour Finals", "500": "at 500 events", "250": "at 250 events", "Team": "in team events"}.get(event) or (f"at the {event}" if event in ("Olympics", "US Open", "Australian Open") else f"at {event}"))
    if surface:
        parts.append("on hard court" if surface == "Hard" else f"on {surface.lower()}")
    if result in RESULTS:
        parts.append({"Win": "only wins", "Lose": "only losses", "Tie-break Win": "won in a deciding tie-break", "Tie-break Lose": "lost in a deciding tie-break"}[result])
        parts[-2] += ","
    if start and end and str(start)[5:10] == "01-01" and str(end)[:10] == f"{str(start)[:4]}-12-31":
        parts.append(f"in {str(start)[:4]}")
    elif start or end:
        one = event and start and end and str(start)[:4] == str(end)[:4] and (ui.as_date(end) - ui.as_date(start)).days < 21       # one tournament
        parts.append(f"in {str(start)[:4]}" if one else f"at the event of {ui.day(start)}" if start and str(start)[:10] == str(end)[:10] else f"from {ui.day(start)} to {ui.day(end)}" if start and end else f"since {ui.day(start)}" if start else f"until {ui.day(end)}")
    return " ".join(parts) + (", all levels" if level == "all" else "")


def by_year(f):
    """Won (up) and lost (down) in every year, as columns that also choose the year."""
    count = f.groupby([f.day.dt.year, "won"]).size().unstack(fill_value=0)
    if len(count) < 2:
        return None
    first, last = int(count.index.min()), int(count.index.max())
    won, lost = ({int(y): int(n) for y, n in count[k].items()} if k in count else {} for k in (True, False))
    up, down, years = max(won.values(), default=0), max(lost.values(), default=0), range(first, last + 1)

    def step(room):
        return next(s for s in (1, 2, 5, 10) if len(years) / s <= room)
    wide, narrow = step(20), step(8)
    out = []
    for y in years:
        w, x = won.get(y, 0), lost.get(y, 0)
        out.append(html.Button([html.Span([html.B(w or ""), html.I(style={"--n": w})], className="up"), html.Span([html.I(style={"--n": x}), html.B(x or "")], className="down"),
                                html.Span(y, className="year" + ("" if (y - first) % wide == 0 else " off") + ("" if (y - first) % narrow == 0 else " tight"))],
                               className="rec-year", disabled=not w + x, **{"data-year": y, "data-won": w, "data-lost": x, "aria-label": f"{y}: {w} won, {x} lost. Show only this year"}))
    return html.Div([html.Div("Won and lost by year. Choose a year to see only its matches.", className="rec-caption"),
                     html.Div(out, className="rec-years" + (" many" if len(years) > 26 else ""), style={"--up": up, "--down": down})], className="rec-chart")


def nothing(f, pid, *filters):
    """Why there is no answer, and what to do about it."""
    if not f.empty:
        return "Only walkovers fit these filters."
    name, others = queries.player(pid)["name"], len(queries.career(pid))
    if not others:
        return f"No matches of {name} are in the data."
    if not any(filters[:-1]):       # only the level is left
        return f"{name} has no matches at tour level. To see the {others:,} at lower levels, set Level to “All, with ITF and qualifying”."
    return "No matches fit these filters. Remove one, or reset them all."


def summary(f, chosen):
    real = f[f.status != "W/O"]
    head = html.H2(sentence(*chosen))
    if real.empty:
        return [head, html.P(nothing(f, *chosen), className="rec-none")]
    won, lost = int(real.won.sum()), int((~real.won).sum())
    walk, share = len(f) - len(real), 100 * won / (won + lost)
    small = [("Titles", len(set(f.event_id[f.won & (f["round"] == "F")]) & {t["event_id"] for t in queries.titles_of(chosen[0])})), ("Tie-breaks", ui.record(real.breakers.sum(), real.opp_breakers.sum())),
             ("Average time", f"{int(real.minutes.mean()) // 60}h {int(real.minutes.mean()) % 60:02d}m" if real.minutes.notna().any() else "–")]
    numbers = html.Div([
        html.Div([html.Div([html.Div(f"{len(real):,}", className="rec-big"), html.Div("match" if len(real) == 1 else "matches")]), html.Div([html.Div(ui.record(won, lost), className="rec-big"), html.Div(f"won-lost, {ui.pct(share)} won")])], className="rec-top"),
        html.Div(html.I(style={"width": f"{share:.2f}%"}), className="rec-share", role="img", **{"aria-label": f"{won} won, {lost} lost"}),
        html.Dl([html.Div([html.Dt(k), html.Dd(v)]) for k, v in small + ([("Walkovers", walk)] if walk else [])], className="rec-small"),
    ], className="rec-numbers")
    return [head, html.Div([numbers, by_year(real)], className="rec-answer")]


@callback(Output("rec-table", "children"), Output("rec-summary", "children"), Output("rec-where", "children"), Output("rec-prev", "disabled"), Output("rec-next", "disabled"),
          Input("rec-page", "data"), Input("rec-columns", "value"), *WATCHED)
def search(page, columns, *chosen):
    empty = html.Div(className="rec-empty")     # hides the whole table (page-records.css)
    if not chosen[0]:
        return empty, html.P("Choose a player to start.", className="rec-none"), "", True, True
    f = queries.records(*chosen)
    n = len(f)
    page = min(page or 0, max(0, (n - 1) // PAGE))
    part = f.iloc[page * PAGE:(page + 1) * PAGE]
    if columns == "all":
        part = metrics.with_rates(part)
    rows = []
    for i, r in enumerate(part.to_dict("records"), page * PAGE + 1):
        rows.append({"i": i, "day": ui.day(r["played"]) or f"from {ui.day(r['start'])}", "event": dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["player_id"][0], name=r["event"], season=r["season"])) if r["tier"] in queries.TOUR and r["tier"] != "D" else r["event"],
                     "surface": r["surface"], "round": r["round"], "wl": html.Span("Won" if r["won"] else "Lost", className="rec-wl w" if r["won"] else "rec-wl l"), "opp": html.Span([ui.flag(r["opp_ioc"]), ui.player_link(r["opp_id"], r["opp_name"])]),
                     "opp_rank": show(r["opp_rank"], ""), "rank": show(r["rank"], ""), "score": r["score"], "time": clock(r["minutes"])}
                    | ({k: show(r[k], k) for k in metrics.RATES} if columns == "all" else {}))
    where = f"{page * PAGE + 1:,} to {page * PAGE + len(part):,} of {n:,}, newest first" if n else "No matches"
    table = html.Div(ui.table(FULL if columns == "all" else LITE, rows, numeric=NUMBERS), className="rec-full" if columns == "all" else "rec-lite") if n else empty
    if n and columns == "all" and part[list(metrics.RATES)].isna().all(axis=None):
        table = [html.P("These matches have no serve and return statistics. For men they start in 1991. For women they cover part of the matches from 2003, and most from 2007.", className="note top"), table]
    return table, summary(f, chosen), where, page == 0, (page + 1) * PAGE >= n


@callback(Output("rec-file", "data"), Input("rec-csv", "n_clicks"), *FILTERS, prevent_initial_call=True)
def download(clicks, *chosen):
    if not clicks or not chosen[0]:
        raise dash.exceptions.PreventUpdate
    f = metrics.with_rates(queries.records(*chosen))
    name = queries.player(chosen[0])["name"]
    keep = ["played", "start", "event", "label", "surface", "round", "won", "opp_name", "rank", "opp_rank", "score", "minutes", *metrics.STAT_COLUMNS, *metrics.RATES]
    return dcc.send_data_frame(f[keep].rename(columns={"played": "date", "start": "tournament_start", "opp_name": "opponent"}).to_csv, f"tennisvis {name}.csv", index=False, float_format="%.4g", date_format="%Y-%m-%d")


# The address follows the filters, so a search can be shared, reloaded, and found again with the back button.
clientside_callback("""function (...chosen) {
    const names = ['player', 'opponent', 'surface', 'event', 'round', 'result', 'streak', 'start', 'end', 'level'], q = new URLSearchParams();
    names.forEach((n, i) => { const v = chosen[i]; if (v && !(n === 'level' && v === 'tour')) q.set(n, String(v).slice(0, n === 'start' || n === 'end' ? 10 : 99)); });
    if (location.pathname.endsWith('/records')) history.replaceState(history.state, '', location.pathname + '?' + q);
    if (!window.TV.recYears) {
        window.TV.recYears = true;
        const at = e => e.target.closest && e.target.closest('.rec-year');
        document.addEventListener('pointermove', e => {
            const c = at(e), d = c && c.dataset;
            if (d && e.pointerType === 'mouse') window.TV.tip.show(e, {title: d.year, rows: [['won', d.won, 'var(--won)'], ['lost', d.lost, 'var(--lost)']]}); else if (window.TV.recTip) window.TV.tip.hide();
            window.TV.recTip = !!d;
        });
        document.addEventListener('click', e => {
            const c = at(e); if (!c) return; window.TV.tip.hide();
            window.dash_clientside.set_props('rec-dates', {start_date: c.dataset.year + '-01-01', end_date: c.dataset.year + '-12-31'});
        });
    }
    return window.dash_clientside.no_update;
}""", Output("rec-url", "data"), *WATCHED)

clientside_callback("""clicks => {
    if (!clicks) return window.dash_clientside.no_update;
    navigator.clipboard.writeText(location.href).catch(() => {});
    setTimeout(() => window.dash_clientside.set_props('rec-copy', {children: 'Copy link'}), 1600);
    return 'Copied';
}""", Output("rec-copy", "children"), Input("rec-copy", "n_clicks"), prevent_initial_call=True)

# After turning a page, start at its top. The old height stays until the new rows are there, so nothing jumps.
clientside_callback("""() => {
    const list = document.querySelector('.rec-list'), rows = document.getElementById('rec-table');
    if (list && list.getBoundingClientRect().top < 0) { list.dataset.turned = 1; rows.style.minHeight = rows.offsetHeight + 'px'; }
    return window.dash_clientside.no_update;
}""", Output("rec-url", "data", allow_duplicate=True), Input("rec-prev", "n_clicks"), Input("rec-next", "n_clicks"), prevent_initial_call=True)

clientside_callback("""() => {
    const list = document.querySelector('.rec-list');
    if (list && list.dataset.turned) requestAnimationFrame(() => {
        delete list.dataset.turned; list.scrollIntoView({behavior: 'instant', block: 'start'}); document.getElementById('rec-table').style.minHeight = '';
    });
    return window.dash_clientside.no_update;
}""", Output("rec-url", "data", allow_duplicate=True), Input("rec-table", "children"), prevent_initial_call=True)
