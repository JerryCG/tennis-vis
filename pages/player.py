import datetime as dt
import itertools
import json

import dash
import pandas as pd
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import live, queries, ui
from tennisvis.charts import career as charts
from tennisvis.charts import moving


def title(pid=None, **_):
    p = queries.player(pid) if pid else None
    return f"{p['name'] if p else 'Player not found'} | 果子狸のTennisVis"


HANDS = {"R": "Right-handed", "L": "Left-handed", "A": "With both hands"}
BACKHANDS = {"1": "one-handed backhand", "2": "two-handed backhand"}
SHORT = {"Australian Open": "AO", "Roland Garros": "RG", "Wimbledon": "Wimb.", "US Open": "US"}
FEW = 20        # a career of so many matches is shown as a list, without charts
ALL = "All matches"     # one name for the way to every match of the player


# ---- the head ----

def plays(p):
    text = ", ".join(x for x in (HANDS.get(p["hand"]), BACKHANDS.get(str(p["backhand"]))) if x)
    return text[:1].upper() + text[1:]


def years(p):
    """Men's tennis since 2003."""
    first, last = p["first_season"], p["last_season"]
    if not first:
        return f"{ui.TOUR_NAMES[p['tour']]}’s tennis"
    pro = p["turned_pro"]
    return (f"{ui.TOUR_NAMES[p['tour']]}’s tennis " + (f"since {first}" if queries.playing(p) else f"in {first}" if first == last else f"{first} to {last}") + (f", professional from {pro}" if pro and pro != first else ""))


def born(p):
    if not p["dob"]:
        return None
    old = ui.age(p["dob"])
    place = (p["birthplace"] or "").removesuffix(f", {ui.flag_name(p['ioc'])}")
    text = f"born {ui.day(p['dob'])}" + (f" in {place}" if place else "")
    return f"{old} years old, {text}" if queries.playing(p) and old < 60 else text[:1].upper() + text[1:]


def band(p, links=True):
    """The top of a profile: flag, name, facts, and the ways on that this player fills in."""
    pid = p["player_id"]
    country = dcc.Link(ui.flag_name(p["ioc"]), href=ui.url("/players", tour=p["tour"], country=p["ioc"])) if p["ioc"] else None
    facts = [(country, "short"), (born(p), None), (f"{p['height']} cm" if p["height"] else None, "short"), (plays(p), None), (years(p), None)]
    longest = max(len(w) for w in p["name"].split())
    return html.Div([ui.trail("/players"), html.Div([
        html.Img(src=f"/assets/flags/{p['ioc']}.svg", alt="", className="pl-flag", width=100, height=100) if p["ioc"] else html.Div("".join(w[0] for w in p["name"].split()[:3]), className="pl-flag none", **{"aria-hidden": "true"}),
        html.H1(p["name"], style={"--len": max(longest, 6), "--all": len(p["name"])}),
        html.Ul([html.Li(x, className=size) for x, size in facts if x], className="pl-facts"),
        html.Div([dcc.Link("Head to Head", href=ui.url("/h2h", a=pid), className="pl-go first"), dcc.Link(ALL, href=ui.url("/records", player=pid, level=None if on_tour(p) else "all"), className="pl-go"),
                  dcc.Link("Compare", href=ui.url("/stats", players=pid), className="pl-go", title="Compare statistics with other players")], className="pl-links") if links else None,
    ], className="pl-top")], className="court pl-band")


def on_tour(p):
    """Were at least half of the matches at tour level? If not, the page counts all levels."""
    return 2 * (p["wins"] + p["losses"]) >= p["all_wins"] + p["all_losses"]


def before_lists(p):
    """Did the career start before our first ranking list?"""
    return bool(p["first_season"]) and p["first_season"] < charts.LISTS[p["tour"]]


def lists_missing(p):
    """Did the career start before our lists, although the tour had some? Women have been ranked since 1975, men since 1973, the year of our first list."""
    return p["tour"] == "W" and before_lists(p)


def since_first(day, tour):
    """Is this the day of our first list? Then the place may be much older."""
    return pd.Timestamp(day) == pd.Timestamp(queries.list_dates(tour)[0])


def big(value):
    """A tile's number, as large as its length allows."""
    return html.Span(str(value), style={"--n": len(str(value))})


