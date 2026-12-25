import dash
from dash import dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import moving

dash.register_page(__name__, path="/latest", name="Latest", title="Latest: Top 10, champions and upsets | TennisVis")

ROUNDS = {"F": "final", "SF": "semi-final", "QF": "quarter-final", "RR": "group stage", "R16": "last 16", "R32": "last 32", "R64": "last 64", "R128": "first round", "BR": "third-place match"}
SHORT = 3       # rows of a list on phones, until a button shows all


def whole(text, **kw):
    """Words that stay on one line."""
    return html.Span(text, className="new-keep", **kw)


def block(title, link, note, *body, name):
    """One of the four parts: a heading with a link at its right end, one line about it, and the list."""
    return ui.card(html.Div([html.H2(title), link], className="new-head"), html.P(note, className="note top"), html.Div(body), id=name)


def top_ten(tour, name):
    """The ten best as bars. An estimated list says so, and the page about the data says how it is made. An old official list leads to the ratings of today."""
    through = live.meta()["through"][tour]
    estimated = through.get("estimated ranking")
    day = estimated or through["ranking"]
    rows = [r for r in queries.ranking(tour, queries.nearest_list(tour, ui.as_date(day)), 10) if r["points"]]
    data = moving.bars(rows, "points", slot=1 if tour == "M" else 3, step=40, numbered=True, tip=lambda r: [["points", f"{r['points']:,}"], ["Elo rating", f"{r['elo']:.0f}" if r["elo"] else "–"]])
    note = ["Ranking points, ", dcc.Link("estimated", href="/about#estimated"), " from results to ", whole(f"{ui.day(day)}.")] if estimated else \
        ["The last official list, ", whole(f"{ui.day(day)}. "), dcc.Link("Strongest now, by Elo", href=ui.url("/elo", tour=tour), className="new-keep")]
    title = f"{ui.TOUR_NAMES[tour]}’s Top 10"
    return block(title, dcc.Link("The full Top 100", href=ui.url("/dynamics", tour=tour) + "#top100"), note, ui.live("bars", data=data, height=400, label=f"{title}, ranking points"), name=name)


def row(r, winner, loser, score, mark, what, rest):
    """A final or an upset: who beat whom, and at the right end where and when. The dates are the first day of the event."""
    who, level = ui.TOUR_NAMES[r["tour"]], r["label"].rsplit(" ")[-1]
    kind = f"{who}’s {level}" if level.isdigit() else who       # the names of Grand Slams and tour finals say their level
    return html.Li([
        *mark, ui.flag(winner["ioc"]),
        html.Div([ui.player_link(*winner["link"], className="new-name"), html.P([*(["beat ", ui.player_link(*loser), " "] if loser[1] else []), whole(score)])], className="new-who"),
        html.Div([dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["tour"], name=r["event"], season=r["start"].year)),
                  html.P([f"{kind}, {what}", whole(ui.day(r["start"])[:-5], title="First day of the event")])], className="new-event"),
    ], className="rest" if rest else None)


def champions():
    rows = queries.latest_champions(8)
    return [html.Ul([row(r | {"event": r["name"]}, {"ioc": r["ioc"], "link": (r["champion_id"], r["champion"])}, (r["finalist_id"], r["finalist"]), r["final_score"], [], "", i >= SHORT)
                     for i, r in enumerate(rows)], className="new-list cut"), ui.show_all(len(rows), "champions")]


def upsets():
    rows = queries.biggest_upsets(8)
    chance = {i: queries.elo_chance(r["elo"], r["opp_elo"], r["tour"], r["best_of"]) for i, r in enumerate(rows)}
    lands = queries.players([r["player_id"] for r in rows])
    return [html.Ul([row(rows[i], {"ioc": lands[rows[i]["player_id"]]["ioc"], "link": (rows[i]["player_id"], rows[i]["name"])}, (rows[i]["opp_id"], rows[i]["opp_name"]), rows[i]["score"],
                         [html.B(ui.pct(100 * chance[i], 0))], f"{ROUNDS.get(rows[i]['round'], rows[i]['round'])}, ", place >= SHORT)
                     for place, i in enumerate(sorted(chance, key=chance.get))], className="new-list cut"), ui.show_all(len(rows), "upsets")]


def layout(**_):
    return page()


@queries.cached(keep=1)
def page():
    return html.Div([
        ui.heading("Latest", ["Who is on top and who won lately. Results through ", whole(f"{ui.day(live.newest('M'))} (men)"), " and ", whole(f"{ui.day(live.newest('W'))} (women).")], at="/latest"),
        html.Div([
            top_ten("M", "men"), top_ten("W", "women"),
            block("Latest champions", dcc.Link("All tournaments", href="/tournaments"), "Both tours. Dates are the first day of an event.", *champions(), name="champions"),
            block("Biggest upsets", None, ["The chance the ", dcc.Link("Elo ratings", href="/elo#lead"), " gave the winner, last four months."], *upsets(), name="upsets"),
        ], className="new-page"),
        ui.onward(dcc.Link("Weeks at No. 1", href="/dynamics#weeks"), dcc.Link("Top 100 on the map", href="/geotennis")),
    ], className="stack")
