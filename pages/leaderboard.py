import datetime as dt

import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import moving

dash.register_page(__name__, name="Leaderboard", title="Leaderboard: the best at everything | TennisVis")
FIRST = 1877
SURFACES = ("Hard", "Clay", "Grass", "Carpet")
LEVELS = {"slams": moving.LEVELS["G"], "masters": moving.LEVELS["M"], "finals": moving.LEVELS["F"], "olympics": moving.LEVELS["O"]}
SLAMS = (("ao", "Australian Open"), ("rg", "Roland Garros"), ("wc", "Wimbledon"), ("us", "US Open"))
# The statistics in the order of the menu, each with its colour.
KINDS = {"wins": 1, "win_pct": 4, "slam_wins": 2, "top10": 5, "titles": 1, "finals": 3, "deciders": 6, "breakers": 8, "aces": 7, "ace_pct": 7, "hold": 7, "break": 6, "hours": 1}
COUNTED = {"sum(deciders)": "deciding sets", "sum(breakers+opp_breakers)": "tie-breaks", "sum(served)": "matches with statistics"}
SHARES = ("win_pct", "deciders", "breakers", "hold")      # a full bar is 100%
ENOUGH = (300, 200, 100, 50, 20, 10)
QUALIFY = 30        # the automatic minimum leaves at least this many players, however many are shown
# The first season with these numbers, for men and women.
STARTS = {"top10": {"M": 1973, "W": 1987}, "aces": {"M": 1991, "W": 2003}, "ace_pct": {"M": 1991, "W": 2003}, "hold": {"M": 1991, "W": 2015}, "break": {"M": 1991, "W": 2015}, "hours": {"M": 1991, "W": 2016}}


def spans(now):
    return {f"{FIRST}-{now}": "All years", f"1968-{now}": "Open Era", f"2000-{now}": "Since 2000", f"{now - 9}-{now}": "Last 10 years", f"{now}-{now}": "This season"}


def least_choice(id):
    return ui.field("Minimum matches", ui.choice(id, {"auto": "Automatic"} | {n: f"{n}" for n in (500, *ENOUGH)}, "auto", clearable=False), "auto")


def layout(tour=None, surface=None, years=None, board=None, show=None, **_):
    now = dt.date.today().year
    try:
        first, last = sorted(min(max(int(y), FIRST), now) for y in years.split("-"))
    except (AttributeError, ValueError):
        first, last = 1968, now
    quick = spans(now)
    seasons = html.Div([
        html.Div([html.Span("Seasons"), html.B(f"{first} to {last}", id="lb-years-text")], className="label"),
        html.Div([dcc.RadioItems(id="lb-span", options=[{"label": v, "value": k} for k, v in quick.items()], value=f"{first}-{last}", inline=True, className="switch"),
                  html.Div(dcc.RangeSlider(id="lb-years", min=FIRST, max=now, step=1, value=[first, last], allow_direct_input=False,
                                           marks={y: str(y) for y in (FIRST, 1900, 1930, 1968, 2000, now)}, tooltip={"placement": "bottom", "always_visible": False}), className="slider")],
                 className="lb-seasons")], className="field wide")
    boards = html.Div([
        html.Section([
            html.Div([
                html.H2("Choose a leaderboard"),
                dcc.RadioItems(id="lb-kind", options=[{"label": queries.BOARDS[k][0], "value": k} for k in KINDS], value=board if board in KINDS else "wins", className="switch lb-pick"),
            ], className="lb-menu"),
            html.Div([
                html.Div([
                    html.Div([html.H2(id="lb-name"), html.P(id="lb-about")], className="grow"),
                    html.Div(least_choice("lb-least"), id="lb-least-box", hidden=True),
                    ui.field("Players shown", dcc.RadioItems(id="lb-n", options=[10, 20, 30], value=int(show) if show in ("20", "30") else 10, inline=True, className="switch"), "auto"),
                ], className="lb-head"),
                ui.live("bars", id="lb-any", height=400, label="The chosen leaderboard"),
                html.P(id="lb-note", className="note"),
            ], className="lb-board")], className="card lb-choose"),
        html.Div([
            ui.card(html.H2("Big titles"), html.P("Grand Slams, 1000 events, Tour Finals and Olympics", className="note top"), ui.live("bars", id="lb-big", height=430, label="Players with the most big titles")),
            ui.card(html.Div([html.Div([html.H2("Win percentage"), html.P(id="lb-win-note", className="note top")], className="grow"),
                              least_choice("lb-min")], className="lb-head"),
                    ui.live("bars", id="lb-win", height=400, label="Players with the best win percentage")),
            ui.card(html.H2("Grand Slam titles"), html.P("After each bar: Australian Open + Roland Garros + Wimbledon + US Open", className="note top"), ui.live("bars", id="lb-slam", height=430, label="Players with the most Grand Slam titles")),
            ui.card(html.H2("1000 and Tour Finals titles"), html.P("Masters 1000 since 1990. For women, Tier I until 2008 and WTA 1000 after that.", className="note top"),
                    ui.live("bars", id="lb-masters", height=430, label="Players with the most 1000 and Tour Finals titles")),
        ], className="grid"),
    ], id="lb-boards", className="stack")
    return html.Div([
        ui.heading("Leaderboard", "The leaders of each tour, for any years and surface.", at="/leaderboard"),
        html.Div(ui.filters(
            ui.tour_switch("lb-tour", tour if tour in ui.TOUR_NAMES else "M"),
            ui.field("Surface", dcc.RadioItems(id="lb-surface", options=["All", *SURFACES], value=surface if surface in SURFACES else "All", inline=True, className="switch"), "auto"),
            seasons), className="lb-bar"),
        html.Section([html.P(id="lb-none-text"), html.Button(id="lb-near", className="primary")], id="lb-none", className="card lb-none", hidden=True),
        boards,
    ], className="stack")