def tiles(p, won, slams):
    """The numbers that define a career, at most five. Nothing that is zero."""
    out, tour = [], p["tour"]
    if p["slams"]:
        split = [f"{n}\u00a0{short}" for s, short in SHORT.items() if (n := sum(t["tier"] == "G" and t["name"] == s for t in won))]
        out.append(ui.tile("Grand Slams", big(p["slams"]), ", ".join(split)))
    if p["titles"]:
        first, last = won[0]["season"], won[-1]["season"]
        out.append(ui.tile("Titles", big(p["titles"]), f"Tour level, {first} to {last}" if first < last else f"Tour level, {first}"))
    since, weeks = f" since {charts.LISTS[tour]}", {w["player_id"]: w for w in queries.weeks_at_top(tour)}
    if (mine := weeks.get(p["player_id"])) and mine["official"]:
        n, cut = 1 + sum(w["official"] > mine["official"] for w in weeks.values()), lists_missing(p) and since_first(mine["since"], tour)
        out.append(ui.tile("Weeks at No. 1" + (since if cut else ""), big(mine["official"]), "Older lists are missing" if cut else ("Most" if n == 1 else f"No. {n}") + since + (f", and {mine['guess']} estimated" if mine["guess"] else "")))
    if p["best_rank"]:
        day, h = ui.day(p["best_rank_date"]), queries.rank_history(p["player_id"])
        better = ((h.kind != "official") & ((h["rank"] < p["best_rank"]) | (h["rank"] == p["best_rank"]) & (h.date < str(p["best_rank_date"])))).any()          # an estimated week was as good
        cut = lists_missing(p) and (p["best_rank"] > 1 or since_first(p["best_rank_date"], tour))      # who first led later was never better
        out.append(ui.tile("Best ranking" + (since if cut else ""), big(p["best_rank"]), f"{day}, older lists are missing" if cut else f"{day}, rankings began in {charts.LISTS[tour]}" if before_lists(p) and p["best_rank"] > 1 else f"On the official lists, {day}" if better else day))
    w, lost = (p["wins"], p["losses"]) if on_tour(p) else (p["all_wins"], p["all_losses"])
    if w + lost:
        out.append(ui.tile("Won-lost", big(ui.record(w, lost)), ("At tour level" if w + lost < 5 else f"{ui.pct(100 * w / (w + lost))} at tour level") if on_tour(p) else "All levels" + (f", {ui.record(p['wins'], p['losses'])} on the tour" if p["wins"] + p["losses"] else "")))
    if not p["slams"] and slams:
        depth = max(r["depth"] for r in slams.values())
        said, at = list(charts.FULL.values())[depth - 1], [f"{slam} {y}" for (slam, y), r in slams.items() if r["depth"] == depth]
        out.append(ui.tile("Best Grand Slam result", big(said[:1].upper() + said[1:]), at[0] if len(at) == 1 else f"{len(at)} times"))
    return html.Div(out, className="tiles pl-tiles", style={"--tiles": len(out)}) if out else None


# ---- how things stand now ----

def standing(p, ranks):
    """(ranking, a line about it) from the newest list, or nothing."""
    tour, mine = p["tour"], {r.date: r for r in ranks.itertuples()} if len(ranks) else {}
    day = queries.list_dates(tour)[-1]
    now, last = mine.get(pd.Timestamp(day)) or mine.get(day), max((d for d, r in mine.items() if r.kind == "official"), default=None)
    if now is not None and now.kind != "official":
        guess = dcc.Link("Estimated", href="/about#estimated") if now.kind == "estimated" else f"Seen in {'his' if tour == 'M' else 'her'} matches"
        return ui.rank_text(now.rank, now.kind), [guess, f", {ui.day(day)}"]
    if p["rank_now"]:
        return ui.rank_text(p["rank_now"]), f"Official list, {ui.day(last)}"
    return None


def elo_places(p):
    """No. 3 of the men playing now, and the surface where the place is better."""
    at = {}
    for surface in ("All", "Hard", "Clay", "Grass"):
        at[surface] = next((i for i, r in enumerate(queries.elo_now(p["tour"], surface), 1) if r["player_id"] == p["player_id"]), None)
    everywhere = at.pop("All")
    if not everywhere:
        return f"Best {p['elo_peak']}, {pd.Timestamp(p['elo_peak_date']):%b %Y}" if p["elo_peak"] else None
    surface, best = min(((s, n) for s, n in at.items() if n), key=lambda x: x[1], default=(None, 999))
    return f"No. {everywhere} now" + (f", No. {best} on {surface.lower()}" if best < everywhere else "")


def gap(p, f):
    """A line for whoever still played below the tour when our results of these levels ended, or is ranked for matches that we do not have at all."""
    if on_tour(p) or not queries.playing(p) or not (missing := ui.missing(p["tour"])):
        return None
    levels, text, end = missing
    late = f.tier[f.day > pd.Timestamp(end) - pd.Timedelta(days=183)]
    return html.P(text, className="note") if late.isin(levels).any() or late.empty and p["rank_now"] is not None else None


