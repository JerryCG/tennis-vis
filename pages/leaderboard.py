import datetime as dt
import json

import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import moving
from tennisvis.config import OFFICIAL_END

dash.register_page(__name__, name="Leaderboard", title="Leaderboard: the best at everything | TennisVis")
FIRST = 1877
SURFACES = ("Hard", "Clay", "Grass", "Carpet")
SLAMS = (("ao", "Australian Open"), ("rg", "Roland Garros"), ("wc", "Wimbledon"), ("us", "US Open"))
# The titles that count apart: the board, its column in queries.title_board, and its name and colour.
TITLES = {"slams": moving.LEVELS["G"], "masters": moving.LEVELS["M"], "tourfinals": moving.LEVELS["F"], "olympics": moving.LEVELS["O"]}
COLUMN = {"tourfinals": "finals"}
# All boards: the group, and for each the name in the list, the heading and the colour.
GROUPS = {
    "Titles": {"slams": ("Grand Slams", "Most Grand Slam titles", 2), "masters": ("1000 events", "Most titles at 1000 events", 3), "tourfinals": ("Tour Finals", "Most Tour Finals titles", 4),
               "olympics": ("Olympics", "Most Olympic titles", 5), "big": ("Big titles", "Most big titles", 1), "titles": ("All titles", "Most titles", 1), "finals": ("Finals played", "Most finals", 3)},
    "Results": {"weeks": ("Weeks at No. 1", "Most weeks at No. 1", 4), "wins": ("Match wins", "Most match wins", 1), "win_pct": ("Win percentage", "Highest win percentage", 4),
                "top10": ("Top 10 wins", "Most wins over Top 10 players", 5), "deciders": ("Deciding sets won", "Highest share of deciding sets won", 6), "breakers": ("Tie-breaks won", "Highest share of tie-breaks won", 8),
                "hours": ("Hours on court", "Most hours on court", 1)},
    "Serve and return": {"aces": ("Aces", "Most aces", 7), "ace_pct": ("Ace rate", "Highest ace rate", 7), "hold": ("Service games held", "Highest share of service games held", 7), "break": ("Return games won", "Highest share of return games won", 6)},
}
BOARDS = {k: v for boards in GROUPS.values() for k, v in boards.items()}
LEVELS = {"GS": "Grand Slams", "1000": "1000 events", "Finals": "Tour Finals", "Olympics": "Olympics", "500": "500 events", "250": "250 events", "Team": "Team events"}
AT = {"GS": "Grand Slams", "1000": "1000 events", "Finals": "the Tour Finals", "Olympics": "the Olympics", "500": "500 events", "250": "250 events", "Team": "team events"}
FIXED = (*TITLES, "big", "weeks")       # these boards have their own level
COUNTED = {"sum(deciders)": "deciding sets", "sum(breakers+opp_breakers)": "tie-breaks", "sum(served)": "matches with statistics"}
SHARES = ("win_pct", "deciders", "breakers", "hold")      # a full bar is 100%
ENOUGH = (300, 200, 100, 50, 20, 10)
LEAST = (500, *ENOUGH)
QUALIFY = 30        # the automatic minimum leaves at least this many players, however many are shown
# The first season with these numbers or titles, for men and women.
SINCE = {"1000": {"M": 1990, "W": 1990}, "Finals": {"M": 1970, "W": 1972}, "Olympics": {"M": 1988, "W": 1920}, "500": {"M": 2009, "W": 2009}, "250": {"M": 2009, "W": 2009}}
STARTS = {"masters": SINCE["1000"], "tourfinals": SINCE["Finals"], "olympics": SINCE["Olympics"], "weeks": {"M": 1973, "W": 1987}, "top10": {"M": 1973, "W": 1987}, "aces": {"M": 1991, "W": 2003}, "ace_pct": {"M": 1991, "W": 2003}, "hold": {"M": 1991, "W": 2015},
          "break": {"M": 1991, "W": 2015}, "hours": {"M": 1991, "W": 2016}}


