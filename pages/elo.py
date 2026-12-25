import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import compare, moving, theme

dash.register_page(__name__, path="/elo", name="Elo", title="Elo ratings: who is really the strongest | TennisVis")
START = {"M": ("M104925", "M104745", "M103819", "M206173", "M207989"), "W": None}      # none: the five with the best ratings ever
SURFACES = ("All", "Hard", "Clay", "Grass")
ROWS = 10       # of each board at first
STEP = 38       # the height of a row
TALL = 520      # the height of the career chart
SINCE = 2025    # the matches that show how good the ratings are
NEW = 1500      # the rating of a new player, where the bars start


def usual(tour):
    """The players in the career chart until a visitor chooses others."""
    return START[tour] or [r["player_id"] for r in queries.elo_peaks(tour, "All", 5)]


def board(title, id):
    return ui.card(html.H2(title), html.P(id=f"{id}-note", className="note top"), ui.live("bars", id=id, height=ROWS * STEP, label=title),
                   html.Div([html.Button(id={"type": "elo-more", "board": id}, className="plain", type="button"), html.Div(id=f"{id}-table")], className="elo-foot"))


def layout(tour=None, surface=None, show=None, players=None, by=None, **_):
    """The address may hold the choices. Players without a tour say themselves which one it is."""
    asked = list(queries.players((players or "").split(",")))
    tour = tour if tour in ui.TOUR_NAMES else asked[0][0] if asked else "M"
    chosen = [i for i in asked if i[0] == tour][:theme.MAX_PLAYERS]
    men, women = (queries.favourites(t, SINCE) for t in "MW")
    return html.Div([
        ui.heading("Elo ratings", "A strength score that moves after every match.", "/elo", ui.tour_switch("elo-tour", tour)),
        dcc.Store(id="elo-rows", data=2 * ROWS if show == str(2 * ROWS) else ROWS), dcc.Store(id="elo-usual", data={t: ",".join(usual(t)) for t in ui.TOUR_NAMES}),
        html.Div(ui.field("Surface", dcc.RadioItems(id="elo-surface", options=list(SURFACES), value=surface if surface in SURFACES else "All", inline=True, className="switch"), "auto"), className="elo-surface"),
        html.Div([board("Strongest now", "elo-now"), board("Highest ratings ever", "elo-peaks")], className="grid elo-boards"),
        html.Div([
            ui.card(html.H2("What a lead is worth"), html.P("The chance to win a best-of-three match, scaled to fit results since 2015", className="note top"),
                    ui.live("bars", id="elo-chance", height=252, label="Chance to win by lead in rating points"),
                    html.P(dcc.Link("Who would win? Compare two players", href="/h2h"), className="note"), id="lead"),
            html.Section([html.H2("How it works"),
                          html.P(f"Everyone starts at {NEW}. After each match the winner takes points from the loser: more when the win was a surprise, and more while a player is new. Every surface also has a rating of its own."),
                          html.P(f"Rankings add up the results of a year, while Elo asks how good a player is now. In tour matches since {SINCE} between ranked players, the higher rated one won {men['elo']:.1f}% of the time for men and {women['elo']:.1f}% for women. The better ranked one won {men['rank']:.1f}% and {women['rank']:.1f}%."),
                          html.P("Ratings of different eras compare only loosely, because each is measured against the players of its time."),
                          html.Details([html.Summary("The small print"), html.P("The largest possible change after a match is 250 / (matches played + 5) to the power 0.4. Walkovers, exhibitions and juniors do not count. "
                                                                                 "A player appears on a board after 20 matches, and as one of the strongest now with five or more in the past year.")], className="table-view")],
                         className="card elo-how", id="how"),
        ], className="grid"),
        html.Section([html.Div([html.H2("Ratings over a career"), html.Span("The overall rating after each tournament", className="note"),
                                dcc.RadioItems(id="elo-by", options=[{"label": "By date", "value": "date"}, {"label": "By age", "value": "age"}], value="age" if by == "age" else "date", inline=True, className="switch")], className="elo-head"),
                      ui.field("Players, up to eight", html.Div(ui.player_picker("elo", chosen or list(usual(tour)), multi=True, tour=tour), id="elo-pick")),
                      ui.graph("elo-lines", style={"height": f"{TALL}px"})], className="card elo-career", id="careers"),
        ui.onward(dcc.Link("The official ranking race", href="/dynamics", id="elo-dynamics"), dcc.Link("The statistics of these players", href="/stats", id="elo-stats"), dcc.Link("The latest champions and upsets", href="/latest")),
    ], className="stack elo-page", id="elo-page")