def now_card(p, f, ranks, won):
    season = int(f.season.iloc[-1])
    g = f[(f.season == season) & (f.status != "W/O") & (f.tier.isin(queries.TOUR) | (not on_tour(p)))]
    names = [t["name"] for t in won if t["season"] == season]
    rank, about = standing(p, ranks) or ("–", "Not on the last list")
    figures = [ui.tile("Ranking", big(rank), about), ui.tile("Elo rating", big(p["elo"]), elo_places(p)) if p["elo"] else None,
               ui.tile(f"Season {season}", big(ui.record(g.won.sum(), (~g.won).sum())), f"{len(names)} titles" if len(names) > 1 else f"Title: {names[0]}" if names else "No title" if on_tour(p) else "All levels")]
    year = charts.elo_year(f)
    return ui.card(html.H2(f"Where {'he' if p['tour'] == 'M' else 'she'} stands now"), html.Div(figures, className="pl-now"), gap(p, f),
                   *([html.Div([html.Span("Elo, last twelve months"), html.Span([html.I(style={"background": "var(--s1)"}), "Won"]), html.Span([html.I(style={"background": "var(--s2)"}), "Lost"])], className="tv-key pl-key"),
                      chart(year, 210)] if year else []))


def chart(figure, height):
    """A chart as high as the card beside it lets it be. The place is kept before Plotly arrives."""
    return html.Div(ui.graph(figure=figure, style={}), className="pl-chart", style={"--height": f"{height}px"})


def line(text, link=None, note=None):
    """The heading of a card, and at its right end the way to more of the same."""
    return html.Div([html.H2(text), html.Span(note, className="note") if note else None, link], className="pl-line")


# ---- matches and titles, as lines ----

def two_lines(main, end, sub, score):
    """The two lines of a match or a title. In a wide card CSS makes one line of them."""
    return html.Div([main, end], className="pl-row"), html.Div([sub, score], className="pl-row")


def matches(rows):
    """Matches of a career, newest first. Two lines each in a narrow card, one in a wide card."""
    out = []
    for r in rows.iloc[::-1].to_dict("records"):
        text = [x for x in (r["event"], r["round"]) if isinstance(x, str) and x]
        where = [", ".join(text), html.Span(f", {r['surface'].lower()}" if isinstance(r["surface"], str) else "", className="pl-surface"), ", " if text else "", html.Span(charts.when(r["day"], pd.notna(r["played"])))]
        rank = [html.Span(f"No. {int(r['opp_rank'])}", className="hint")] if r["opp_rank"] == r["opp_rank"] and r["opp_rank"] is not None else []
        out.append(html.Li([ui.flag(r["opp_ioc"]), *two_lines(html.Div([ui.player_link(r["opp_id"], r["opp_name"]), *rank], className="pl-main"), html.Div("Won" if r["won"] else "Lost", className="pl-end won" if r["won"] else "pl-end lost"),
                                                             html.Div(where, className="pl-sub"), html.Div(sets(r["score"]), className="pl-score"))]))
    return html.Div(html.Ol(out, className="pl-list", style={"--end": "60px"}), className="pl-lines")


def title_lines(p, won, first):
    """Titles, newest first: the colour of the level as in the chart, whom they beat, the score."""
    slot = {k: s for tiers, (_, s) in moving.LEVELS.items() for k in tiers}
    cut = len(won) > first + 2
    out = [html.Li([html.I(className="pl-dot", style={"background": f"var(--s{slot.get(t['tier'], 1)})"}),
                    *two_lines(html.Div(dcc.Link(t["name"], href=ui.url("/tournaments", tour=p["tour"], name=t["name"], season=t["season"])), className="pl-main"), html.Div(["beat ", ui.player_link(t["finalist_id"], t["finalist"])] if t["finalist_id"] else None, className="pl-end"),
                             html.Div([t["label"], html.Span(f", {t['surface'].lower()}" if t["surface"] else "", className="pl-surface"), ", ", html.Span(f"{t['start']:%b %Y}")], className="pl-sub"), html.Div(sets(t["final_score"]), className="pl-score"))], className="rest" if cut and i >= first else None)
           for i, t in enumerate(reversed(won))]
    return html.Div([html.Ol(out, className="pl-list cut" if cut else "pl-list", style={"--end": "230px"}), ui.show_all(len(won), "titles") if cut else None], className="pl-lines")


def sets(score):
    """A score that breaks only between sets, never inside one."""
    return [part for one in (score if isinstance(score, str) else "").split() for part in (html.Span(one, className="pl-set"), " ")]


# ---- Grand Slams ----

def tip(title, *rows, note=None):
    """The site's tooltip for plain HTML, see assets/10-core.js."""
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


def slam_seasons(played):
    """The columns of the table: seasons, and in place of two or more in a row without a Grand Slam one gap, (first, last). So a long career fits."""
    out = []
    for y in sorted(set(played)):
        if out and y - out[-1] > 2:
            out.append((out[-1] + 1, y - 1))
        elif out and y - out[-1] == 2:
            out.append(y - 1)
        out.append(y)
    return out