# ---- the page ----

def spans(now):
    return {f"{FIRST}-{now}": "All years", f"1968-{now}": "Open Era", f"2000-{now}": "Since 2000", f"{now - 9}-{now}": "Last 10 years", f"{now}-{now}": "This season"}


def layout(tour=None, board=None, years=None, surface=None, level=None, least=None, show=None, **_):
    now = dt.date.today().year
    tour, surface = tour if tour in ui.TOUR_NAMES else "M", surface if surface in SURFACES else "All"
    if board == "slam_wins":        # an older name for the wins at one level
        board, level = "wins", "GS"
    board, level = board if board in BOARDS else "slams", level if level in LEVELS else None
    try:
        first, last = sorted(min(max(int(y), FIRST), now) for y in years.split("-"))
    except (AttributeError, ValueError):
        first, last = FIRST, now
    quick, span = spans(now), f"{first}-{last}"
    boards = [{"label": html.Span(name, **({"data-group": group} if k == next(iter(some)) else {})), "value": k} for group, some in GROUPS.items() for k, (name, *_) in some.items()]
    return html.Div([
        ui.heading("Leaderboard", "The leaders of any years, surface and level.", "/leaderboard", ui.tour_switch("lb-tour", tour)),
        html.Div([
            ui.fold("Filters",
                    ui.filters(ui.field("Years", dcc.RadioItems(id="lb-span", options=[{"label": v, "value": k} for k, v in quick.items()] + [{"label": "Other years", "value": "other"}],
                                                                value=span if span in quick else "other", inline=True, className="switch"), "auto"),
                               html.Div(dcc.RangeSlider(id="lb-years", min=FIRST, max=now, step=1, value=[first, last], marks={y: str(y) for y in (FIRST, 1920, 1968, now)},
                                                        tooltip={"placement": "bottom", "always_visible": False}), id="lb-other", className="slider", hidden=span in quick),
                               html.Div(ui.field("Surface", dcc.RadioItems(id="lb-surface", options=["All", *SURFACES], value=surface, inline=True, className="switch"), "auto"), id="lb-surface-box", hidden=board == "weeks"),
                               html.Div(ui.field("Level", ui.choice("lb-level", LEVELS, level, "All levels")), id="lb-level-box", hidden=board in FIXED)),
                    id="lb-filters"),
            ui.fold(html.Span(BOARDS[board][0], id="lb-chosen"), dcc.RadioItems(id="lb-kind", options=boards, value=board, className="switch lb-pick"), id="lb-menu"),
            html.Section([
                html.Div([
                    html.Div([html.H2(id="lb-name"), html.P(id="lb-about", role="status")], className="grow"),
                    html.Div(ui.field("Minimum", ui.choice("lb-least", {"auto": "Automatic"} | {str(n): f"{n}" for n in LEAST}, least if least in map(str, LEAST) else "auto", clearable=False)), id="lb-least-box", hidden=True),
                    ui.field("Top", dcc.RadioItems(id="lb-n", options=[10, 20, 30], value=int(show) if show in ("20", "30") else 10, inline=True, className="switch"), "auto"),
                ], className="lb-head"),
                ui.live("bars", id="lb-any", height=400, label="The chosen leaderboard"),
                html.Button(id="lb-near", className="plain", hidden=True),
                html.P(id="lb-note", className="note"),
            ], className="card lb-board"),
        ], className="lb"),
        html.Div(id="lb-next"),
    ], className="stack")


# The quick choices move the slider, and "Other years" shows it.
clientside_callback(
    "(span, years) => [span !== 'other', span === 'other' ? dash_clientside.no_update : span.split('-').map(Number)]",
    Output("lb-other", "hidden"), Output("lb-years", "value"), Input("lb-span", "value"), State("lb-years", "value"), prevent_initial_call=True)
