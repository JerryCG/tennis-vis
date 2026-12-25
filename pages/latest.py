import dash
from dash import dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import moving

dash.register_page(__name__, path="/latest", name="Latest", title="Latest: Top 10, new champions and upsets | TennisVis")

ROUNDS = {"F": "final", "SF": "semi-final", "QF": "quarter-final", "RR": "group stage", "R16": "last 16", "R32": "last 32", "R64": "last 64", "R128": "first round", "BR": "third-place match"}


def top_card(tour, title):
    """The ten best as bars. Men's lists after the last official one are estimates and say so."""
    through = live.meta()["through"][tour]
    estimated = through.get("estimated ranking") if tour == "M" else None
    day = estimated or through["ranking"]
    rows = queries.ranking(tour, queries.nearest_list(tour, ui.as_date(day)), 10)
    data = moving.bars([r for r in rows if r["points"]], "points", slot=1 if tour == "M" else 3, step=40, numbered=True, tip=lambda r: [["points", f"{r['points']:,}"], ["Elo rating", f"{r['elo']:.0f}" if r["elo"] else "–"]])
    return ui.card(html.H2(title), html.P(f"{'Estimated from results' if estimated else 'Official list'}, {ui.day(day)}. Points in the last 12 months.", className="note top"),
                   ui.live("bars", data=data, height=400, label=f"{title}, ranking points"), dcc.Link("Rankings through the years", href=ui.url("/dynamics", tour=tour), className="new-more"))


def chance(r):
    return queries.elo_chance(r["elo"], r["opp_elo"], r["tour"], r["best_of"])


def upset(r, who):
    return html.Li([html.B(ui.pct(100 * chance(r), 0)), html.Div([
        html.Div([ui.flag(who.get(r["player_id"])), ui.player_link(r["player_id"], r["name"]), html.Span(" beat "), html.Span([ui.flag(who.get(r["opp_id"])), ui.player_link(r["opp_id"], r["opp_name"])], className="new-keep")]),
        html.P([f"{r['event']}, {ROUNDS.get(r['round'], r['round'])}, ", html.Span(r["score"], className="new-keep")])])])


def champion(r):
    return html.Li([ui.flag(r["ioc"]), html.Div([
        ui.player_link(r["champion_id"], r["champion"]),
        html.P(["beat ", ui.player_link(r["finalist_id"], r["finalist"]), " ", html.Span(r["final_score"], className="new-keep")] if r["finalist"] else r["final_score"])]),
        html.Div([dcc.Link(r["name"], href=ui.url("/tournaments", tour=r["tour"], name=r["name"], season=r["start"].year)), html.P(ui.TOUR_NAMES[r["tour"]])], className="new-event")])


def layout(**_):
    return page()


@queries.cached(keep=1)
def page():
    upsets, latest = queries.biggest_upsets(8), queries.latest_champions(8)
    flags = {i: p["ioc"] for i, p in queries.players([x for r in upsets for x in (r["player_id"], r["opp_id"])]).items()}
    return html.Div([
        ui.heading("Latest", "The Top 10 of both tours, the newest champions and the biggest upsets.", at="/latest"),
        html.Div([
            top_card("M", "Men’s Top 10"), top_card("W", "Women’s Top 10"),
            ui.card(html.H2("Newest champions"), html.P("The last finals of both tours.", className="note top"), html.Ul([champion(r) for r in latest], className="new-list")),
            ui.card(html.H2("Biggest upsets"), html.P("The chance the Elo ratings gave the winner, last four months.", className="note top"), html.Ul([upset(r, flags) for r in sorted(upsets, key=chance)], className="new-list")),
        ], className="grid"),
    ], className="stack")