def slam_table(f, p, got):
    """Best result at each Slam in each season, champions in the colour of the Slam."""
    if not got:
        return None
    pid, columns = p["player_id"], slam_seasons(y for _, y in got)

    def absent(y):
        return tip(f"{y[0]} to {y[1]}", "Played no Grand Slam")
    held = {(r["slam"], r["season"]) for r in queries.slam_titles(p["tour"], False)}
    newest, seasons = max(y for _, y in held), sum(isinstance(y, int) for y in columns)
    g = f.loc[f.tier == "G", ["event", "season", "day", "status", "won"]]
    runs, total = tally(zip(zip(g.event, g.season, strict=True), g.day, g.status, g.won, strict=True)), tally(zip(g.event, g.day, g.status, g.won, strict=True))
    body = []
    for slam, key in charts.SLAMS.items():
        cells = []
        for y in columns:
            if isinstance(y, tuple):        # one line down the whole table
                cells += [html.Td(className="gap", rowSpan=len(charts.SLAMS), **absent(y))] if not body else []
                continue
            r = got.get((slam, y))
            if not r:
                cells.append(html.Td(className="off", **tip(f"{slam} {y}", "Did not play" if (slam, y) in held else "Not played yet" if y > newest or (y == newest and y == dt.date.today().year) else "Not held")))
                continue
            how = "Won by walkover against" if r["won"] and r["status"] == "W/O" else "Beat" if r["won"] else "Withdrew before playing" if r["status"] == "W/O" else "Lost to"
            cells.append(html.Td(dcc.Link(html.Span(r["name"]), href=ui.url("/records", player=pid, event=slam, **days(runs[slam, y]))), className=f"win {key}" if r["name"] == "W" else f"d{r['depth']}",
                                 **tip(f"{slam} {y}: {charts.FULL[r['name']]}", f"{how} {r['opponent']}" if r["opponent"] else None, note=r["score"])))
        cells += [html.Td(sum(r["name"] == "W" for (s, _), r in got.items() if s == slam) or "–", className="sum first"), html.Td(ui.record(*total.get(slam, (0, 0, 0, 0))[2:]), className="sum")]
        body.append(html.Tr([html.Th(slam, scope="row"), *cells]))
    head = html.Tr([html.Th("", scope="col"), *[html.Th("…", className="gap", scope="col", **absent(y)) if isinstance(y, tuple) else html.Th(html.Div(html.Span(y)), scope="col") for y in columns], html.Th("Titles", scope="col", className="sum first"), html.Th("Won-lost", scope="col", className="sum")])
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)]), className="pl-slams", style={"--years": seasons, "--gaps": len(columns) - seasons}, tabIndex=0, role="group", **{"aria-label": "Grand Slam results by season"})


# ---- seasons ----

def seasons_table(f, ranks, titles, every=False):
    """One row for each season, at tour level or at every level."""
    last = {d.year: (r, k) for d, r, k in zip(ranks.date, ranks["rank"], ranks.kind, strict=True)} if len(ranks) else {}
    rows, g = [], f.loc[f.tier.isin(queries.TOUR) | every, ["season", "surface", "day", "status", "won"]]
    whole, parts = tally(zip(g.season, g.day, g.status, g.won, strict=True)), tally(zip(zip(g.season, g.surface, strict=True), g.day, g.status, g.won, strict=True))
    order = sorted(whole, reverse=True)
    mixed = {y for late, early in itertools.pairwise(order) if whole[early][1] >= whole[late][0] for y in (late, early)}       # their days overlap, so no dates can open only one of them
    for season in order:
        w, lost = whole[season][2:]
        won = [t for t in titles if t["season"] == season]
        names = [part for t in won for part in (html.B(t["name"]) if t["tier"] == "G" else t["name"], ", ")][:-1]
        split = {s: html.Span(ui.record(*r[2:]), className="pl-surface") for (y, s), r in parts.items() if y == season and isinstance(s, str) and r[2] + r[3]}
        rows.append({"y": str(season) if season in mixed else dcc.Link(str(season), href=ui.url("/records", player=f.player_id.iloc[0], level="all" if every else None, **days(whole[season]))), "r": ui.record(w, lost),
                     "p": ui.pct(100 * w / (w + lost) if w + lost else None, 0), "k": html.Span(ui.rank_text(*last[season]), className="pl-rank") if season in last else "", "t": html.Span(len(won), className="pl-many") if won else "", "w": html.Span(names, className="pl-won") if won else ""} | split)
    present = [s for s in ("Hard", "Clay", "Grass", "Carpet") if any(s in r for r in rows)]
    named = {"t": "Titles", "w": ""} if any(t["season"] in whole for t in titles) else {}
    return ui.table({"y": "Season", "r": "Won-lost", "p": "Won"} | ({"k": "Last ranking"} if last else {}) | {s: s for s in present} | named, rows, numeric=("r", "p", "k", "t", *present), first=10, what="seasons")


