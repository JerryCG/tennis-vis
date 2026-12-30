import datetime as dt

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import metrics, queries, ui

dash.register_page(__name__, name="Records Search", title="Records Search: any match of any player | 果子狸のTennisVis")
PAGE = 50
SHORT = 20      # so many of them on a phone at first
START = "M104925"
ROUNDS = {"F": "Final", "SF": "Semifinal", "QF": "Quarterfinal", "R16": "Round of 16", "R32": "Round of 32", "R64": "Round of 64", "R128": "Round of 128", "RR": "Round robin", "BR": "Third place"}
SURFACES = ["Hard", "Clay", "Grass", "Carpet"]
EVENTS = {**queries.EVENT_GROUPS, **{s: s for s in queries.SLAMS}}
OPPONENTS = [(k, {"Big2": "Big 2 (Djokovic, Nadal)", "Big3": "Big 3 (with Federer)", "Big4": "Big 4 (with Murray)"}[k]) for k in queries.GROUPS] + [(k, f"Top {n} opponents") for k, n in queries.TOPS.items()]
RESULTS = {"Win": "Won", "Lose": "Lost", "Tie-break Win": "Won a deciding tie-break", "Tie-break Lose": "Lost a deciding tie-break"}
STREAKS = {"Longest Wins": "Winning", "Longest Losses": "Losing"}
LEVELS = {"tour": "Tour level", "pro": "All professional levels", "all": "All, with exhibitions"}
COLUMNS = {"lite": "Results", "all": "Statistics"}
LITE = {"day": "Date", "event": "Tournament", "surface": "Surface", "round": "Round", "rank": "Own rank", "wl": "", "opp": "Opponent", "opp_rank": "Rank", "score": "Score", "time": "Time"}
FULL = {k: v for k, v in LITE.items() if k not in ("rank", "opp_rank", "time")} | {k: v[1] for k, v in metrics.RATES.items()}
WORDS = {"ace_pct": "Aces", "df_pct": "Double faults", "first_in_pct": "1st in", "first_won_pct": "1st won", "second_won_pct": "2nd won", "dominance": "Dominance", "points_won_pct": "All points",
         "return_won_pct": "Return won", "bp_saved_pct": "BP saved", "bp_won_pct": "BP won"}       # beside the numbers on phones, where the table has no head
NUMBERS = ("opp_rank", "rank", "time", *metrics.RATES)
EXAMPLES = [
    ("Djokovic v Nadal at Roland Garros", {"player": "M104925", "opponent": "M104745", "event": "Roland Garros"}),
    ("Longest winning streak of Serena Williams", {"player": "W200033", "streak": "Longest Wins"}),
    ("Federer in Wimbledon finals", {"player": "M103819", "event": "Wimbledon", "round": "F"}),
    ("Nadal on clay against the Top 10", {"player": "M104745", "opponent": "Top10", "surface": "Clay"}),
    ("Graf in Grand Slam finals", {"player": "W200414", "event": "GS", "round": "F"}),
]


# ---- the filters ----

def form(player, opponent, surface, event, round_, result, streak, start, end, level):
    """The player first, then the filters people use most. Those with the class "rest" wait behind the button, on phones also those with "mid"."""
    named = EVENTS | ({event: event} if event and event not in EVENTS else {})
    return [
        ui.field("Player", ui.player_picker("rec", player), "rec-player"),
        ui.field("Opponent", ui.player_picker("rec-opp", opponent, placeholder="All opponents", extra=OPPONENTS), "rec-opp"),
        ui.field("Tournament", dcc.Dropdown(id="rec-event", options=[{"label": v, "value": k} for k, v in named.items()], value=event, placeholder="All tournaments", maxHeight=400), "mid"),
        ui.field("Surface", ui.choice("rec-surface", SURFACES, surface, "All surfaces"), "mid"),
        ui.field("Round", ui.choice("rec-round", ROUNDS, round_, "All rounds", maxHeight=400), "mid"),
        html.Button("More filters", className="plain rec-more", type="button", **{"aria-expanded": "false", "aria-controls": "rec-form"}),
        ui.field("Result", ui.choice("rec-result", RESULTS, result, "All results", disabled=bool(streak)), "rest"),
        ui.field("Longest streak", ui.choice("rec-streak", STREAKS, streak, "None"), "rest"),
        ui.field("Level", ui.choice("rec-level", LEVELS, level, clearable=False), "rest rec-level"),
        ui.field("Dates", dcc.DatePickerRange(id="rec-dates", start_date=start, end_date=end, clearable=True, display_format="D MMM YYYY", start_date_placeholder_text="From", end_date_placeholder_text="To"), "rest rec-dates"),
    ]