# Percentages need a minimum. It is asked for at both places that show one, and both hold the same number.
clientside_callback("""(a, b) => { const none = dash_clientside.no_update, by = dash_clientside.callback_context.triggered_id; return by === 'lb-least' ? [b, none] : [none, a]; }""",
                    Output("lb-min", "value"), Output("lb-least", "value"), Input("lb-min", "value"), Input("lb-least", "value"), prevent_initial_call=True)

# The quick choices and the slider follow each other, and the address keeps the choices, so a link or the back button brings them back.
clientside_callback(
    """(span, years, options) => {
        const none = dash_clientside.no_update, by = dash_clientside.callback_context.triggered_id, text = y => y[0] === y[1] ? `${y[0]}` : `${y[0]} to ${y[1]}`;
        if (by === 'lb-span' && span) { const y = span.split('-').map(Number); return [none, y, text(y)]; }
        const at = years.join('-');
        return [options.some(o => o.value === at) ? at : null, none, text(years)];
    }""",
    Output("lb-span", "value"), Output("lb-years", "value"), Output("lb-years-text", "children"), Input("lb-span", "value"), Input("lb-years", "value"), State("lb-span", "options"))
clientside_callback(
    """(tour, surface, years, board, show, max) => {
        if (!location.pathname.startsWith('/leaderboard')) return;
        const q = new URLSearchParams();
        if (tour !== 'M') q.set('tour', tour);
        if (surface !== 'All') q.set('surface', surface);
        if (years[0] !== 1968 || years[1] !== max) q.set('years', years.join('-'));
        if (board !== 'wins') q.set('board', board);
        if (show !== 10) q.set('show', show);
        history.replaceState(history.state, '', location.pathname + (q.size ? '?' + q : ''));
    }""",
    Input("lb-tour", "value"), Input("lb-surface", "value"), Input("lb-years", "value"), Input("lb-kind", "value"), Input("lb-n", "value"), State("lb-years", "max"), prevent_initial_call=True)
clientside_callback("(clicks, span) => span || dash_clientside.no_update", Output("lb-span", "value", allow_duplicate=True), Input("lb-near", "n_clicks"), State("lb-near", "value"), prevent_initial_call=True)
# On a phone the menu is a strip: bring the chosen statistic into view. (The output is never set. Without one, Dash skips the first call.)
clientside_callback("""() => {
        setTimeout(() => {
            const strip = document.getElementById('lb-kind'), at = strip && strip.querySelector('label:has(input:checked)');
            if (at && strip.scrollWidth > strip.clientWidth) strip.scrollTo({ left: at.offsetLeft - (strip.clientWidth - at.offsetWidth) / 2, behavior: 'smooth' });
        }, 60);
        return dash_clientside.no_update;
    }""", Output("lb-about", "data-seen"), Input("lb-kind", "value"))


def on(surface):
    return surface if surface in SURFACES else None


def open_era(years):
    """The Open Era button means 22 April 1968 onwards. Any other choice counts whole seasons."""
    return tuple(years) == (1968, dt.date.today().year)


def leaders(kind, tour, years, surface, least, n):
    """The best n with their countries, and the smallest number of matches that counted: asked for, or set by the tour, surface and years alone."""
    base = queries.BOARDS[kind][3]
    first = max(years[0], STARTS.get(kind, {}).get(tour, FIRST))
    for m in (ENOUGH if least == "auto" else (least,)) if base else (0,):
        rows = queries.leaders(kind, tour, first, years[1], on(surface), m, QUALIFY, open_era(years))
        if len(rows) >= QUALIFY:
            break
    return rows[:n], m, COUNTED.get(base, "matches")