MORE = {"type": "elo-more", "board": ALL}
clientside_callback(        # one button under each board, and both boards follow
    f"""(clicks, rows) => {{
        if (!clicks.some(Boolean)) return dash_clientside.no_update;
        const top = document.querySelector('.elo-surface');
        if (rows > {ROWS} && top.getBoundingClientRect().top < 0) top.scrollIntoView();
        return rows > {ROWS} ? {ROWS} : {2 * ROWS};
    }}""", Output("elo-rows", "data"), Input(MORE, "n_clicks"), State("elo-rows", "data"), prevent_initial_call=True)
clientside_callback(f"(rows, ids) => [ids.map(() => rows > {ROWS} ? 'Show {ROWS}' : 'Show {2 * ROWS}'), ids.map(() => String(rows > {ROWS}))]",
                    Output(MORE, "children"), Output(MORE, "aria-expanded"), Input("elo-rows", "data"), State(MORE, "id"))
clientside_callback(        # the address keeps the choices, so a link or the back button brings them back, and the links at the foot take them along
    f"""(tour, surface, rows, chosen, by, usual) => {{
        const q = new URLSearchParams(), who = ((chosen || [])[0] || []).join(',');
        if (tour !== 'M') q.set('tour', tour);
        if (surface !== 'All') q.set('surface', surface);
        if (rows > {ROWS}) q.set('show', rows);
        if (who && who !== usual[tour]) q.set('players', who);
        if (by !== 'date') q.set('by', by);
        if (location.pathname === '/elo' && dash_clientside.callback_context.triggered.length) TV.note('/elo' + (q.size ? '?' + String(q).replaceAll('%2C', ',') : ''));
        return ['/dynamics' + (tour === 'W' ? '?tour=W' : ''), '/stats' + (who ? '?players=' + who : '')];
    }}""", Output("elo-dynamics", "href"), Output("elo-stats", "href"), Input("elo-tour", "value"), Input("elo-surface", "value"), Input("elo-rows", "data"), Input(ui.pick("elo", ALL), "value"), Input("elo-by", "value"), State("elo-usual", "data"))
# a link from another page to a part of this one
clientside_callback("() => { const to = document.getElementById(location.hash.slice(1)); if (to) requestAnimationFrame(() => to.scrollIntoView()); return location.hash; }", Output("elo-page", "data-at"), Input("elo-page", "id"))


def rank(r, guessed):
    """Where the newest men's list is estimated it stops at 100, and the last official rank of the others is too old to show."""
    return "100+" if guessed and r["rank_kind"] not in ("estimated", "observed") else ui.rank_text(r["rank_now"], r["rank_kind"])


@callback(Output("elo-now", "data-json"), Output("elo-peaks", "data-json"), Output("elo-now-table", "children"), Output("elo-peaks-table", "children"), Output("elo-now-note", "children"), Output("elo-peaks-note", "children"),
          Input("elo-tour", "value"), Input("elo-surface", "value"), Input("elo-rows", "data"))
