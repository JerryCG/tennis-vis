import datetime as dt
import json

import dash
from dash import Input, Output, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import career as charts
from tennisvis.charts import moving


def title(pid=None, **_):
    p = queries.player(pid) if pid else None
    return f"{p['name']} | TennisVis" if p else "Players | TennisVis"


HANDS = {"R": "Right-handed", "L": "Left-handed", "A": "With both hands"}
BACKHANDS = {"1": "one-handed backhand", "2": "two-handed backhand"}
SHORT = {"Australian Open": "AO", "Roland Garros": "RG", "Wimbledon": "Wimb.", "US Open": "US"}


def active(p):
    return bool(p["last_season"]) and p["last_season"] >= dt.date.today().year - 1


def plays(p):
    text = ", ".join(x for x in (HANDS.get(p["hand"]), BACKHANDS.get(str(p["backhand"]))) if x)
    return text[:1].upper() + text[1:]


def career_years(p):
    if not p["first_season"]:
        return ""
    return f"since {p['first_season']}" if active(p) else str(p["first_season"]) if p["first_season"] == p["last_season"] else f"{p['first_season']} to {p['last_season']}"


def band(p):
    """The top of the player card: flag, name, facts, and where to go next."""
    pid, years = p["player_id"], ui.age(p["dob"])
    facts = {"Age": years if years and years < 60 and active(p) else None,
             "Born": ui.day(p["dob"]) + (f", {p['birthplace']}" if p["birthplace"] else "") if p["dob"] else None,
             "Height": f"{p['height']} cm" if p["height"] else None, "Plays": plays(p), "Turned pro": p["turned_pro"]}
    longest = max(len(w) for w in p["name"].split())
    return html.Div([ui.trail("/players"), html.Div([
        html.Img(src=f"/assets/flags/{p['ioc']}.svg", alt="", className="pl-flag", width=176, height=176) if p["ioc"] else html.Div("".join(w[0] for w in p["name"].split()[:3]), className="pl-flag none", **{"aria-hidden": "true"}),
        html.Div([html.H1(p["name"], style={"--len": max(longest, 6)}),
                  html.P(f"{ui.flag_name(p['ioc'])}, {ui.TOUR_NAMES[p['tour']].lower()}’s tennis {career_years(p)}".strip(), className="pl-who")], className="pl-name"),
        html.Dl([html.Div([html.Dt(k), html.Dd(v)]) for k, v in facts.items() if v], className="pl-facts"),
        html.Div([dcc.Link("Head to Head", href=ui.url("/h2h", a=pid), className="pl-go first"), dcc.Link("All matches", href=ui.url("/records", player=pid), className="pl-go"),
                  dcc.Link("Compare statistics", href=ui.url("/stats", players=pid), className="pl-go"), html.Button("Find another player", className="find pl-go")], className="pl-links"),
    ], className="pl-card")], className="court pl-band")


def before_lists(p):
    """Did the career start before there were ranking lists?"""
    return bool(p["first_season"]) and p["first_season"] < charts.LISTS[p["tour"]]


def place(n, tour):
    """What a number of weeks at No. 1 means in history."""
    return ("The most" if n == 1 else f"{ {2: 'Second', 3: 'Third'}[n]} most" if n <= 3 else f"No. {n}") + f" of all {ui.TOUR_NAMES[tour].lower()} since {charts.LISTS[tour]}"


def big(value):
    """A tile's number, as large as its length allows."""
    return html.Span(str(value), style={"--n": len(str(value))})


def tiles(p, won, slams):
    pid = p["player_id"]
    deepest = max((r["depth"] for r in slams.values()), default=0)
    now = {"official": "Official list of 8 June 2026", "observed": "Seen in his latest matches" if p["tour"] == "M" else "Seen in her latest matches", "estimated": "Estimated from results"}.get(p["rank_kind"])
    out = []
    if p["rank_now"]:
        out.append(ui.tile("Ranking now", big(ui.rank_text(p["rank_now"], p["rank_kind"])), now))
    if p["best_rank"]:
        out.append(ui.tile("Best ranking", big(p["best_rank"]), ui.day(p["best_rank_date"]) + (f". Lists began in {charts.LISTS[p['tour']]}" if before_lists(p) else ". Official lists to 8 June 2026" if p["rank_now"] and p["rank_now"] < p["best_rank"] else "")))
    weeks = {w["player_id"]: w["official"] for w in queries.weeks_at_top(p["tour"])}
    mine = weeks.get(pid)
    if mine:
        out.append(ui.tile("Weeks at No. 1", big(mine), place(1 + sum(n > mine for n in weeks.values()), p["tour"]) + (". Official lists to 8 June 2026" if active(p) else "")))
    split = [f"{sum(t['tier'] == 'G' and t['name'] == s for t in won)}\u00a0{short}" for s, short in SHORT.items() if any(t["tier"] == "G" and t["name"] == s for t in won)]
    out += [ui.tile("Grand Slams", big(p["slams"]), ", ".join(split) or (f"Best result: {list(charts.FULL.values())[deepest - 1]}" if deepest else "Titles")), ui.tile("Titles", big(p["titles"]), "At tour level" + ("" if not won else f", {won[0]['season']} to {won[-1]['season']}" if won[0]["season"] < won[-1]["season"] else f", {won[0]['season']}"))]
    if p["wins"] + p["losses"]:
        out.append(ui.tile("Won-lost", big(ui.record(p["wins"], p["losses"])), f"{ui.pct(100 * p['wins'] / (p['wins'] + p['losses']))} at tour level"))
    elif p["all_wins"] + p["all_losses"]:
        out.append(ui.tile("Won-lost", big(ui.record(p["all_wins"], p["all_losses"])), "At all levels below the tour"))
    if p["elo"]:
        out.append(ui.tile("Elo rating" if active(p) else "Last Elo rating", big(p["elo"]), f"Best {p['elo_peak']}, {ui.day(p['elo_peak_date'])}" if p["elo_peak"] else None))
    return html.Div(out, className="tiles pl-tiles")