# ---- matches won ----

def rate_bars(groups):
    """Share of matches won: one line for each surface and for the big matches, with the record at the end."""
    return html.Div([html.Ol([html.Li([html.Span(name), html.Div([html.I(style={"width": f"{share:.1f}%"}), html.B(f"{share:.0f}%", className="low" if share < 30 else "mid" if share < 56 else None)], style={"--share": f"{share:.1f}", "--c": f"var({color})"}), html.Span(record)],
                                      **tip(name, f"{share:.1f}% of matches won", f"Won-lost {record}")) for name, share, record, color in rows], style={"--rows": len(rows)}) for rows in groups if rows], className="pl-rates pl-grow")


# ---- the profile ----

def layout(pid=None, **_):
    return page(pid)


def pair(*cards):
    """Two cards side by side. One that stands alone takes the whole width."""
    there = [c for c in cards if c]
    if len(there) == 1:
        there[0].className = "card wide"
    return there


@queries.cached(keep=2)
def page(pid):
    p = queries.player(pid) if pid else None
    if not p:
        return html.Div([ui.heading("Player not found", "Nobody in the data has this address.", "/players"), ui.onward(dcc.Link("All Players", href="/players"))], className="stack")
    f, won, ranks = queries.career(pid), queries.titles_of(pid), queries.rank_history(pid)
    small, got, met = len(f) <= FEW, charts.slam_results(f), charts.rivals(f, pid)
    cards = few(p, f, ranks) if small else many(p, f, won, ranks, got, met)
    return html.Div([band(p, links=not small), tiles(p, won, got), html.Div(cards, className="grid pl-grid"), onward(p, met, small),
                     dcc.Store(id="pl-seen", data={"id": pid, "name": p["name"], "tour": p["tour"], "ioc": p["ioc"], "from": p["first_season"], "to": p["last_season"]})], className="stack")


def few(p, f, ranks):
    """The page of somebody who played little: every match, and the ranking when that is all there is."""
    if len(f):
        return [ui.card(html.H2("Every match" if len(f) > 1 else "The one match"), gap(p, f), matches(f), wide=True)]
    figure = charts.rank_line(ranks) if len(ranks) >= 10 else None
    return [ui.card(html.H2("Ranking"), html.P("No singles match of this player is in the data, only rankings.", className="note top"), chart(figure, 360), wide=True) if figure
            else ui.card(html.H2("No matches yet"), html.P("No singles match of this player is in the data.", className="note"), wide=True)]


def many(p, f, won, ranks, got, met):
    """The page of a career. Who plays now begins with now, and who has stopped with what was won."""
    pid, here, main = p["player_id"], on_tour(p), f[f.tier.isin(queries.TOUR)] if on_tour(p) else f
    every = ui.url("/records", player=pid, level=None if here else "all")
    now = queries.playing(p) and int((f.day >= pd.Timestamp(queries.year_before(p["tour"]))).sum()) >= 5
    rates = charts.win_rates(main, charts.LISTS[p["tour"]] if before_lists(p) else None)
    figure, elo = charts.rank_line(ranks), charts.elo_lines({p["name"]: f}, p["elo_peak_date"]) if f.elo_after.notna().sum() > FEW else None

    slams = [ui.card(html.H2("Grand Slam results"), slam_table(f, p, got), wide=True)] if got else []
    titles = [titles_card(p, f, won)] if won else []
    lines = pair(ui.card(line("Ranking", dcc.Link("Ranking lists", href=ui.url("/dynamics", tour=p["tour"]) + "#top100")), chart(figure, 340), html.P(about_lists(p, ranks, now), className="note")) if figure else None,
                 ui.card(line("Elo rating", dcc.Link("How Elo works", href=ui.url("/elo", tour=p["tour"]) + "#how")), chart(elo, 340),
                         html.P("Strength after every match." + (f" There is no ranking to show, because {'our lists begin' if lists_missing(p) else 'rankings began'} in {charts.LISTS[p['tour']]}." if not len(ranks) and before_lists(p) else ""), className="note")) if elo else None)
    seasons = [ui.card(line("Season by season", dcc.Link(ALL, href=every), None if here else "All levels"), html.Div(seasons_table(f, ranks, won, not here), className="pl-seasons"), wide=True)]
    how = pair(ui.card(line("Matches won", dcc.Link("Compare", href=ui.url("/stats", players=pid)), "Tour level" if here else "All levels"), rate_bars(rates)) if any(rates) else None,
               ui.card(line("Main rivals", dcc.Link("Any opponent", href=ui.url("/h2h", a=pid))), ui.live("bars", data=met, height=48 * len(met["rows"]) + 30, label=f"The opponents {p['name']} met most, with wins and losses")) if met else None)
    latest = ui.card(line("Latest matches" if now else "Last matches", dcc.Link(ALL, href=every)), None if now else gap(p, f), matches(f.tail(7)))
    if now:
        return [now_card(p, f, ranks, won), latest, *slams, *lines, *seasons, *titles, *how]
    latest.className = "card wide"
    return [*slams, *titles, *lines, *seasons, *how, latest]


