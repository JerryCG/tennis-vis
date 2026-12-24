import datetime as dt

import dash
from dash import Input, Output, callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import career as charts
from tennisvis.charts import compare


def title(pid=None, **_):
    p = queries.player(pid) if pid else None
    return f"{p['name']} | TennisVis" if p else "Players | TennisVis"


HANDS = {"R": "right-handed", "L": "left-handed", "A": "ambidextrous"}
BACKHANDS = {"1": "one-handed backhand", "2": "two-handed backhand"}


def about(p):
    bits = [ui.flag_name(p["ioc"])]
    if p["dob"]:
        years = ui.age(p["dob"])
        bits.append(f"born {ui.day(p['dob'])}" + (f" in {p['birthplace']}" if p["birthplace"] else "") + (f" (age {years})" if years < 60 and p["last_season"] and p["last_season"] >= dt.date.today().year - 1 else ""))
    if p["height"]:
        bits.append(f"{p['height']} cm")
    bits += [HANDS[p["hand"]]] if p["hand"] in HANDS else []
    bits += [BACKHANDS[str(p["backhand"])]] if str(p["backhand"]) in BACKHANDS else []
    if p["turned_pro"]:
        bits.append(f"turned pro in {p['turned_pro']}")
    return ", ".join(b for b in bits if b)


def tiles(p):
    now = {"official": "official list, 8 June 2026", "observed": "seen in results", "estimated": "estimated from results"}.get(p["rank_kind"])
    share = 100 * p["wins"] / (p["wins"] + p["losses"]) if p["wins"] + p["losses"] else None
    out = []
    if p["rank_now"]:
        out.append(ui.tile("Ranking now", ui.rank_text(p["rank_now"], p["rank_kind"]), now))
    if p["best_rank"]:
        out.append(ui.tile("Best ranking", p["best_rank"], ui.day(p["best_rank_date"])))
    weeks = {w["player_id"]: w["n"] for w in queries.weeks_at_top(p["tour"], 200)}.get(p["player_id"])
    if weeks:
        out.append(ui.tile("Weeks at No. 1", weeks))
    out += [ui.tile("Titles", p["titles"], "tour level"), ui.tile("Grand Slams", p["slams"]), ui.tile("Won-lost", ui.record(p["wins"], p["losses"]), f"{ui.pct(share)} at tour level")]
    if p["elo"]:
        out.append(ui.tile("Elo rating", f"{p['elo']:,}", f"best {p['elo_peak']:,}, {ui.day(p['elo_peak_date'])}" if p["elo_peak"] else None))
    return html.Div(out, className="tiles")


def seasons_table(f):
    rows = []
    for season, g in sorted(f[f.tier.isin(queries.TOUR)].groupby("season"), reverse=True):
        real = g[g.status != "W/O"]
        won = g[g.won & (g["round"] == "F") & (g.tier != "D")]
        split = {s: ui.record(h.won.sum(), (~h.won).sum()) for s, h in real.groupby("surface")}
        rows.append({"y": dcc.Link(str(season), href=ui.url("/records", player=g.player_id.iloc[0], start=f"{season}-01-01", end=f"{season}-12-31")), "r": ui.record(real.won.sum(), (~real.won).sum()),
                     "p": ui.pct(100 * real.won.mean() if len(real) else None, 0), "t": len(won) or "", "w": ", ".join(won.event)} | split)
    present = [s for s in ("Hard", "Clay", "Grass", "Carpet") if any(s in r for r in rows)]
    return ui.table({"y": "Season", "r": "Won-lost", "p": ""} | {s: s for s in present} | {"t": "Titles", "w": ""}, rows, numeric=("r", "p", "t", *present))


def rivals_table(f, pid):
    real = f[f.status != "W/O"]
    rows = []
    for opp, g in real.groupby("opp_id"):
        rows.append((len(g), int(g.won.sum()), opp, g.opp_name.iloc[0], g.day.max()))
    rows.sort(key=lambda r: (-r[0], -r[1]))
    return ui.table({"o": "Opponent", "n": "Matches", "r": "Won-lost", "l": "Last met", "h": ""},
                    [{"o": ui.player_link(o, name), "n": n, "r": ui.record(w, n - w), "l": ui.day(last), "h": dcc.Link("Compare", href=ui.url("/h2h", a=pid, b=o))} for n, w, o, name, last in rows[:12]], numeric=("n", "r"))