def tip(title, *rows, note=None):
    """The site's tooltip for plain HTML. The small script below shows it."""
    return {"data-tip": json.dumps({"title": title, "rows": [["", r] for r in rows if r], "note": note}, ensure_ascii=False)}


def tally(rows):
    """{key: first day, last day, won, lost} from (key, day, status, won) rows. Counting in one pass is far quicker than cutting the wide frame for every season."""
    out = {}
    for key, day, status, won in rows:
        r = out.setdefault(key, [day, day, 0, 0])
        r[0], r[1] = min(r[0], day), max(r[1], day)
        if status != "W/O":
            r[2 if won else 3] += 1
    return out


def days(r):
    """The first and last day of some matches, for a link to exactly those. A season is not a calendar year: many began in December."""
    return {"start": f"{r[0]:%Y-%m-%d}", "end": f"{r[1]:%Y-%m-%d}"}


def slam_table(f, p, got):
    """Best result at each Slam in each season, champions in the colour of the Slam."""
    if not got:
        return None
    pid, seasons = p["player_id"], [y for _, y in got]
    held = {(r["slam"], r["season"]) for r in queries.slam_titles(p["tour"], False)}
    years, newest = range(min(seasons), max(seasons) + 1), max(y for _, y in held)
    g = f.loc[f.tier == "G", ["event", "season", "day", "status", "won"]]
    runs, total = tally(zip(zip(g.event, g.season, strict=True), g.day, g.status, g.won, strict=True)), tally(zip(g.event, g.day, g.status, g.won, strict=True))
    body = []
    for slam, key in charts.SLAMS.items():
        cells = []
        for y in years:
            r = got.get((slam, y))
            if not r:
                cells.append(html.Td(className="off", **tip(f"{slam} {y}", "Did not play" if (slam, y) in held else "Not played yet" if y > newest or (y == newest and y == dt.date.today().year) else "Not held")))
                continue
            how = "Won by walkover against" if r["won"] and r["status"] == "W/O" else "Beat" if r["won"] else "Withdrew before playing" if r["status"] == "W/O" else "Lost to"
            cells.append(html.Td(dcc.Link(r["name"], href=ui.url("/records", player=pid, event=slam, **days(runs[slam, y]))), className=f"win {key}" if r["name"] == "W" else f"d{r['depth']}",
                                 **tip(f"{slam} {y}: {charts.FULL[r['name']]}", f"{how} {r['opponent']}" if r["opponent"] else None, note=r["score"])))
        cells += [html.Td(sum(r["name"] == "W" for (s, _), r in got.items() if s == slam) or "–", className="sum first"), html.Td(ui.record(*total.get(slam, (0, 0, 0, 0))[2:]), className="sum")]
        body.append(html.Tr([html.Th(slam, scope="row"), *cells]))
    head = html.Tr([html.Th("", scope="col"), *[html.Th(str(y), scope="col") for y in years], html.Th("Titles", scope="col", className="sum first"), html.Th("Won-lost", scope="col", className="sum")])
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)]), className="pl-slams", tabIndex=0, role="group", **{"aria-label": "Grand Slam results by season"})


def sets(score):
    """A score that breaks only between sets, never inside one."""
    return [part for one in (score or "").split() for part in (html.Span(one, className="pl-set"), " ")]