def chips(player, opponent, surface, event, round_, result, streak, start, end, level):
    """What is set, where its control is out of sight: a touch removes it. With only a player, some searches to try."""
    if not any((opponent, surface, event, round_, result, streak, start, end)) and level == "tour":
        return [html.Div([html.Span("Try"), *[html.Button(label, id={"type": "rec-example", "i": i}, type="button") for i, (label, _) in enumerate(EXAMPLES)]], className="try")]
    year = whole_year(start, end)
    said = [("event", EVENTS.get(event, event), "mid"), ("surface", surface, "mid"), ("round", ROUNDS.get(round_), "mid"), ("result", RESULTS.get(result), ""), ("streak", f"{STREAKS[streak]} streak" if streak in STREAKS else None, ""),
            ("dates", str(year) if year else f"{ui.day(start) or 'Start'} to {ui.day(end) or 'today'}" if start or end else None, ""), ("level", {"pro": "All professional levels", "all": "All levels"}.get(level), "")]
    return [*[html.Button([text, html.Span("×")], id={"type": "rec-clear", "name": name}, className=f"rec-chip {size}".strip(), type="button", **{"aria-label": f"Remove the filter {text}"}) for name, text, size in said if text],
            html.Button("Reset filters", id={"type": "rec-clear", "name": "all"}, className="rec-example", type="button")]


def valid(day):
    try:
        return dt.date.fromisoformat(str(day)[:10]).isoformat() if day else None
    except ValueError:
        return None


def layout(player=None, opponent=None, event=None, surface=None, round=None, result=None, start=None, end=None, level="tour", streak=None, page=None, columns=None, **_):
    player = player if queries.player(player) else START
    opponent = opponent if opponent in queries.GROUPS or opponent in queries.TOPS or queries.player(opponent) else None
    streak = streak if streak in STREAKS else None
    chosen = (player, opponent, surface if surface in SURFACES else None, event, round if round in ROUNDS else None, result if result in RESULTS and not streak else None,
              streak, valid(start), valid(end), level if level in LEVELS else "tour")
    return html.Div([
        ui.heading("Records Search", ["Every match of one player, filtered any way you like. For who has the most, see the ", dcc.Link("Leaderboard", href=ui.url("/leaderboard", tour=player[0]), id="rec-most"), "."], "/records"),
        html.Div([html.Div(form(*chosen), id="rec-form", className="rec-form", role="group", **{"aria-label": "Filters", "data-open": "false"}), html.Div(chips(*chosen), id="rec-set", className="rec-set")]),
        html.Section(id="rec-summary", className="card rec-summary"),
        html.Section([
            html.Div([html.H2("Matches"), html.Span(id="rec-where", role="status"), html.Div([
                dcc.RadioItems(id="rec-columns", options=[{"label": v, "value": k} for k, v in COLUMNS.items()], value=columns if columns in COLUMNS else "lite", inline=True, className="switch"),
                html.Button("Copy link", className="rec-quiet rec-copy", type="button", title="Copy the address of this search"), html.Button("Download CSV", id="rec-csv", className="rec-quiet", type="button", n_clicks=0),
                html.Div(id="rec-top", className="rec-pager")], className="rec-tools")], className="rec-head"),
            dcc.Store(id="rec-page", data=max(0, int(page) - 1) if str(page).isdecimal() else 0), dcc.Store(id="rec-url"), dcc.Download(id="rec-file"), html.Div(id="rec-table"),
            html.Div(id="rec-foot", className="rec-pager"),
            html.P("Scores are written from the winner's side. “From” and a date is the first day of the tournament, because the day of most matches is not known. The filter for dates and the years use it too. Walkovers are listed but not counted.", className="note"),
        ], className="card rec-list"),
        html.Div(id="rec-onward"),
    ], className="stack")


@callback(Output("rec-event", "options"), Input(ui.pick("rec"), "value"))
@queries.cached(keep=4)
def events(pid):
    names = queries.career(pid).query("tier in ['G','F','M','O','500','250','T','D']").event.value_counts() if pid else {}
    return [{"label": v, "value": k} for k, v in EVENTS.items()] + [{"label": n, "value": n} for n in sorted(names.index if len(names) else []) if n not in EVENTS and n]