def about_lists(p, ranks, now):
    """One line below the ranking, always: then the chart beside it ends at the same height."""
    if (ranks.kind != "official").any():
        return f"Dotted: estimated from match results, {ui.guessed_weeks()}."
    if now and p["tour"] == "M" and ui.guessed_weeks():
        return f"Official lists are missing here, {ui.guessed_weeks()}. The newest one is of {ui.official_end('M')}."
    if now:
        return f"The newest official list is of {ui.official_end(p['tour'])}."
    if before_lists(p):
        return "Women have been ranked since 1975, but our lists begin in 1987." if lists_missing(p) else "The first ranking list of the men is from 1973."
    return "Every place on the official lists, No. 1 at the top."


def titles_card(p, f, won):
    """Titles by season beside the list of them. A handful needs no chart."""
    if len(won) < 5:
        return ui.card(html.H2("Titles" if len(won) > 1 else "The title"), title_lines(p, won, 10), wide=True)
    figure = charts.titles_by_season(won, int(f.season.min()), int(f.season.max()))
    return ui.card(html.H2("Titles by season"), html.Div([html.Div(chart(figure, 320), className="pl-titles-chart"), title_lines(p, won, 6)], className="pl-titles"), wide=True)


def onward(p, met, small):
    """What a visitor may want next, with this player filled in."""
    pid, tour, out = p["player_id"], p["tour"], []
    if small:
        out.append(dcc.Link("Head to Head", href=ui.url("/h2h", a=pid)))
    if met:
        beside = met["rows"][:2]
        out.append(dcc.Link(f"Career beside {' and '.join(r['name'] for r in beside)}", href=f"{ui.url('/dynamics', tour=tour)}&players={','.join([pid, *[r['id'] for r in beside]])}#careers"))
    if p["slams"]:
        out.append(dcc.Link("Place among the champions", href=ui.url("/", tour=tour, who=pid)))
    active = None if queries.playing(p) else "all"
    out.append(dcc.Link(f"All players, {ui.flag_name(p['ioc'])}" if p["ioc"] else "All Players", href=ui.url("/players", tour=tour, country=p["ioc"], active=active)))
    return ui.onward(*out)


# ---- /players ----

ORDERS = {"rank": "Ranking", "elo": "Elo", "titles": "Titles", "slams": "Grand Slams"}
STEP, MOST = 25, 200
PEOPLE = {"M": ("man", "men"), "W": ("woman", "women")}


def asked(tour=None, country=None, active=None, order=None, q=None, show=None, **_):
    """The choices in an address. Whoever types a name looks for it in all years, and all years are ordered by Grand Slams, not by today's ranking.
    lent: all years stand there only because of the name, and go when the name goes."""
    q, lent = " ".join(str(q or "").split())[:60], active not in ("now", "all")
    active = active if not lent else "all" if q else "now"
    return {"tour": tour if tour in ui.TOUR_NAMES else "M", "country": country if country in queries.countries() else None, "active": active,
            "order": order if order in ORDERS else "rank" if active == "now" else "slams", "q": q, "show": min(max(int(show), STEP), MOST) if str(show).isdecimal() else STEP, "lent": lent}


def index(**given):
    a = asked(**given)
    lands = dict(sorted(((c, ui.flag_name(c)) for c in queries.countries()), key=lambda x: x[1]))
    return html.Div([
        ui.heading("All Players", f"{live.meta()['players']:,} names, men and women since 1877.", "/players", ui.tour_switch("pl-tour", a["tour"])),
        html.Div([html.Label("Find a player by name", htmlFor="pl-q", className="pl-said"), html.I(className="pl-lens"), dcc.Input(id="pl-q", type="text", value=a["q"], debounce=0.25, placeholder="Type a name", autoComplete="off", spellCheck=False, maxLength=60)], className="pl-search", role="search"),
        html.Section([
            html.Div([html.H2(id="pl-count", role="status"),
                      ui.fold("Filters", ui.choice("pl-country", lands, a["country"], "All countries"),
                              dcc.RadioItems(id="pl-active", options=[{"label": "Playing now", "value": "now"}, {"label": "All years", "value": "all"}], value=a["active"], inline=True, className="switch"),
                              ui.field("Order by", dcc.RadioItems(id="pl-order", options=ORDERS, value=a["order"], inline=True, className="switch"), "auto"))], className="pl-line pl-choose"),
            html.Div(id="pl-people"), html.Button("Show more", id="pl-more", className="plain", n_clicks=0), html.P(id="pl-note", className="note")], className="card"),
        ui.onward(dcc.Link("Compare two players", href="/h2h"), dcc.Link("Leaderboard", href=ui.url("/leaderboard", tour=a["tour"]), id="pl-to-board"), dcc.Link("Where the Top 100 come from", href=ui.url("/geotennis", tour=a["tour"]), id="pl-to-map")),
        dcc.Store(id="pl-asked", data=a), dcc.Store(id="pl-first"),
    ], className="stack pl-stack")