@callback(Output("lb-none", "hidden"), Output("lb-boards", "hidden"), Output("lb-none-text", "children"), Output("lb-near", "children"), Output("lb-near", "value"),
          Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"))
@queries.cached(keep=40)
def nothing(tour, years, surface):
    """One card instead of five empty ones when there was no tennis like this, with a way to the nearest period that has some."""
    seasons, now = queries.played_seasons(tour, on(surface)), dt.date.today().year
    if any(years[0] <= y <= years[1] for y in seasons) or queries.title_board(tour, *years, on(surface)):
        return True, False, "", "", ""
    near = f"{FIRST}-{now}" if years[1] < seasons[0] else next(k for k in reversed(spans(now)) if sum(y >= int(k[:4]) for y in seasons) >= 10)
    text = f"No {'men' if tour == 'M' else 'women'}’s tour matches{f' on {surface.lower()}' if on(surface) else ''} {f'in {years[0]}' if years[0] == years[1] else f'from {years[0]} to {years[1]}'}. We have them from {seasons[0]} to {seasons[-1]}."
    return False, True, text, f"Show {spans(now)[near][0].lower()}{spans(now)[near][1:]}", near


@callback(Output("lb-big", "data-json"), Output("lb-slam", "data-json"), Output("lb-masters", "data-json"), Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"))
@queries.cached(keep=40)
def titles(tour, years, surface):
    rows = queries.title_board(tour, *years, on(surface), open_era(years))

    def top(*keys):
        some = [r | {"n": sum(r[k] for k in keys)} for r in rows if any(r[k] for k in keys)]
        return sorted(some, key=lambda r: (-r["n"], -r["slams"], r["name"]))
    more = {"show": 10, "empty": "No such titles in this selection."}
    return (ui.pack(moving.bars(top(*LEVELS), "n", parts=LEVELS, step=40, **more)),
            ui.pack(moving.bars(top("slams"), "n", slot=LEVELS["slams"][1], step=43, **more, note=lambda r: " + ".join(str(r[k]) for k, _ in SLAMS), tip=lambda r: [[name, r[k], f"var(--slam-{k})"] for k, name in SLAMS])),
            ui.pack(moving.bars(top("masters", "finals"), "n", parts={k: LEVELS[k] for k in ("masters", "finals")}, step=40, **more)))


@callback(Output("lb-win", "data-json"), Output("lb-win-note", "children"), Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"), Input("lb-min", "value"))
@queries.cached(keep=40)
def win_rate(tour, years, surface, least):
    rows, least, what = leaders("win_pct", tour, years, surface, least, 10)
    return ui.pack(moving.bars(rows, slot=KINDS["win_pct"], digits=1, unit="%", top=100, step=40, empty="Nobody has played that many matches in this selection.",
                               note=lambda r: ui.record(r["wins"], r["losses"]))), f"Players with at least {least} {what}"


@callback(Output("lb-any", "data-json"), Output("lb-name", "children"), Output("lb-about", "children"), Output("lb-note", "children"), Output("lb-least-box", "hidden"), Input("lb-kind", "value"), Input("lb-n", "value"),
          Input("lb-tour", "value"), Input("lb-years", "value"), Input("lb-surface", "value"), Input("lb-min", "value"))
@queries.cached(keep=40)
def any_board(kind, n, tour, years, surface, least):
    label, _, fmt, base = queries.BOARDS[kind]
    rows, least, what = leaders(kind, tour, years, surface, least, n)
    share, starts = fmt.endswith("%"), STARTS.get(kind, {})
    first, last = years
    early = kind in STARTS and last < starts[tour]
    if not early:
        first = max(first, starts.get(tour, FIRST))
    about = f"{ui.TOUR_NAMES[tour]}, {f'{surface.lower()} courts' if on(surface) else 'all surfaces'}, {first if first == last else f'{first} to {last}'}"
    if base and not early:
        about += f", at least {least} {what}"
    notes = ["Tour-level matches only."]
    if kind == "top10":
        notes.append("Needs ranking lists, which start in 1973 for men and 1987 for women." + (" The women's ranks we have end in June 2026." if tour == "W" and last >= 2026 else ""))
    elif kind in STARTS:
        notes.append(f"These numbers start in {starts['M']} for men and {starts['W']} for women, so earlier players are missing or incomplete." + (" Many women’s matches before 2016 have none." if "ace" in kind and tour == "W" and first < 2016 else ""))
    elif open_era(years):
        notes.append("The Open Era began on 22 April 1968.")
    record = "won and lost in these matches" if kind in ("hold", "break") else "won and lost in all matches"
    data = moving.bars(rows, slot=KINDS[kind], digits=1 if share else 0, unit="%" if share else "", top=100 if kind in SHARES else None, step=40 if n == 10 else 36, numbered=True,
                       empty=f"These numbers start in {starts[tour]} for {ui.TOUR_NAMES[tour].lower()}." if early else "Nobody has played that many matches in this selection." if base else "No data for this selection.",
                       note=(lambda r: ui.record(r["wins"], r["losses"])) if kind == "win_pct" else None,
                       tip=lambda r: [[record, ui.record(r["wins"], r["losses"])], ["of them won", ui.pct(100 * r["wins"] / max(1, r["wins"] + r["losses"]))]])
    return ui.pack(data), label, about, " ".join(notes), not base