FILTERS = [State(ui.pick("rec"), "value"), State(ui.pick("rec-opp"), "value"), State("rec-surface", "value"), State("rec-event", "value"), State("rec-round", "value"),
           State("rec-result", "value"), State("rec-streak", "value"), State("rec-dates", "start_date"), State("rec-dates", "end_date"), State("rec-level", "value")]
WATCHED = [Input(s.component_id, s.component_property) for s in FILTERS]
AFTER = ("surface", "event", "round", "result", "streak", "start", "end", "level")       # the filters after the two players


@callback([Output(p.component_id, prop, allow_duplicate=True) for p in FILTERS[:2] for prop in ("value", "options")] + [Output(f.component_id, f.component_property) for f in FILTERS[2:]],
          Input({"type": "rec-example", "i": ALL}, "n_clicks"), Input({"type": "rec-clear", "name": ALL}, "n_clicks"), FILTERS[0], prevent_initial_call=True)
def fill(_examples, _clear, player):
    """An example, one filter less, or only the player."""
    by = dash.ctx.triggered_id
    if not by or not dash.ctx.triggered[0]["value"]:
        raise dash.exceptions.PreventUpdate
    name = by.get("name")
    if name and name != "all":
        new = {"start": None, "end": None} if name == "dates" else {"level": "all"} if name == "lower" else {name: "tour" if name == "level" else None}
        return [dash.no_update] * 4 + [new.get(k, dash.no_update) for k in AFTER]
    new = EXAMPLES[by["i"]][1] if "i" in by else {"player": player or START}

    def picker(name, value, **kw):
        return [value, ui.player_picker(name, value, **kw).options]
    who = [dash.no_update, dash.no_update] if new["player"] == player else picker("rec", new["player"])
    return [*who, *picker("rec-opp", new.get("opponent"), extra=OPPONENTS), *(new.get(k) for k in AFTER[:-1]), "tour"]


@callback(Output("rec-page", "data"), Input({"type": "rec-turn", "at": ALL, "by": ALL}, "n_clicks"), *WATCHED, State("rec-page", "data"), prevent_initial_call=True)
def turn(_clicks, *rest):
    by = dash.ctx.triggered_id
    if not isinstance(by, dict) or by.get("type") != "rec-turn":
        return 0
    if not dash.ctx.triggered[0]["value"]:      # the button was only drawn, not pressed
        raise dash.exceptions.PreventUpdate
    return max(0, (rest[-1] or 0) + by["by"])


# ---- the answer ----

def show(value, key):
    if value is None or value != value:
        return ""
    return f"{value:.2f}" if key == "dominance" else f"{value:.1f}" if key in metrics.RATES else f"{int(value)}"


def clock(minutes):
    return f"{int(minutes) // 60}:{int(minutes) % 60:02d}" if minutes == minutes and minutes else ""


def whole_year(start, end):
    """The year, when the dates are exactly one."""
    return int(str(start)[:4]) if start and end and str(start)[5:10] == "01-01" and str(end)[:10] == f"{str(start)[:4]}-12-31" else None


def about(pid, opponent, surface, event, round_, start, end, level):
    """The filters in words, with links on the opponent and the tournament. The level is named if it is not the usual one, or if these two also met elsewhere:
    their Head to Head can then have another score."""
    parts, known = [], queries.player(opponent)
    if opponent:
        parts += [" against ", ui.player_link(opponent, known["name"]) if known else {"Big2": "Djokovic and Nadal", "Big3": "the Big 3", "Big4": "the Big 4"}.get(opponent) or f"the Top {queries.TOPS[opponent]}"]
    if round_:
        parts.append(" " + ({"F": "in finals", "SF": "in semifinals", "QF": "in quarterfinals", "RR": "in round robin", "BR": "for third place"}.get(round_) or f"in the {ROUNDS.get(round_, round_).lower()}"))
    if event in queries.EVENT_GROUPS:
        parts.append(" " + {"GS": "at Grand Slams", "1000": "at 1000 events", "Finals": "at the Tour Finals", "Olympics": "at the Olympics", "500": "at 500 events", "250": "at 250 events", "Team": "in team events"}[event])
    elif event:
        parts += [" at the " if event in ("US Open", "Australian Open") else " at ", dcc.Link(event, href=ui.url("/tournaments", tour=pid[0], name=event)) if queries.editions(pid[0], event) else event]
    if surface:
        parts.append(" on hard court" if surface == "Hard" else f" on {surface.lower()}")
    if year := whole_year(start, end):
        parts.append(f" in {year}")
    elif start or end:
        one = event and start and end and str(start)[:4] == str(end)[:4] and (ui.as_date(end) - ui.as_date(start)).days < 21       # one tournament
        season = {*queries.records(pid, event=event, start=start, end=end, level="all").season} if one else ()      # some editions began in December of the year before
        parts.append(" " + (f"in {season.pop() if len(season) == 1 else str(start)[:4]}" if one else f"at the event of {ui.day(start)}" if start and str(start)[:10] == str(end)[:10] else f"from {ui.day(start)} to {ui.day(end)}" if start and end else f"since {ui.day(start)}" if start else f"until {ui.day(end)}"))
    met = queries.records(pid, opponent, level="all") if known and level == "tour" else None
    lower = met is not None and not met[met.status != "W/O"].tier.isin(queries.TOUR).all()
    return parts + ([{"tour": ", at tour level", "pro": ", at all professional levels", "all": ", at all levels"}[level]] if level != "tour" or lower else [])