def seasons_table(f, ranks, titles):
    last = {d.year: (r, k) for d, r, k in zip(ranks.date, ranks["rank"], ranks.kind, strict=True)} if len(ranks) else {}
    rows, g = [], f.loc[f.tier.isin(queries.TOUR), ["season", "surface", "day", "status", "won"]]
    whole, parts = tally(zip(g.season, g.day, g.status, g.won, strict=True)), tally(zip(zip(g.season, g.surface, strict=True), g.day, g.status, g.won, strict=True))
    for season in sorted(whole, reverse=True):
        w, lost = whole[season][2:]
        won = [t["name"] for t in titles if t["season"] == season]
        split = {s: ui.record(*r[2:]) for (y, s), r in parts.items() if y == season and isinstance(s, str) and r[2] + r[3]}
        rows.append({"y": dcc.Link(str(season), href=ui.url("/records", player=f.player_id.iloc[0], **days(whole[season]))), "r": ui.record(w, lost),
                     "p": ui.pct(100 * w / (w + lost) if w + lost else None, 0), "k": ui.rank_text(*last[season]) if season in last else "", "t": len(won) or "", "w": ", ".join(won)} | split)
    present = [s for s in ("Hard", "Clay", "Grass", "Carpet") if any(s in r for r in rows)]
    return ui.table({"y": "Season", "r": "Won-lost", "p": "Won"} | ({"k": "Last ranking"} if last else {}) | {s: s for s in present} | {"t": "Titles", "w": ""}, rows, numeric=("r", "p", "k", "t", *present))


def rate_bars(rows):
    """Share of matches won: one line for each surface and for the big matches, with the record at the end."""
    return html.Ol([html.Li([html.Span(name), html.Div([html.I(style={"width": f"{share:.1f}%"}), html.B(f"{share:.0f}%", className="low" if share < 30 else "mid" if share < 56 else None)], style={"--share": f"{share:.1f}", "--c": f"var({color})"}), html.Span(record)],
                            **tip(name, f"{share:.1f}% of matches won", f"Won-lost {record}")) for name, share, record, color in rows], className="pl-rates pl-grow", style={"maxHeight": f"{56 * len(rows)}px"})


def recent(f):
    """The latest matches, two lines each, so nothing needs to scroll sideways."""
    out = []
    for r in f.iloc[::-1].head(10).to_dict("records"):
        text = [x for x in (r["event"], r["round"]) if isinstance(x, str) and x]
        where = [", ".join(text), html.Span(f", {r['surface'].lower()}" if isinstance(r["surface"], str) else "", className="pl-surface"), ", " if text else "", html.Span(ui.day(r["day"]))]
        rank = [html.Span(f"No. {int(r['opp_rank'])}", className="hint")] if r["opp_rank"] == r["opp_rank"] and r["opp_rank"] is not None else []
        out.append(html.Li([ui.flag(r["opp_ioc"] if isinstance(r["opp_ioc"], str) else None), html.Div([ui.player_link(r["opp_id"], r["opp_name"]), *rank], className="pl-opp"), html.Div(where, className="pl-where"),
                            html.Div([html.Span("Won" if r["won"] else "Lost", className="won" if r["won"] else "lost"), html.Span(r["score"] if isinstance(r["score"], str) else "", className="pl-score")], className="pl-result")]))
    return html.Ol(out, className="pl-matches")


def layout(pid=None, **_):
    return page(pid)


TIPS = html.Div(id="pl-tips", hidden=True)


