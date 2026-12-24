import dash
from dash import ALL, Input, Output, callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import compare, theme

dash.register_page(__name__, path="/elo", name="Elo", title="Elo ratings: who is really the strongest | TennisVis")
START = {"M": ["M104925", "M104745", "M103819", "M206173", "M207989"], "W": None}


def layout(**_):
    return html.Div([
        ui.heading("Elo ratings", "A strength score that moves after every match: beating a strong opponent earns more than beating a weak one. Rankings count results of the past year, while Elo asks how good a player is now."),
        ui.filters(ui.tour_switch("elo-tour"), ui.field("Surface", dcc.RadioItems(id="elo-surface", options=[{"label": k, "value": v} for k, v in (("All", "All"), ("Hard", "Hard"), ("Clay", "Clay"), ("Grass", "Grass"))], value="All", inline=True, className="switch"), "auto")),
        html.Div([
            ui.card(html.H2("Strongest now"), html.P("Players with at least five matches in the past year", className="note top"), html.Div(id="elo-now", className="tall")),
            ui.card(html.H2("Highest ratings ever"), html.P("Best rating reached after 20 or more matches", className="note top"), ui.graph("elo-peaks", style={"height": "760px"})),
        ], className="grid"),
        ui.card(html.H2("Ratings over a career"), ui.filters(ui.field("Players (up to 8)", html.Div(id="elo-pick"), "wide"),
                                                           ui.field("Compare by", dcc.RadioItems(id="elo-by", options=[{"label": "Date", "value": "date"}, {"label": "Age", "value": "age"}], value="date", inline=True, className="switch"), "auto")),
                ui.graph("elo-lines", style={"height": "480px"})),
        ui.card(html.H2("How it works"),
                html.P("Everyone starts at 1500. After a match the winner takes points from the loser, and more when the win was unexpected. New players move faster: the largest possible change is 250 / (matches played + 5) to the power 0.4. "
                       "Walkovers, exhibitions and juniors do not count. A separate rating uses only the matches on each surface."),
                html.P("On 2025 and 2026 matches the higher-rated player won 64.5% of the time for men and 64.4% for women. The official rankings picked the winner 63.1% and 62.8% of the time. "
                       "Ratings of different eras are only loosely comparable, because each is measured against the players of its time.")),
    ], className="stack")


def rank(r, tour):
    """Men outside the estimated Top 100 only have a rank from June 2026, which is too old to show here."""
    return "100+" if tour == "M" and r["rank_kind"] != "estimated" and r["rank_kind"] != "observed" else ui.rank_text(r["rank_now"], r["rank_kind"])


@callback(Output("elo-now", "children"), Output("elo-peaks", "figure"), Input("elo-tour", "value"), Input("elo-surface", "value"))
@queries.cached(keep=40)
def lists(tour, surface):
    rows = [{"n": i, "p": ui.player_link(r["player_id"], r["name"]), "c": r["ioc"], "a": ui.age(r["dob"]), "e": f"{r['rating']:.0f}", "b": f"{r['peak']:.0f}" if r["peak"] else "", "k": rank(r, tour)}
            for i, r in enumerate(queries.elo_now(tour, surface, 50), 1)]
    peaks = queries.elo_peaks(tour, surface, 20)
    fig = theme.ranked([r["name"] for r in peaks], [r["peak"] for r in peaks], texts=[f"{r['peak']:.0f}  {r['peak_date']:%b %Y}" for r in peaks], height=760)
    fig.update_xaxes(range=[0, max((r["peak"] for r in peaks), default=1) * 1.42])
    return ui.table({"n": "", "p": "Player", "c": "", "a": "Age", "e": "Elo", "b": "Best", "k": "Ranking"}, rows, numeric=("n", "a", "e", "b", "k")), fig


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
        return theme.empty("Choose at least one player.")
    return compare.elo_lines({p["name"]: queries.career(i) for i, p in found.items()}, by=by, dobs={p["name"]: p["dob"] for p in found.values()})