def sentence(won, lost, pid, opponent, surface, event, round_, result, streak, *rest):
    """The answer in one sentence: Rafael Nadal won 24 of 40 matches against Roger Federer."""
    n, who, where = won + lost, ui.player_link(pid, queries.player(pid)["name"]), about(pid, opponent, surface, event, round_, *rest)
    matches = f"{n:,} match" + ("" if n == 1 else "es")
    if not n:
        return ["No matches of ", who, *where]
    if streak in STREAKS:
        return [f"Longest {STREAKS[streak].lower()} streak of ", who, *where, f": {matches}"]
    if result in RESULTS:
        return [who, f" {'won' if won else 'lost'} {matches}", *where, " in a deciding tie-break" if result.startswith("Tie-break") else ""]
    if won and lost:
        return [who, f" won {won:,} of {matches}", *where]
    return [who, " won " if won else " lost ", {1: "the only match", 2: "both matches"}.get(n, f"all {matches}"), *where]


def by_year(f, year=None):
    """Won (up) and lost (down) in every year, as columns that also choose the year. `year` is the one that is chosen."""
    count = f.groupby([f.day.dt.year, "won"]).size().unstack(fill_value=0)
    if len(count) < 2:
        return None
    first, last = int(count.index.min()), int(count.index.max())
    won, lost = ({int(y): int(n) for y, n in count[k].items()} if k in count else {} for k in (True, False))
    up, down, years = max(won.values(), default=0), max(lost.values(), default=0), range(first, last + 1)

    def named(y, room):
        """Is there a place for this year below its column, if `room` names fit? The chosen one always has its name, and those too near to it have none."""
        step = next(s for s in (1, 2, 5, 10) if len(years) / s <= room)
        return y == year or (y - first) % step == 0 and (not year or abs(y - year) * room >= len(years))

    out = []
    for y in years:
        w, x = won.get(y, 0), lost.get(y, 0)
        out.append(html.Button([html.Span([html.B(w or ""), html.I(style={"--n": w})], className="up"), html.Span([html.I(style={"--n": x}), html.B(x or "")], className="down"),
                                html.Span(y, className="year" + ("" if named(y, 16) else " off") + ("" if named(y, 8) else " tight"))],
                               className="rec-year", disabled=not w + x, type="button", **{"data-year": y, "data-won": w, "data-lost": x, "aria-pressed": str(y == year).lower(), "aria-label": f"{y}: {w} won, {x} lost. Only this year"}))
    return html.Div([html.Div(f"Won-lost by year. Choose {year} again to see all years." if year else "Won-lost by year. Choose a year to see only its matches.", className="rec-caption"),
                     html.Div(out, className="rec-years" + (" many" if len(years) > 26 else "") + (" chosen" if year else ""), style={"--up": up, "--down": down})], className="rec-chart")


def nothing(f, pid, *filters):
    """Why there is no answer, and what to do about it."""
    if not f.empty:
        return "Only walkovers fit these filters."
    others = len(queries.career(pid))
    if not others:
        return "This player is known, but no match is in the data."
    if not any(filters[:-1]) and filters[-1] == "tour":       # only the level is left
        return [f"None at tour level. There {'is one' if others == 1 else f'are {others:,}'} at lower levels. ", html.Button("Show all levels", id={"type": "rec-clear", "name": "lower"}, className="plain", type="button")]
    return "No matches fit these filters. Remove one, or reset them all."