# The address keeps the choices, so a link or the back button brings them back. Another board is a new step.
clientside_callback(
    """(tour, board, years, surface, level, least, show, min, max) => {
        if (!location.pathname.startsWith('/leaderboard')) return;
        const q = new URLSearchParams(), own = """ + json.dumps(FIXED) + ", rates = " + json.dumps([k for k, v in queries.BOARDS.items() if v[3]]) + """;
        if (tour !== 'M') q.set('tour', tour);
        if (board !== 'slams') q.set('board', board);
        if (years[0] !== min || years[1] !== max) q.set('years', years.join('-'));
        if (surface !== 'All' && board !== 'weeks') q.set('surface', surface);
        if (level && !own.includes(board)) q.set('level', level);
        if (least !== 'auto' && rates.includes(board)) q.set('least', least);
        if (show !== 10) q.set('show', show);
        TV.note(location.pathname + (q.size ? '?' + q : ''), dash_clientside.callback_context.triggered_id === 'lb-kind');
    }""",
    Input("lb-tour", "value"), Input("lb-kind", "value"), Input("lb-years", "value"), Input("lb-surface", "value"), Input("lb-level", "value"), Input("lb-least", "value"), Input("lb-n", "value"),
    State("lb-years", "min"), State("lb-years", "max"), prevent_initial_call=True)
# On phones the list of boards is behind a button with the name of the board. A choice closes it.
clientside_callback(
    """board => {
        const list = document.getElementById('lb-menu'); list.dataset.open = 'false'; list.querySelector('.fold-button').setAttribute('aria-expanded', 'false');
        return (""" + json.dumps({k: v[0] for k, v in BOARDS.items()}) + """)[board];
    }""",
    Output("lb-chosen", "children"), Input("lb-kind", "value"), prevent_initial_call=True)
# Where nothing matches, a button takes away the choice that is too narrow.
clientside_callback(
    """(clicks, what, spans) => {
        const set = dash_clientside.set_props;
        if (what === 'least') set('lb-least', { value: 'auto' });
        else if (what === 'years') set('lb-span', { value: spans[0].value });
        else { set('lb-surface', { value: 'All' }); set('lb-level', { value: null }); }
        return dash_clientside.no_update;
    }""", Output("lb-near", "data-done"), Input("lb-near", "n_clicks"), State("lb-near", "value"), State("lb-span", "options"), prevent_initial_call=True)


# ---- the numbers ----

def open_era(years):
    """The Open Era button means 22 April 1968 onwards. Any other choice counts whole seasons."""
    return tuple(years) == (1968, dt.date.today().year)


def leaders(kind, tour, years, surface=None, level=None, least="auto"):
    """The best players, and the smallest number of matches that counted: asked for, or set by the tour, years, surface and level alone."""
    base = queries.BOARDS[kind][3]
    first = max(years[0], STARTS.get(kind, {}).get(tour, FIRST))
    for m in (ENOUGH if least == "auto" else (int(least),)) if base else (0,):
        rows = queries.leaders(kind, tour, first, years[1], surface, m, 60, open_era(years), level)
        if len(rows) >= QUALIFY:
            break
    return [r for r in rows if r["value"] or base], m


def title_bars(kind, tour, years, surface, more):
    """Titles at the big events. A Grand Slam champion's titles stand beside the bar, all big titles are the parts of one."""
    keys = {COLUMN.get(k, k): v for k, v in (TITLES.items() if kind == "big" else [(kind, TITLES[kind])])}
    rows = [r | {"n": sum(r[k] for k in keys)} for r in queries.title_board(tour, *years, surface, open_era(years)) if any(r[k] for k in keys)]
    rows.sort(key=lambda r: (-r["n"], -r["slams"], r["name"]))
    if kind == "big":
        more |= {"parts": keys}
    elif kind == "slams":
        more |= {"note": lambda r: " + ".join(str(r[k]) for k, _ in SLAMS), "tip": lambda r: [[name, r[k], f"var(--slam-{k})"] for k, name in SLAMS]}
    return rows, moving.bars(rows, "n", **more)