@queries.cached(keep=40)
def lists(tour, surface, shown=ROWS):
    now, best = queries.elo_now(tour, surface, 50), queries.elo_peaks(tour, surface, 50)
    top = max([r["peak"] for r in best[:1]] + [r["rating"] for r in now[:1]], default=None)      # one scale for both boards
    through = live.meta()["through"][tour]
    guessed, official = through.get("estimated ranking"), ui.day(through["ranking"])       # right after a deploy there are only official lists
    kind = {"digits": 0, "plain": True, "base": NEW, "top": top, "step": STEP, "numbered": True}
    strong = moving.bars(now[:shown], "rating", slot=1, **kind, note=lambda r: f"ranked {rank(r, guessed)}" if r["rank_now"] or guessed else "",
                         tip=lambda r: [["in the ranking (estimated)" if guessed else f"in the ranking of {official}", rank(r, guessed)], ["best rating", f"{r['peak']:.0f}" if r["peak"] else "–"], ["years old", ui.age(r["dob"]) or "–"], ["last match", ui.day(r["last_date"])]])
    peaks = moving.bars(best[:shown], "peak", slot=3, **kind, note=lambda r: f"{r['peak_date']:%b %Y}")

    def table(rows, columns):
        return ui.table_view({"n": "", "p": "Player"} | columns, [{"n": i, "p": html.Span([ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"])])} | row for i, (r, row) in enumerate(rows, 1)], numeric={"n", *columns}, label="The top 50 as a table")
    where = "" if surface == "All" else f" on {surface.lower()}"
    return (ui.pack(strong), ui.pack(peaks),
            table([(r, {"a": ui.age(r["dob"]), "e": f"{r['rating']:.0f}", "b": f"{r['peak']:.0f}" if r["peak"] else "", "k": rank(r, guessed)}) for r in now], {"a": "Age", "e": "Elo", "b": "Best", "k": "Ranking"}),
            table([(r, {"a": ui.age(r["dob"], r["peak_date"]), "b": f"{r['peak']:.0f}", "d": f"{r['peak_date']:%b %Y}"}) for r in best], {"a": "Age then", "b": "Best", "d": "Reached"}),
            [f"Results through {ui.day(through['tour'])}.", html.Span(f" Beside each bar the world ranking{' (estimated)' if guessed else f' of {official}'}.", className="elo-beside")],
            f"The best of each player{where}, and when. Bars start at {NEW}, the rating of a new player.")


@callback(Output("elo-chance", "data-json"), Input("elo-tour", "value"))
def chances(tour):
    leads = [{"id": g, "name": f"{g} points ahead" if g else "Level", "p": 100 * queries.elo_chance(g, 0, tour, 3), "five": 100 * queries.elo_chance(g, 0, tour, 5)} for g in (0, 50, 100, 200, 300, 400)]
    return ui.pack(moving.bars(leads, "p", slot=4, unit="%", top=100, step=42, note=(lambda r: f"{r['five']:.0f}% in best of five") if tour == "M" else None,
                               tip=lambda r: [["in best of three", f"{r['p']:.0f}%"], *([["in best of five", f"{r['five']:.0f}%"]] if tour == "M" else [])]))


@callback(Output("elo-pick", "children"), Input("elo-tour", "value"), prevent_initial_call=True)
def picker(tour):
    return ui.player_picker("elo", list(usual(tour)), multi=True, tour=tour)


@callback(Output("elo-lines", "figure"), Input(ui.pick("elo", ALL), "value"), Input("elo-by", "value"))
@queries.cached(keep=40)
def lines(ids, by):
    if not ids:         # the picker is not on the page yet
        raise dash.exceptions.PreventUpdate
    found = queries.players((ids[0] or [])[:theme.MAX_PLAYERS])
    if not found:
        return theme.empty("Choose at least one player.", height=TALL)
    careers = {p["name"]: queries.career(i) for i, p in found.items()}
    after = {n: f[f.elo_after.notna()].drop_duplicates("event_id", keep="last") for n, f in careers.items()}      # a third of the points, and no line goes straight up
    return compare.elo_lines(after, by=by, dobs={p["name"]: p["dob"] for p in found.values()}).update_layout(height=TALL)