def summary(f, chosen):
    pid, opponent, *_, result, streak, start, end, _ = chosen
    real = f[f.status != "W/O"]
    won, lost = int(real.won.sum()), int((~real.won).sum())
    head = html.H2(sentence(won, lost, *chosen))
    if real.empty:
        return [head, html.P(nothing(f, *chosen), className="rec-none")]
    first, last = (f"{r.event} {r.season}" for r in (real.iloc[-1], real.iloc[0]))
    span = [f"From {first} to {last}" if first != last else last if len(real) > 1 else ""]
    if queries.player(opponent):
        span += [" ", dcc.Link("Their Head to Head", href=ui.url("/h2h", a=pid, b=opponent))]
    walk, share = len(f) - len(real), 100 * won / (won + lost)
    small = [("Titles", int(f.title.sum())), ("Tie-breaks", ui.record(real.breakers.sum(), real.opp_breakers.sum())),
             ("Average time", f"{int(real.minutes.mean()) // 60}h {int(real.minutes.mean()) % 60:02d}m" if real.minutes.notna().any() else "–")]
    record = [html.Div([html.Span(ui.record(won, lost), className="rec-big"), html.Span(f"{ui.pct(share)} won")], className="rec-top"),
              html.Div(html.I(style={"width": f"{share:.2f}%"}), className="rec-share", role="img", **{"aria-label": f"{won} won, {lost} lost"})]
    numbers = html.Div([*(record if not result and not streak else []), html.Dl([html.Div([html.Dt(k), html.Dd(v)]) for k, v in small + ([("Walkovers", walk)] if walk else [])], className="rec-small")], className="rec-numbers")
    year = None if streak else whole_year(start, end)
    years = queries.records(*chosen[:7], None, None, chosen[-1]) if year else real       # one chosen year stays among the others
    return [head, html.P(span, className="rec-span"), html.Div([numbers, by_year(years[years.status != "W/O"], year)], className="rec-answer")]


def table(part, columns):
    """The matches. On phones each one is a small block instead of a row, so every cell has a name for the style, and a number says what it is."""
    heads = FULL if columns == "all" else LITE
    head = [html.Th(html.Abbr(h, title=metrics.RATES[k][0]) if k in metrics.RATES else h, className="num" if k in NUMBERS else None, scope="col") for k, h in heads.items()]
    rows = []
    for i, r in enumerate(part.to_dict("records")):
        cells = {"day": ui.day(r["played"]) or f"from {ui.day(r['start'])}", "surface": r["surface"], "round": r["round"], "score": r["score"], "time": clock(r["minutes"]), "rank": show(r["rank"], ""), "opp_rank": show(r["opp_rank"], ""),
                 "event": dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["player_id"][0], name=r["event"], season=r["season"])) if r["tier"] in queries.TOUR and r["tier"] != "D" else r["event"],
                 "wl": html.Span("Won" if r["won"] else "Lost", className="rec-wl w" if r["won"] else "rec-wl l"), "opp": [ui.flag(r["opp_ioc"]), ui.player_link(r["opp_id"], r["opp_name"])]} | {k: show(r.get(k), k) for k in metrics.RATES}
        rows.append(html.Tr([html.Td(cells[k], className=f"c-{k}" + (" num" if k in NUMBERS else ""), **({"data-label": WORDS[k]} if k in WORDS else {})) for k in heads], className="rest" if i >= SHORT and len(part) > SHORT + 2 else None))
    box = html.Div(html.Table([html.Thead(html.Tr(head)), html.Tbody(rows)], className="data"), className="scroll cut " + ("rec-full" if columns == "all" else "rec-lite"), tabIndex=0 if columns == "all" else None)
    return html.Div([box, html.Button(f"Show {len(part) - SHORT} more", className="plain show-all rec-rest", type="button", **{"aria-expanded": "false"})]) if len(part) > SHORT + 2 else box


def pager(at, page, pages):
    """Newer and older matches, above and below the list."""
    return [html.Button(text, id={"type": "rec-turn", "at": at, "by": by}, className="plain", type="button", disabled=off) for text, by, off in (("Newer", -1, page == 0), ("Older", 1, page + 1 >= pages))] if pages > 1 else None


def onward(pid, opponent):
    ids = [pid, opponent] if queries.player(opponent) else [pid]
    return ui.onward(dcc.Link("Compare their statistics" if len(ids) > 1 else f"Profile of {queries.player(pid)['name']}", href=ui.url("/stats", players=",".join(ids)) if len(ids) > 1 else f"/player/{pid}"),
                     *([dcc.Link("Head to Head", href=ui.url("/h2h", a=pid))] if len(ids) == 1 else []), dcc.Link("Who has the most", href=ui.url("/leaderboard", tour=pid[0])))