def week_bars(tour, years, more):
    """Weeks at No. 1. Those from estimated lists stand apart from the official ones."""
    rows = queries.weeks_at_top(tour, *years)
    if any(r["guess"] for r in rows):
        more |= {"parts": {"official": ("Official lists", 4), "guess": ("Estimated", 4)},
                 "text": lambda r: f"{r['official']} + {r['guess']}" if r["official"] and r["guess"] else f"{r['guess']} est." if r["guess"] else str(r["official"])}
    return rows, moving.bars(rows, "n", tip=lambda r: [["official weeks", r["official"]], *([["estimated weeks since Jun 2026", r["guess"]]] if r["guess"] else [])], **more)


def stat_bars(kind, tour, years, surface, level, least, n, more):
    fmt, base = queries.BOARDS[kind][2:]
    rows, m = leaders(kind, tour, years, surface, level, least)
    share, record = fmt.endswith("%"), "won-lost in these matches" if kind in ("hold", "break") else "won-lost in all matches"
    data = moving.bars(rows[:n] if base else rows, digits=1 if share else 0, unit="%" if share else "", top=100 if kind in SHARES else None,
                       note=(lambda r: ui.record(r["wins"], r["losses"])) if kind == "win_pct" else None,
                       tip=lambda r: [[record, ui.record(r["wins"], r["losses"])], ["of them won", ui.pct(100 * r["wins"] / max(1, r["wins"] + r["losses"]))]], **more)
    return rows, data, f"at least {m} {COUNTED.get(base, 'matches')}" if base else None


# ---- the words ----

def period(first, last, known):
    """The chosen years as words. known: the first year with such numbers."""
    now, known = dt.date.today().year, known if known <= last else first
    if open_era((first, last)) and known <= 1968:
        return "Open Era"
    if last == now and first <= known:
        return f"all years since {known}"
    return f"since {first}" if last == now and first < now else str(first) if first == last else f"{max(first, known)} to {last}"


def notes(kind, tour, years, surface, level, guessed=False):
    """What one should know about these numbers. guessed: some of the weeks shown are from estimated lists."""
    first, last = years
    out, men = [], tour == "M"
    if kind == "slams":
        out.append(html.Span("After each bar: Australian Open + Roland Garros + Wimbledon + US Open. ", className="lb-split"))
    if kind == "big":
        out.append("Grand Slams, 1000 events, Tour Finals and Olympics.")
    if kind in ("masters", "big") or level == "1000":
        out.append("The 1000 events are the ATP Masters." if men else "The 1000 events are Tier I until 2008 and WTA 1000 after that.")
    if kind == "tourfinals" or level == "Finals":
        out.append(f"The {'ATP' if men else 'WTA'} Finals count under all their names.")
    if kind == "olympics" or level == "Olympics":
        out.append("Tennis returned to the Olympics in 1988. We do not have the men’s results of earlier Games." if men else "We have the Games of 1920, 1924 and all since 1988.")
    if level in ("500", "250") and first < 2009:
        out.append("The 500 and 250 levels exist since 2009.")
    if kind == "weeks":
        out.append("A list counts until the next one, and the 2020 freeze is left out.")
        out.append(f"The last official list is from {ui.day(OFFICIAL_END)}." + (" Striped weeks after it are estimated." if guessed else "") if men
                   else f"Our lists run from Jan 1987 to {ui.day(OFFICIAL_END)}, so most weeks of Martina Navratilova and all of Chris Evert’s are missing.")
    elif kind == "top10":
        out.append("Needs ranking lists, which began in 1973." if men else f"Needs ranking lists, and ours for women begin in 1987{f' and end on {ui.day(OFFICIAL_END)}' if last >= 2026 else ''}.")
    elif kind in STARTS and kind not in TITLES:
        out.append(f"These numbers start in {STARTS[kind]['M']} for men and {STARTS[kind]['W']} for women, so earlier players are missing or incomplete."
                   + ("" if men or "ace" not in kind or first >= 2016 else " Many women’s matches before 2016 have none."))
        if kind == "hours":
            out.append(f"About one match in ten has no recorded time{', in 2015 more than half' if last >= 2015 else ''}, so the true totals are higher." if men and first <= 2015 else "A few matches have no recorded time, so the true totals are a little higher.")
    elif open_era(years):
        out.append("The Open Era began on 22 Apr 1968.")
    elif first < 1968:
        out.append("Before 1968 the Grand Slams were for amateurs only." if kind == "slams" else "Results before 1968 are not complete." if kind not in (*TITLES, "big") and level not in ("1000", "Finals", "Olympics", "500", "250") else "")
        if not men and first < 1915 and kind in ("slams", "big", "titles", "finals", "wins", "win_pct"):
            out.append("Our women’s results start in 1915.")
    return [x if isinstance(x, html.Span) else f"{x} " for x in out if x]