def early(r):
    """Began before the first ranking lists, so an even better place is not known."""
    return (r["rank"] or 1) > 1 and before_lists(r)


def rank_cell(text, star=False):
    """Digits stand under each other: the ~ of an estimate hangs out at the left, and a star at the right."""
    return html.Span([html.I("~") if text[0] == "~" else None, text.lstrip("~"), html.I("*", className="after") if star else None], className="pl-place")


def people_table(rows, order, now):
    """The list. On phones only the column of the chosen order stays beside the names."""
    columns = [("rank", "Ranking" if now else "Best ranking"), ("name", "Player"), ("land", "Country"), ("years", "Years"), ("elo", "Elo" if now else "Best Elo"), ("titles", "Titles"), ("slams", "Grand Slams")]
    keep = order if order != "rank" else "elo"

    def look(k):
        return " ".join(x for x in (f"pl-c-{k}", "num" if k in ORDERS else "", "by" if k == order else "", "keep" if k == keep else "") if x)

    def cells(r):
        first, last = r["first_season"], r["last_season"]
        years = "" if not first else str(first) if first == last else f"since {first}" if now else f"{first}–{last}"
        return {"rank": rank_cell(ui.rank_text(r["rank"], r["kind"]), early(r) and not now), "name": html.Div([ui.flag(r["ioc"]), html.Div([ui.player_link(r["player_id"], r["name"]), html.Small(years)])], className="pl-who"), "land": ui.flag_name(r["ioc"]) if r["ioc"] else "", "years": years,
                "elo": r["elo"] or "", "titles": r["titles"] or "", "slams": r["slams"] or ""}
    return html.Table([html.Thead(html.Tr([html.Th(text, className=look(k), scope="col") for k, text in columns])),
                       html.Tbody([html.Tr([html.Td(v, className=look(k)) for k, v in cells(r).items()]) for r in rows])], className="data pl-table")


@callback(Output("pl-people", "children"), Output("pl-count", "children"), Output("pl-more", "hidden"), Output("pl-note", "children"), Output("pl-first", "data"), Input("pl-asked", "data"))
def listed(a):
    a = asked(**(a or {}))
    tour, land, now, q = a["tour"], a["country"], a["active"] == "now", a["q"]

    def found(t):
        return queries.people(t, land, now, a["order"], q, a["show"])
    rows, said, also, other = found(tour), "", None, "W" if tour == "M" else "M"
    if q and rows:          # the list holds one tour, so it says who has this name on the other one
        if there := queries.people(other, land, now, a["order"], q, 1):
            more = there[0]["found"] - 1
            also = html.Small([" Also ", dcc.Link(there[0]["name"] + (f" and {more:,} other {PEOPLE[other][more != 1]}" if more else ""), href=ui.url("/players", tour=other, country=land, q=q))], className="pl-also")
    elif q and (rows := found(other)):          # nobody here: show the other tour at once
        said, tour = f"No {PEOPLE[tour][0]} has this name. ", other
    n = rows[0]["found"] if rows else 0
    where = ", ".join(x for x in (ui.flag_name(land) if land else "", f"“{q}”" if q else "") if x)
    count = f"{n:,} {PEOPLE[tour][n != 1]}{' playing now' if now else ''}" if n else "Nobody found"
    if rows:
        text = [said] if said else []
        if now:
            text.append("Playing now: a match in the last twelve months, or a place on the newest ranking list. ")
            text += ["The Top 100 is ", dcc.Link("estimated", href="/about#estimated"), f" for {ui.day(queries.list_dates('M')[-1])}. Lower rankings are official, of {ui.official_end(tour)}."] if any(r["kind"] == "estimated" for r in rows) else [f"Rankings are official, of {ui.official_end(tour)}."]
        else:
            text.append(f"Our ranking lists: {charts.LISTS[tour]} to {ui.official_end(tour)}.{f' * Began before {charts.LISTS[tour]}, so a better place may be missing.' if any(map(early, rows)) else ''}")
    else:
        text = ["Try fewer letters, another country or all years."]
    table = people_table(rows, a["order"], now) if rows else None
    return table, [f"{where}: " if where and rows else "", count, also], len(rows) >= n or a["show"] >= MOST, text, {"q": q, "href": f"/player/{rows[0]['player_id']}" if q and rows else None}