@callback(Output("rec-table", "children"), Output("rec-summary", "children"), Output("rec-where", "children"), Output("rec-top", "children"), Output("rec-foot", "children"), Output("rec-set", "children"), Output("rec-onward", "children"),
          Input("rec-page", "data"), Input("rec-columns", "value"), *WATCHED)
def search(page, columns, *chosen):
    empty = html.Div(className="rec-empty")     # hides the whole list (page-records.css)
    if not chosen[0]:
        return empty, html.P("Choose a player to start.", className="rec-none"), "", None, None, chips(*chosen), None
    f = queries.records(*chosen)
    n, pages = len(f), max(1, -(-len(f) // PAGE))
    page = min(page or 0, pages - 1)
    part = f.iloc[page * PAGE:(page + 1) * PAGE]
    if columns == "all":
        part = metrics.with_rates(part)
    listed = table(part, columns) if n else empty
    if n and columns == "all" and part[list(metrics.RATES)].isna().all(axis=None):
        listed = [html.P("These matches have no serve and return statistics. For men they start in 1991. For women they cover part of the matches from 2003, and most from 2007.", className="note top"), listed]
    walk = int((f.status == "W/O").sum())
    where = f"{page * PAGE + 1:,} to {page * PAGE + len(part):,} of {n:,}" if pages > 1 else f"All {n:,}" if n > 1 else ""
    where += (f", {walk} of them {'a walkover' if walk == 1 else 'walkovers'}" if walk else "") + ", newest first" if where else ""
    return listed, summary(f, chosen), where, pager("top", page, pages), pager("foot", page, pages), chips(*chosen), onward(*chosen[:2])


@callback(Output("rec-file", "data"), Input("rec-csv", "n_clicks"), *FILTERS, prevent_initial_call=True)
def download(clicks, *chosen):
    if not clicks or not chosen[0]:
        raise dash.exceptions.PreventUpdate
    f = metrics.with_rates(queries.records(*chosen))
    name = queries.player(chosen[0])["name"]
    keep = ["played", "start", "event", "label", "surface", "round", "won", "opp_name", "rank", "opp_rank", "score", "minutes", *metrics.STAT_COLUMNS, *metrics.RATES, "source"]
    f["source"] = "https://tennis-vis.onrender.com/about#sources"       # whose numbers these are, and what they may be used for
    return dcc.send_data_frame(f[keep].rename(columns={"played": "date", "start": "tournament_start", "opp_name": "opponent"}).to_csv, f"tennisvis {name}.csv", index=False, float_format="%.4g", date_format="%Y-%m-%d")


# The address follows the filters, so a search can be shared, reloaded, and found again with the back button. Another player is a step of its own in the browser's history.
clientside_callback("""(...given) => {
    if (location.pathname !== '/records') return dash_clientside.no_update;
    const names = ['player', 'opponent', 'surface', 'event', 'round', 'result', 'streak', 'start', 'end', 'level', 'columns', 'page'], usual = { level: 'tour', columns: 'lite', page: 0 };
    const q = new URLSearchParams(), before = new URLSearchParams(location.search).get('player') || START;
    names.forEach((n, i) => { const v = given[i]; if (v && v !== usual[n]) q.set(n, n === 'page' ? v + 1 : n === 'start' || n === 'end' ? String(v).slice(0, 10) : v); });
    TV.note('/records?' + q, given[0] && given[0] !== before);
    return dash_clientside.no_update;
}""".replace("START", f"'{START}'"), Output("rec-url", "data"), *WATCHED, Input("rec-columns", "value"), Input("rec-page", "data"), prevent_initial_call=True)
clientside_callback("streak => [!!streak, streak ? null : dash_clientside.no_update]", Output("rec-result", "disabled"), Output("rec-result", "value", allow_duplicate=True), Input("rec-streak", "value"), prevent_initial_call=True)      # a streak is a run among all results
clientside_callback("pid => '/leaderboard?tour=' + (pid || 'M')[0]", Output("rec-most", "href"), Input(ui.pick("rec"), "value"))
clientside_callback("() => { TV.recordsTurned(); return dash_clientside.no_update; }", Output("rec-url", "data", allow_duplicate=True), Input("rec-table", "children"), prevent_initial_call=True)      # assets/page-records.js
