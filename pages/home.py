import dash
from dash import Input, Output, State, clientside_callback, dcc, html

from tennisvis import feeds, live, queries, ui
from tennisvis.charts import moving, network  # noqa: F401  (network registers its feed)

dash.register_page(__name__, path="/", name="Home", title="TennisVis: tennis careers in charts")

ROUNDS = {"F": "final", "SF": "semi-final", "QF": "quarter-final", "RR": "group stage", "R16": "last 16", "R32": "last 32", "R64": "last 64", "R128": "first round", "BR": "third-place match"}


def layout(tour=None, era=None, **_):
    return page(tour if tour in ui.TOUR_NAMES else "M", era if era == "all" else "open")


def top_card(tour, title):
    """The ten best as bars. Men's lists after the last official one are estimates and say so."""
    through = live.meta()["through"][tour]
    estimated = through.get("estimated ranking") if tour == "M" else None
    day = estimated or through["ranking"]
    rows = queries.ranking(tour, queries.nearest_list(tour, ui.as_date(day)), 10)
    data = moving.bars([r for r in rows if r["points"]], "points", slot=1 if tour == "M" else 3, step=40, numbered=True, tip=lambda r: [["points", f"{r['points']:,}"], ["Elo rating", f"{r['elo']:.0f}" if r["elo"] else "–"]])
    return ui.card(html.H2(title), html.P(f"{'Estimated from results' if estimated else 'Official list'}, {ui.day(day)}. Points in the last 12 months.", className="note top"),
                   ui.live("bars", data=data, height=400, label=f"{title}, ranking points"), dcc.Link("Rankings through the years", href=ui.url("/dynamics", tour=tour), className="home-more"))


def chance(r):
    return queries.elo_chance(r["elo"], r["opp_elo"], r["tour"], r["best_of"])


def upset(r, who):
    return html.Li([html.B(ui.pct(100 * chance(r), 0)), html.Div([
        html.Div([ui.flag(who.get(r["player_id"])), ui.player_link(r["player_id"], r["name"]), html.Span(" beat "), html.Span([ui.flag(who.get(r["opp_id"])), ui.player_link(r["opp_id"], r["opp_name"])], className="home-keep")]),
        html.P([f"{r['event']}, {ROUNDS.get(r['round'], r['round'])}, ", html.Span(r["score"], className="home-score")])])])


def champion(r):
    return html.Li([ui.flag(r["ioc"]), html.Div([
        ui.player_link(r["champion_id"], r["champion"]),
        html.P(["beat ", ui.player_link(r["finalist_id"], r["finalist"]), " ", html.Span(r["final_score"], className="home-score")] if r["finalist"] else r["final_score"])]),
        html.Div([dcc.Link(r["name"], href=ui.url("/tournaments", tour=r["tour"], name=r["name"], season=r["start"].year)), html.P(ui.TOUR_NAMES[r["tour"]])], className="home-event")])


@queries.cached(keep=4)
def page(tour, era):
    meta = live.meta()
    start = {t: queries.slam_titles(t, False)[0]["season"] for t in ui.TOUR_NAMES}
    upsets, latest = queries.biggest_upsets(8), queries.latest_champions(8)
    flags = {i: p["ioc"] for i, p in queries.players([x for r in upsets for x in (r["player_id"], r["opp_id"])]).items()}
    urls = {t + e: feeds.url("network", tour=t, era=e) for t in ui.TOUR_NAMES for e in ("open", "all")}
    return html.Div([
        html.Div([
            html.Div("TennisVis", className="title"),
            html.H1("A Tennis Data Hub made by Jerry Cheng"),
            html.P(f"{meta['matches']:,} matches and {meta['players']:,} players, men and women, from the first Wimbledon in 1877 to this season.", className="lede"),
            html.Button([html.Span("Find any player"), html.Kbd("/")], className="hero-find find"),
        ], className="court hero home-hero"),
        ui.card(
            html.Div([
                html.Div([html.H2("A network of Grand Slam champions"),
                          html.P("Champions sit between the Slams they won. Bigger dots and thicker lines mean more titles. Click one, or press play.", className="lede")]),
                html.Div([
                    html.Div(dcc.RadioItems(id="net-tour", options=[{"label": v, "value": k} for k, v in ui.TOUR_NAMES.items()], value=tour, inline=True, className="switch"), role="group", **{"aria-label": "Tour"}),
                    html.Div(dcc.RadioItems(id="net-era", options=eras(start[tour]), value=era, inline=True, className="switch"), role="group", **{"aria-label": "Period"}),
                ], className="home-choice"),
            ], className="home-top"),
            dcc.Store(id="net-urls", data={"urls": urls, "eras": {t: eras(y) for t, y in start.items()}}),
            ui.live("network", src=urls[tour + era], height=720, id="network", label="Network of Grand Slam champions and the Slams they won"), wide=True),
        html.Div([top_card("M", "Men's Top 10"), top_card("W", "Women's Top 10")], className="grid"),
        html.Div([
            ui.card(html.H2("Biggest upsets lately"), html.P("The chance the Elo ratings gave the winner, last four months.", className="note top"), html.Ul([upset(r, flags) for r in sorted(upsets, key=chance)], className="home-list upsets")),
            ui.card(html.H2("Latest champions"), html.P("The newest finals of both tours.", className="note top"), html.Ul([champion(r) for r in latest], className="home-list")),
        ], className="grid"),
        html.P(["Special thanks to my best friend Jerry Zhang for suggestions. The code is on GitHub at ",
                html.A("JerryCG/tennis-vis", href="https://github.com/JerryCG/tennis-vis", target="_blank"), ", with a full description of what everything does."], className="home-thanks"),
    ], className="stack")


def eras(first):
    return [{"label": "Open Era", "value": "open"}, {"label": f"Since {first}", "value": "all"}]


clientside_callback(        # the address keeps the choices, so a link or the back button brings them back
    """(tour, era, d) => {
        const q = [tour !== 'M' && 'tour=' + tour, era !== 'open' && 'era=' + era].filter(Boolean).join('&');
        if (location.pathname === '/') TV.note('/' + (q && '?' + q) + location.hash);
        return [d.urls[tour + era], d.eras[tour]];
    }""", Output("network", "data-src"), Output("net-era", "options"),
                    Input("net-tour", "value"), Input("net-era", "value"), State("net-urls", "data"), prevent_initial_call=True)