# Every choice goes through one place: it moves the switches that follow from a typed name, writes the address and asks for the list once.
clientside_callback("""(tour, country, active, order, q, more, was) => {
    const text = (q || '').trim().replace(/[\\s/]+/g, ' '), none = window.dash_clientside.no_update, by = window.dash_clientside.callback_context.triggered.map(t => t.prop_id.split('.')[0]);
    const usual = a => a === 'now' ? 'rank' : 'slams';
    let to = active, lent = was.lent && !by.includes('pl-active'), sort = order;
    if (text && !was.q && active === 'now') { to = 'all'; lent = true; }
    else if (!text && was.q && lent) { to = 'now'; lent = false; }
    if (order === usual(was.active) && !by.includes('pl-order')) sort = usual(to);
    const show = by.includes('pl-more') ? was.show + 25 : 25, p = new URLSearchParams({ tour });
    if (country) p.set('country', country);
    if (text) p.set('q', text);
    if (to !== (text ? 'all' : 'now')) p.set('active', to);
    if (sort !== usual(to)) p.set('order', sort);
    if (show > 25) p.set('show', show);
    if (location.pathname === '/players') window.TV.note('/players?' + p);
    return [{ tour, country, active: to, order: sort, q: text, show, lent }, to === active ? none : to, sort === order ? none : sort, '/leaderboard?tour=' + tour, '/geotennis?tour=' + tour];
}""", Output("pl-asked", "data"), Output("pl-active", "value"), Output("pl-order", "value"), Output("pl-to-board", "href"), Output("pl-to-map", "href"), Input("pl-tour", "value"), Input("pl-country", "value"), Input("pl-active", "value"),
                    Input("pl-order", "value"), Input("pl-q", "value"), Input("pl-more", "n_clicks"), State("pl-asked", "data"), prevent_initial_call=True)

# Enter opens the first player, as soon as the list belongs to the text that stood in the box at that moment. The value that Dash knows is a little older.
clientside_callback("""(n, first) => {
    const box = document.getElementById('pl-q'), said = box ? box.value.trim().replace(/[\\s/]+/g, ' ') : '';
    if (window.dash_clientside.callback_context.triggered.some(t => t.prop_id === 'pl-q.n_submit' && t.value)) box.dataset.wants = said;
    if (box && box.dataset.wants !== said) delete box.dataset.wants;        // typed on: Enter no longer counts
    else if (said && first && first.href && first.q === said) { delete box.dataset.wants; window.TV.go(first.href); }
    return window.dash_clientside.no_update;
}""", Output("pl-first", "clear_data"), Input("pl-q", "n_submit"), Input("pl-first", "data"), prevent_initial_call=True)

# With a mouse and no name yet, the page waits for typing. On a phone the keyboard would cover the list, so there it opens with a tap, and the field moves up: then the names below it stand above the keyboard.
clientside_callback("""(id, q) => {
    const box = document.getElementById(id);
    if (!q && matchMedia('(hover: hover)').matches) box.focus({preventScroll: true});
    box.addEventListener('focus', () => { if (window.TV.small()) scrollTo({top: scrollY + box.getBoundingClientRect().top - document.getElementById('menu').offsetHeight - 14, behavior: window.TV.reduced() ? 'auto' : 'smooth'}); });
    return window.dash_clientside.no_update;
}""", Output("pl-first", "storage_type"), Input("pl-q", "id"), State("pl-q", "value"))

dash.register_page(__name__, path_template="/player/<pid>", name="Player", title=title, layout=layout)
dash.register_page("players", path="/players", name="All Players", title="All Players | 果子狸のTennisVis", layout=index)

# For the plain HTML of a profile: bars of .pl-grow grow when they come on screen, and the finder remembers who was opened.
clientside_callback("""seen => {
    const TV = window.TV;
    TV.store.set('recent', [seen, ...TV.store.get('recent', []).filter(r => r.id !== seen.id)].slice(0, 6));
    if (window.IntersectionObserver && !TV.reduced()) {
        const eye = new IntersectionObserver(all => all.forEach(x => { if (x.isIntersecting) { eye.unobserve(x.target); x.target.classList.remove('wait'); } }), {threshold: .2});
        document.querySelectorAll('.pl-grow').forEach(el => { el.classList.add('wait'); void el.offsetWidth; eye.observe(el); });
    }
    return window.dash_clientside.no_update;
}""", Output("pl-seen", "clear_data"), Input("pl-seen", "data"))