@callback(Output("lb-any", "data-json"), Output("lb-name", "children"), Output("lb-about", "children"), Output("lb-note", "children"), Output("lb-next", "children"),
          Output("lb-surface-box", "hidden"), Output("lb-level-box", "hidden"), Output("lb-least-box", "hidden"), Output("lb-near", "hidden"), Output("lb-near", "children"), Output("lb-near", "value"),
          Input("lb-kind", "value"), Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"), Input("lb-level", "value"), Input("lb-least", "value"), Input("lb-n", "value"))
@queries.cached(keep=40)
def board(kind, tour, years, surface, level, least, n):
    _, title, slot = BOARDS[kind]
    surface, level = surface if surface in SURFACES and kind != "weeks" else None, level if kind not in FIXED else None
    (first, last), men, rate = years, ui.TOUR_NAMES[tour].lower(), None
    known = max(queries.played_seasons(tour)[0], STARTS.get(kind, {}).get(tour, FIRST), SINCE.get(level, {}).get(tour, FIRST))
    more = {"slot": slot, "step": 40 if n == 10 else 36, "numbered": True, "show": n}
    more["empty"] = (f"These numbers start in {known} for {men}." if last < known else "Nobody has played that many matches in this selection." if least != "auto"
                     else f"There were no such {'titles' if kind in GROUPS['Titles'] else 'matches'}.")
    if kind == "weeks":
        rows, data = week_bars(tour, years, more)
    elif kind in TITLES or kind == "big":
        rows, data = title_bars(kind, tour, years, surface, more)
    else:
        rows, data, rate = stat_bars(kind, tour, years, surface, level, least, n, more)
    about = [ui.TOUR_NAMES[tour], level and f"at {AT[level]}", surface and f"on {surface.lower()}", period(first, last, known), rate if rows else None]
    whole = first <= known and last == dt.date.today().year
    near = ("least", "Show the automatic minimum") if rate and least != "auto" else ("years", "Show all years") if not whole else ("all", "Show all surfaces and levels")
    top = [r["player_id"] for r in rows[:5]]
    after = [dcc.Link("Compare the first five" if len(top) == 5 else "Compare them", href="/stats?players=" + ",".join(top))] if len(top) > 1 else []
    after += [dcc.Link("Their careers, year by year", href=ui.url("/dynamics", tour=tour, players=",".join(top)) + "#careers")] if len(top) > 1 else []
    after.append(dcc.Link("Every tournament and its champions", href=ui.url("/tournaments", tour=tour)))
    return (ui.pack(data), title, ", ".join(filter(None, about)), notes(kind, tour, years, surface, level, kind == "weeks" and any(r["guess"] for r in rows)), ui.onward(*after),
            kind == "weeks", kind in FIXED, rate is None, bool(rows), near[1], near[0])