def recent_table(f):
    rows = [{"d": ui.day(r["day"]), "e": r["event"], "s": r["surface"], "r": r["round"], "w": html.Span("Won" if r["won"] else "Lost", className="won" if r["won"] else "lost"), "o": ui.player_link(r["opp_id"], r["opp_name"]), "c": r["score"]}
            for r in f.iloc[::-1].head(12).to_dict("records")]
    return ui.table({"d": "Date", "e": "Tournament", "s": "Surface", "r": "Round", "w": "", "o": "Opponent", "c": "Score"}, rows)


def layout(pid=None, **_):
    return page(pid)


@queries.cached(keep=6)
def page(pid):
    p = queries.player(pid) if pid else None
    top = html.Div([ui.filters(ui.field("Player", ui.player_picker("go", p["player_id"] if p else None), "wide")), dcc.Location(id="player-go", refresh="callback-nav")])
    if not p:
        return html.Div([ui.heading("Player not found", "Search for a name instead."), top], className="stack")
    f = queries.career(pid)
    links = html.P([dcc.Link("All matches", href=ui.url("/records", player=pid)), " · ", dcc.Link("Compare statistics", href=ui.url("/stats", players=pid)), " · ", dcc.Link("Head to head", href=ui.url("/h2h", a=pid))], className="links")
    won = queries.titles_of(pid)
    slams = charts.slam_timeline(f)
    by_year = charts.titles_by_season(won, int(f.season.min()), int(f.season.max())) if len(f) else None
    split = charts.surface_split(f[f.tier.isin(queries.TOUR)])
    ranks = queries.rank_history(pid)
    cards = []
    if slams:
        cards.append(ui.card(html.H2("Grand Slam results"), html.Div(ui.graph(figure=slams, style={"height": "250px", "minWidth": f"{130 + 36 * len(slams.data[0].x)}px"}), className="scroll", tabIndex=0), wide=True))
    if len(ranks):
        cards.append(ui.card(html.H2("Ranking"), ui.graph(figure=compare.rank_lines({p["name"]: ranks}), style={"height": "420px"}),
                             html.P("Dotted: estimated from match results.", className="note") if (ranks.kind != "official").any() else None))
    if f.elo_after.notna().any():
        cards.append(ui.card(html.H2("Elo rating"), ui.graph(figure=compare.elo_lines({p["name"]: f}), style={"height": "420px"}), html.P(["Strength after every match. ", dcc.Link("How Elo works", href="/elo")], className="note")))
    if by_year:
        cards.append(ui.card(html.H2("Titles by season"), ui.graph(figure=by_year, style={"height": "340px"}),
                             ui.table_view({"d": "Date", "e": "Tournament", "l": "Level", "s": "Surface", "f": "Beat", "c": "Score"},
                                           [{"d": ui.day(t["start"]), "e": t["name"], "l": t["label"], "s": t["surface"], "f": ui.player_link(t["finalist_id"], t["finalist"]), "c": t["final_score"]} for t in reversed(won)], label="List of titles")))
    if split:
        cards.append(ui.card(html.H2("Win percentage by surface"), ui.graph(figure=split, style={"height": f"{split.layout.height}px"}), html.P("Tour-level matches", className="note")))
    if len(f):
        cards += [ui.card(html.H2("Most-played opponents"), rivals_table(f, pid)), ui.card(html.H2("Latest matches"), recent_table(f)), ui.card(html.H2("Season by season"), html.Div(seasons_table(f), className="tall"), wide=True)]
    return html.Div([top, html.Div([html.H1(p["name"]), html.P(about(p), className="lede"), links], className="heading"), tiles(p), html.Div(cards, className="grid")], className="stack")


def index(**_):
    """/players opens on the current No. 1."""
    best = queries.ranking("M", queries.list_dates("M")[-1], 1)[0]
    return layout(best["player_id"])


dash.register_page(__name__, path_template="/player/<pid>", name="Player", title=title, layout=layout)
dash.register_page("players", path="/players", name="Players", title="Players | TennisVis", layout=index)


@callback(Output("player-go", "href"), Input(ui.pick("go"), "value"), prevent_initial_call=True)
def go(pid):
    return f"/player/{pid}" if pid else dash.no_update
