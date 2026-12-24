import dash
from dash import Input, Output, callback, dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import worlds

dash.register_page(__name__, path="/", name="Home", title="TennisVis: tennis careers in charts")


def now_card(tour, title):
    meta = live.meta()["through"][tour]
    if tour == "M" and meta.get("estimated ranking"):
        day, note = meta["estimated ranking"], "Estimated from results"
    else:
        day, note = meta["ranking"], "Official list"
    rows = [{"r": ui.rank_text(r["rank"], r["kind"]), "p": ui.player_link(r["player_id"], r["name"]), "c": r["ioc"], "pts": f"{r['points']:,}" if r["points"] else ""}
            for r in queries.ranking(tour, queries.nearest_list(tour, ui.as_date(day)), 10)]
    return ui.card(html.H2(title), html.P(f"{note}, {ui.day(day)}", className="note top"), ui.table({"r": "", "p": "Player", "c": "", "pts": "Points"}, rows, numeric=("r", "pts")))


def layout(**_):
    return page()


@queries.cached(keep=1)
def page():
    meta = live.meta()
    champions = [{"e": dcc.Link(r["name"], href=ui.url("/tournaments", tour=r["tour"], name=r["name"], season=r["start"].year)), "t": ui.TOUR_NAMES[r["tour"]],
                  "w": ui.player_link(r["champion_id"], r["champion"]), "l": ui.player_link(r["finalist_id"], r["finalist"]), "s": r["final_score"]}
                 for r in queries.latest_champions(10)]
    upsets = [{"w": ui.player_link(r["player_id"], r["name"]), "l": ui.player_link(r["opp_id"], r["opp_name"]), "e": f"{r['event']}, {r['round']}", "s": r["score"],
               "p": ui.pct(100 * (queries.elo_chance(r["elo"], r["opp_elo"], r["tour"], r["best_of"])), 0)} for r in queries.biggest_upsets(8)]
    return html.Div([
        html.Div([
            html.H1("A Tennis Data Hub made by Jerry Cheng"),
            html.P(f"{meta['matches']:,} matches and {meta['players']:,} players, men and women, from the first Wimbledon in 1877 to this season."),
            html.Div(ui.player_picker("home", placeholder="Find any player"), className="hero-search"),
            dcc.Location(id="home-go", refresh="callback-nav"),
        ], className="hero"),
        ui.card(
            html.H2("A map of Grand Slam champions"),
            html.P("Champions sit between the Slams they won, so those with all four are in the middle. Bigger circles and thicker lines mean more titles. Click a champion for details.", className="lede"),
            ui.filters(ui.tour_switch("map-tour"), ui.field("Period", dcc.RadioItems(id="map-era", options=[{"label": "Open Era", "value": "open"}, {"label": "Since 1877", "value": "all"}],
                                                                                value="open", inline=True, className="switch"), "auto")),
            html.Div([ui.graph("map", style={"height": "640px"}), html.Div(id="map-detail", className="side")], className="with-side"), wide=True),
        html.Div([now_card("M", "Men's Top 10"), now_card("W", "Women's Top 10"),
                  ui.card(html.H2("Biggest upsets lately"), html.P("Wins the Elo ratings thought least likely, last four months", className="note top"),
                          html.Div(ui.table({"w": "Winner", "l": "Beat", "p": "Chance", "e": "At"}, upsets, numeric=("p",)), className="wrap"))], className="grid thirds"),
        ui.card(html.H2("Latest champions"), ui.table({"e": "Tournament", "t": "Tour", "w": "Champion", "l": "Runner-up", "s": "Final"}, champions)),
        ui.card(html.P(["Special thanks to my best friend Jerry Zhang for suggestions. The code is on GitHub at ",
                        html.A("JerryCG/tennis-vis", href="https://github.com/JerryCG/tennis-vis", target="_blank"), ", with a full description of what everything does."])),
    ], className="stack")


@callback(Output("home-go", "href"), Input(ui.pick("home"), "value"), prevent_initial_call=True)
def go(pid):
    return f"/player/{pid}" if pid else dash.no_update


@callback(Output("map", "figure"), Output("map-detail", "children"), Input("map-tour", "value"), Input("map-era", "value"), Input("map", "clickData"))
def draw(tour, era, click):
    pid = None
    if dash.ctx.triggered_id == "map" and click and "customdata" in click["points"][0]:
        pid = click["points"][0]["customdata"][0]
    return champions(tour, era, pid)


@queries.cached(keep=24)
def champions(tour, era, pid):
    rows = queries.slam_titles(tour, era == "open")
    mine = [r for r in rows if r["player_id"] == pid]
    if mine:
        side = [html.H3(ui.player_link(pid, mine[0]["name"])), html.P(f"{len(mine)} Grand Slam titles"),
                ui.table({"y": "", "s": "Slam", "f": "Beat"}, [{"y": r["season"], "s": r["slam"], "f": r["finalist"]} for r in mine])]
    else:
        count = {}
        for r in rows:
            count[r["player_id"], r["name"]] = count.get((r["player_id"], r["name"]), 0) + 1
        best = sorted(count.items(), key=lambda kv: (-kv[1], kv[0][1]))[:15]
        side = [html.H3(f"{len(count)} champions"), ui.table({"p": "Most titles", "n": ""}, [{"p": ui.player_link(*k), "n": n} for k, n in best], numeric=("n",))]
    return worlds.champions_map(rows, dash.get_asset_url, pid), side