@queries.cached(keep=6)
def page(pid):
    p = queries.player(pid) if pid else None
    if not p:
        return html.Div([html.Div([ui.trail("/players"), html.H1("Player not found"), html.P("Search for a name instead.", className="lede"), finder()], className="court"), html.Div(entrances(), className="grid")], className="stack")
    f = queries.career(pid)
    tour = f[f.tier.isin(queries.TOUR)]
    won = queries.titles_of(pid)
    ranks = queries.rank_history(pid)
    got = charts.slam_results(f)
    slams = slam_table(f, p, got)
    by_year = charts.titles_by_season(won, int(f.season.min()), int(f.season.max())) if len(f) else None
    rates, line, elo, met = charts.win_rates(tour, charts.LISTS[p["tour"]] if before_lists(p) else None), charts.rank_line(ranks), charts.elo_lines({p["name"]: f}, p["elo_peak_date"]), charts.rivals(f, pid)
    half = {}       # cards of half the width, in pairs
    chart = {"flex": "1 1 360px", "minHeight": "360px"}      # as high as the card beside it
    if by_year:
        half["titles"] = ui.card(html.H2("Titles by season"), ui.graph(figure=by_year, style=chart),
                                 ui.table_view({"d": "Date", "e": "Tournament", "l": "Level", "s": "Surface", "f": "Beat", "c": "Score"},
                                               [{"d": ui.day(t["start"]), "e": dcc.Link(t["name"], href=ui.url("/tournaments", tour=p["tour"], name=t["name"], season=t["season"])), "l": t["label"], "s": t["surface"],
                                                 "f": ui.player_link(t["finalist_id"], t["finalist"]), "c": sets(t["final_score"])} for t in reversed(won)], label=f"List of {len(won)} titles" if len(won) > 1 else "The title"))
    if rates:
        half["rates"] = ui.card(html.H2("Matches won"), html.P("Tour level, with won-lost at the end", className="note top"), rate_bars(rates))
    if line:
        half["ranking"] = ui.card(html.H2("Ranking"), ui.graph(figure=line, style=chart),
                                  html.P("Dotted: estimated from match results. The official lists end on 8 June 2026.", className="note") if (ranks.kind != "official").any() else None)
    if elo:
        half["elo"] = ui.card(html.H2("Elo rating"), ui.graph(figure=elo, style=chart), html.P(["Strength after every match. ", dcc.Link("How Elo works", href="/elo")], className="note"))
    if len(f):
        half["latest"] = ui.card(html.H2("Latest matches" if active(p) else "Last matches"), recent(f))
    if met:
        half["rivals"] = ui.card(html.H2("Most-played opponents"), ui.live("bars", data=met, height=48 * len(met["rows"]) + 30, label=f"The opponents {p['name']} met most, with wins and losses"),
                                 html.P("Choose a name to see every meeting.", className="note"))
    if len(half) % 2:       # nobody stands alone: the Elo chart, or else the last card, takes the whole width
        half["elo" if "elo" in half else list(half)[-1]].className = "card wide"
    cards = [ui.card(html.H2("Grand Slam results"), slams, wide=True) if slams else None, *half.values(),
             ui.card(html.H2("Season by season"), html.Div(seasons_table(f, ranks, won), className="tall pl-seasons"), wide=True) if len(tour) else None]
    return html.Div([band(p), tiles(p, won, got), html.Div(cards, className="grid pl-grid"), TIPS], className="stack")


# ---- /players ----

def finder():
    return html.Button([html.Span("Find a player"), html.Kbd("/")], className="find hero-find pl-find")


def top_list(tour):
    """The newest ranking, ten names."""
    day = queries.list_dates(tour)[-1]
    rows = queries.ranking(tour, day, 10)
    guess = any(r["kind"] == "estimated" for r in rows)
    return ui.card(html.H2(f"{ui.TOUR_NAMES[tour]}’s Top 10"), html.P(f"{'Estimated from results' if guess else 'Official list'}, {ui.day(day)}", className="note top"),
                   html.Ol([html.Li([html.B(r["rank"]), ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"]), html.Span(f"{r['points']:,} points" if r["points"] else "", className="hint")]) for r in rows], className="pl-top"))


def champions(tour):
    count = {}
    for r in queries.slam_titles(tour, False):
        c = count.setdefault(r["player_id"], {"player_id": r["player_id"], "name": r["name"], "ioc": r["ioc"], "n": 0, "first": r["season"], "last": r["season"]})
        c["n"], c["last"] = c["n"] + 1, r["season"]
    rows = sorted(count.values(), key=lambda c: (-c["n"], c["last"]))
    data = moving.bars(rows, "n", slot=moving.LEVELS["G"][1], step=40, show=10, tip=lambda c: [["Grand Slam titles", str(c["n"])], ["", f"{c['first']} to {c['last']}"]])
    return ui.card(html.H2(f"{ui.TOUR_NAMES[tour]} with the most Grand Slams"), html.P("Singles titles since 1877", className="note top"), ui.live("bars", data=data, height=40 * len(data["rows"]), label="Players with the most Grand Slam titles"))


def entrances():
    return [top_list("M"), top_list("W"), champions("M"), champions("W")]


@queries.cached(keep=1)
def index():
    return html.Div([html.Div([ui.trail("/players"), html.H1("Players"), html.P("Results, rankings, titles and rivals of every player, men and women, since 1877.", className="lede"), finder()], className="court"),
                     html.Div(entrances(), className="grid")], className="stack")


dash.register_page(__name__, path_template="/player/<pid>", name="Player", title=title, layout=layout)
dash.register_page("players", path="/players", name="Players", title="Players | TennisVis", layout=lambda **_: index())

# For the plain HTML of these pages: lets .pl-grow bars grow when they come on screen, and shows data-tip on mouse and keyboard.
clientside_callback("""() => {
    const TV = window.TV, none = window.dash_clientside.no_update;
    if (window.IntersectionObserver && !(TV && TV.reduced())) {
        const eye = new IntersectionObserver(all => all.forEach(x => { if (x.isIntersecting) { eye.unobserve(x.target); x.target.classList.remove('wait'); } }), {threshold: .2});
        document.querySelectorAll('.pl-grow').forEach(el => { el.classList.add('wait'); void el.offsetWidth; eye.observe(el); });
    }
    return none;
}""", Output("pl-tips", "title"), Input("pl-tips", "id"))
