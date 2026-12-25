import dash
from dash import ALL, Input, Output, callback, clientside_callback, dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import compare, moving, theme

dash.register_page(__name__, path="/elo", name="Elo", title="Elo ratings: who is really the strongest | TennisVis")
START = {"M": ["M104925", "M104745", "M103819", "M206173", "M207989"], "W": None}
SURFACES = ("All", "Hard", "Clay", "Grass")
TALL = 520      # the height of the career chart
SINCE = 2025    # the matches that show how good the ratings are
NEW = 1500      # the rating of a new player, where the bars start


def layout(tour=None, surface=None, **_):
    men, women = (queries.favourites(t, SINCE) for t in "MW")
    return html.Div([
        ui.heading("Elo ratings", "How good a player is now: a score that moves after every match.", at="/elo"),
        html.Div(ui.filters(ui.tour_switch("elo-tour", tour if tour in START else "M"),
                            ui.field("Surface", dcc.RadioItems(id="elo-surface", options=list(SURFACES), value=surface if surface in SURFACES else "All", inline=True, className="switch"), "auto")), className="elo-bar"),
        html.Div([
            ui.card(html.H2("Strongest now"), html.P(id="elo-now-note", className="note top"), ui.live("bars", id="elo-now", height=760, label="Players with the highest rating now"), html.Div(id="elo-table")),
            ui.card(html.H2("Highest ratings ever"), html.P(id="elo-peaks-note", className="note top"), ui.live("bars", id="elo-peaks", height=760, label="Players with the highest ratings ever")),
        ], className="grid"),
        html.Section([html.H2("Ratings over a career"), html.P("The overall rating after each tournament, all surfaces together", className="note top"), ui.filters(ui.field("Players (up to 8)", html.Div(id="elo-pick"), "wide"),
                                                           ui.field("Compare by", dcc.RadioItems(id="elo-by", options=[{"label": "Date", "value": "date"}, {"label": "Age", "value": "age"}], value="date", inline=True, className="switch"), "auto")),
                ui.graph("elo-lines", style={"height": f"{TALL}px"})], className="card elo-career"),
        html.Div([
            ui.card(html.H2("What a lead is worth"), html.P("Chance to win a best-of-three match against a player with a lower rating", className="note top"),
                    ui.live("bars", id="elo-chance", height=280, label="Chance to win by lead in rating points")),
            html.Section([html.H2("How it works"),
                    html.P("Beating a strong opponent earns more than beating a weak one. Rankings count the results of the past year, while Elo asks how good a player is now."),
                    html.P(f"Everyone starts at {NEW}. After a match the winner takes points from the loser, and more when the win was unexpected. New players move faster: the largest possible change is 250 / (matches played + 5) to the power 0.4. "
                           "Walkovers, exhibitions and juniors do not count. A separate rating uses only the matches on each surface."),
                    html.P(f"In tour matches since {SINCE} between ranked players, the one with the higher rating won {men['elo']:.1f}% of the time for men and {women['elo']:.1f}% for women. The one with the better ranking won {men['rank']:.1f}% and {women['rank']:.1f}%. "
                           "Ratings of different eras are only loosely comparable, because each is measured against the players of its time.")], className="card elo-how"),
        ], className="grid"),
    ], className="stack")


clientside_callback(        # the address keeps the choices, so a link or the back button brings them back
    """(tour, surface) => {
        if (!location.pathname.startsWith('/elo')) return;
        const q = new URLSearchParams();
        if (tour !== 'M') q.set('tour', tour);
        if (surface !== 'All') q.set('surface', surface);
        history.replaceState(history.state, '', location.pathname + (q.size ? '?' + q : ''));
    }""", Input("elo-tour", "value"), Input("elo-surface", "value"), prevent_initial_call=True)


def rank(r, guessed):
    """Where the newest men's list is estimated it stops at 100, and the last official rank of the others is too old to show."""
    return "100+" if guessed and r["rank_kind"] not in ("estimated", "observed") else ui.rank_text(r["rank_now"], r["rank_kind"])


@callback(Output("elo-now", "data-json"), Output("elo-peaks", "data-json"), Output("elo-table", "children"), Output("elo-now-note", "children"), Output("elo-peaks-note", "children"), Output("elo-chance", "data-json"),
          Input("elo-tour", "value"), Input("elo-surface", "value"))
@queries.cached(keep=40)
def lists(tour, surface):
    now, best = queries.elo_now(tour, surface, 50), queries.elo_peaks(tour, surface, 20)
    found = queries.slam_split([r["player_id"] for r in best])
    top = max([r["peak"] for r in best[:1]] + [r["rating"] for r in now[:1]], default=None)      # one scale for both boards
    through = live.meta()["through"][tour]
    guessed, official = through.get("estimated ranking"), ui.day(through["ranking"])       # right after a deploy there are only official lists
    kind = {"digits": 0, "plain": True, "base": NEW, "top": top, "step": 38, "numbered": True}
    strong = moving.bars(now[:20], "rating", slot=1, **kind, note=lambda r: f"ranked {rank(r, guessed)}" if r["rank_now"] or guessed else "",
                         tip=lambda r: [["in the ranking (estimated)" if guessed else f"in the ranking of {official}", rank(r, guessed)], ["best rating", f"{r['peak']:.0f}" if r["peak"] else "–"], ["years old", ui.age(r["dob"]) or "–"], ["last match", ui.day(r["last_date"])]])
    peaks = moving.bars([r | {"ioc": found[r["player_id"]]["ioc"]} for r in best], "peak", slot=3, **kind, note=lambda r: f"{r['peak_date']:%b %Y}")
    rows = [{"n": i, "p": html.Span([ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"])]), "a": ui.age(r["dob"]), "e": f"{r['rating']:.0f}", "b": f"{r['peak']:.0f}" if r["peak"] else "", "k": rank(r, guessed)}
            for i, r in enumerate(now, 1)]
    table = ui.table_view({"n": "", "p": "Player", "a": "Age", "e": "Elo", "b": "Best", "k": "Ranking"}, rows, numeric=("n", "a", "e", "b", "k"), label="The top 50 with age, best rating and ranking")
    leads = [{"id": g, "name": f"{g} points ahead" if g else "Level", "p": 100 * queries.elo_chance(g, 0, tour, 3), "five": 100 * queries.elo_chance(g, 0, tour, 5)} for g in (0, 50, 100, 200, 300, 400)]
    chance = moving.bars(leads, "p", slot=4, unit="%", top=100, step=42, note=(lambda r: f"{r['five']:.0f}% in best of five") if tour == "M" else None,
                         tip=lambda r: [["in best of three", f"{r['p']:.0f}%"], *([["in best of five", f"{r['five']:.0f}%"]] if tour == "M" else [])])
    where = "" if surface == "All" else f" on {surface.lower()}"
    return (ui.pack(strong), ui.pack(peaks), table,
            [f"Players with five or more matches in the past year, after results through {ui.day(through['tour'])}.", html.Span(f" Next to each bar: the world ranking{', estimated since' if guessed else ' of'} {official}.", className="elo-beside")],
            f"The best rating of each player{where} after 20 or more matches, and when it was reached. On both boards the bars start at {NEW}, the rating of a new player.", ui.pack(chance))


@callback(Output("elo-pick", "children"), Input("elo-tour", "value"))
@queries.cached(keep=40)
def picker(tour):
    return ui.player_picker("elo", START[tour] or [r["player_id"] for r in queries.elo_peaks(tour, "All", 5)], multi=True, tour=tour)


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
