import datetime as dt

import dash
from dash import Input, Output, State, callback, dcc, html

from tennisvis import metrics, queries, ui
from tennisvis.charts import career as charts

GREAT = [("M104925", "M104745"), ("M103819", "M104745"), ("M104925", "M103819"), ("M206173", "M207989"), ("M101948", "M101736"), ("M100437", "M100581"),
         ("W200259", "W200293"), ("W200033", "W200748"), ("W200414", "W200652"), ("W216347", "W214544"), ("W200003", "W200079"), ("W200144", "W200190")]


def rival(pid):
    """The opponent a player met most often."""
    f = queries.career(pid)
    met = f.opp_id[f.status != "W/O"].value_counts()
    return met.index[0] if len(met) else None


def pair(a=None, b=None):
    """The two players of an address. One player alone, or with someone from the other tour, gets the most-played opponent."""
    if a and not b and queries.player(a):
        b = rival(a)
    elif b and not a and queries.player(b):
        a = rival(b)
    elif a and b and a[0] != b[0] and queries.player(a) and queries.player(b):
        b = rival(a) or b
    return (a, b) if a or b else GREAT[0]


dash.register_page(__name__, path="/h2h", name="Head to Head", title="Head to Head | TennisVis")


# ---- parts: side A is always --s1 and on the left, side B --s2 and on the right ----

def bar(x, y, cls="hh-bar"):
    share = 100 * x / (x + y) if x + y else 50
    return html.Div(html.I(), className=cls + (" whole" if share in (0, 100) else ""), style={"--share": f"{share:.2f}%"})


def balance(label, x, y, left=None, right=None, href=None):
    """One line of the balance: a number for each side with the bar between them divided in the same way."""
    return html.Div([html.B(left or x), dcc.Link(label, href=href) if href else html.Span(label), html.B(right or y), bar(x, y)], className="hh-row")


def tape(rows, a, b):
    """Two columns of numbers around their names. rows: (label, left, right, 1 / -1 / 0 for the better side)."""
    head = html.Thead(html.Tr([html.Th(a, scope="col"), html.Td(), html.Th(b, scope="col")]))
    return html.Table([head, html.Tbody([html.Tr([html.Td(x, className="better" if better > 0 else None), html.Th(label, scope="row"), html.Td(y, className="better" if better < 0 else None)]) for label, x, y, better in rows])], className="hh-tape")


def side(p, wins, cls):
    now = f"{'ranked' if p['rank_kind'] == 'official' else 'ranked about'} No. {ui.rank_text(p['rank_now'], p['rank_kind']).lstrip('~')}" if p["rank_now"] else f"{p['first_season']} to {p['last_season']}" if p["first_season"] else None
    return html.Div([html.Img(src=f"/assets/flags/{p['ioc'] or 'none'}.svg", alt="", width=84, height=84),
                     html.Div([ui.player_link(p["player_id"], p["name"]), html.Div(", ".join(x for x in (ui.flag_name(p["ioc"]), now) if x))], className="hh-who"),
                     html.Div(wins, className="hh-score")], className=f"hh-side {cls}")


def unranked(p):
    """Were the best years over before there were ranking lists? Then the lists say little about this player."""
    first = charts.LISTS[p["tour"]]
    return (p["first_season"] or first) < first and (not p["elo_peak_date"] or p["elo_peak_date"].year < first)


def tale(pa, pb):
    """Career numbers of both, best on the brighter side."""
    rows = []

    def add(label, x, y, show=str, low=False, plain=False):
        if x or y:
            better = 0 if plain or x is None or y is None or x == y else 1 if (x < y) == low else -1
            rows.append((label, show(x) if x or x == 0 else "–", show(y) if y or y == 0 else "–", better))

    def weeks(p):
        return next((w["official"] for w in queries.weeks_at_top(p["tour"]) if w["player_id"] == p["player_id"]), 0)

    def share(p):
        return 100 * p["wins"] / (p["wins"] + p["losses"]) if p["wins"] + p["losses"] else None
    add("Born", pa["dob"], pb["dob"], ui.day, plain=True)
    add("Height", pa["height"], pb["height"], lambda x: f"{x} cm", plain=True)
    if not unranked(pa) and not unranked(pb):
        add("Best ranking", pa["best_rank"], pb["best_rank"], low=True)
        add("Weeks at No. 1", weeks(pa), weeks(pb))
    add("Grand Slams", pa["slams"], pb["slams"])
    add("Titles", pa["titles"], pb["titles"])
    add("Matches won", share(pa), share(pb), ui.pct)
    add("Latest Elo rating", pa["elo"], pb["elo"])
    add("Best Elo rating", pa["elo_peak"], pb["elo_peak"])
    early = [p["name"] for p in (pa, pb) if unranked(p)]
    note = f" Rankings are left out: the lists began in {charts.LISTS[pa['tour']]}, after the best years of {' and '.join(early)}." if early else " Rankings are from the official lists, to 8 June 2026." if pa["rank_now"] or pb["rank_now"] else ""
    return rows, f"The better number is in colour.{note}"


def chance_card(pa, pb):
    """The chance from the ratings, first as a share of 100 matches, then by surface."""
    a, b, na, nb = pa["player_id"], pb["player_id"], pa["name"], pb["name"]
    even = queries.win_chance(a, b)
    if even is None:
        return None
    n = round(100 * even)
    full, rest = divmod(n, 4)
    dots = html.Div(className="hh-hundred", role="img", style={"--full": f"{4 * full}%", "--col": f"{100 * full / 24:.3f}%", "--rest": f"{25 * rest}%"}, **{"aria-label": f"{n} of 100 matches to {na}, {100 - n} to {nb}"})

    def lines(best):
        rows = [(s, queries.win_chance(a, b, s, best)) for s in ("Hard", "Clay", "Grass")]
        return [balance(s, c, 1 - c, f"{100 * c:.0f}%", f"{100 - round(100 * c)}%") for s, c in rows if c is not None]
    groups = [html.Div([html.H3("Best of three sets"), *lines(3)])]
    if a[0] == "M":
        groups.append(html.Div([html.H3("Grand Slam, best of five"), *lines(5)]))
    old = [p["name"] for p in (pa, pb) if p["last_season"] and p["last_season"] < dt.date.today().year - 1]
    note = "From each player's latest Elo ratings, scaled to match results since 2015."
    note += f" {' and '.join(old)} {'has' if len(old) == 1 else 'have'} retired or stopped playing, so this uses the last rating{'s' if len(old) > 1 else ''}." if old else ""
    return ui.card(html.H2("Who would win today?"),
                   html.Div([html.Div(f"{n}%", className="hh-chance a"), html.Div(f"{100 - n}%", className="hh-chance b"), dots], className="hh-today"),
                   html.P(["In 100 matches today, best of three sets, ", html.Strong(na), f" would win about {n} and ", html.Strong(nb), f" about {100 - n}."], className="hh-means"),
                   html.Div(groups, className="hh-groups"), html.P(note, className="note"))


def meetings_table(f, a, b):
    rows, x, y = [], 0, 0
    for r in f.to_dict("records"):
        if r["status"] != "W/O":
            x, y = x + bool(r["won"]), y + (not r["won"])
        event = dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["player_id"][0], name=r["event"], season=r["season"])) if r["tier"] in queries.TOUR and r["tier"] != "D" else r["event"]
        rows.append({"d": ui.day(r["day"]), "e": [event, html.Span("".join(f", {x}" for x in (r["round"], r["surface"].lower() if isinstance(r["surface"], str) else None) if isinstance(x, str)), className="hh-more")], "s": r["surface"], "r": r["round"], "w": html.Span(a if r["won"] else b, className=f"hh-won {'a' if r['won'] else 'b'}"), "c": r["score"], "n": f"{x}-{y}",
                     "t": f"{int(r['minutes']) // 60}:{int(r['minutes']) % 60:02d}" if r["minutes"] == r["minutes"] and r["minutes"] else ""})
    return html.Div(ui.table({"d": "Date", "e": "Tournament", "s": "Surface", "r": "Round", "w": "Winner", "c": "Score", "n": "Balance", "t": "Time"}, rows[::-1], numeric=("t", "n")), className="tall hh-meetings")


def short_list(f, a, b):
    """A few meetings, two lines each."""
    return html.Ol([html.Li([html.Span(a if r["won"] else b, className=f"hh-won {'a' if r['won'] else 'b'}"), html.Span(r["score"] if isinstance(r["score"], str) else ""),
                             html.Span(", ".join(str(x) for x in (r["event"], r["round"], r["surface"].lower() if isinstance(r["surface"], str) else None) if isinstance(x, str))), html.Span(ui.day(r["day"]))])
                    for r in f.iloc[::-1].to_dict("records")], className="hh-list")


def other_rivalries(a, b):
    known = queries.players(p for two in GREAT for p in two)

    def link(x, y):
        x, y = known[x], known[y]
        return html.Li(dcc.Link([ui.flag(x["ioc"]), x["name"], html.Span(" v ", className="hint"), ui.flag(y["ioc"]), y["name"]], href=ui.url("/h2h", a=x["player_id"], b=y["player_id"])))
    return ui.card(html.H2("Great rivalries"), html.Ul([link(x, y) for x, y in GREAT if {x, y} != {a, b} and x in known and y in known], className="hh-great"), wide=True)


def pickers(a, b, both, asked):
    """A box that is drawn again with the same player loses its name. So it is made anew when the other player or the kind of address changes."""
    swap = dcc.Link(html.Span("Swap"), href=ui.url("/h2h", a=b, b=a), className="hh-swap", title="Swap the two sides") if both else html.Span()
    left, right = ui.field("Player", ui.player_picker("h2h-a", a), "wide"), ui.field("Opponent", ui.player_picker("h2h-b", b), "wide")
    left.key, right.key = f"beside {b} {asked}", f"beside {a} {asked}"
    return html.Div([left, swap, right], id="hh-pick", className="hh-pick", role="group")


def layout(a=None, b=None, **_):
    two = pair(a, b)
    return page(*two, None if two == (a, b) else (a, b))


@queries.cached(keep=6)
def page(a, b, asked):
    """asked: the address, if it does not name these two players."""
    pa, pb = queries.player(a), queries.player(b) if b else None
    head = ui.heading("Head to Head", "Every meeting of two players, and who the ratings would favour today.", at="/h2h")
    go_to = dcc.Location(id="h2h-go", refresh="callback-nav")
    both = bool(pa and pb and a != b and a[0] == b[0])
    pick = pickers(a if pa else None, b if pb else None, both, asked)
    if not both:
        return html.Div([head, html.Section([pick, html.P("Choose two different players.")], className="card hh-board"), other_rivalries(None, None), go_to], className="stack hh-page")
    na, nb = pa["name"], pb["name"]
    if na == nb:
        na, nb = f"{na} ({pa['ioc']})", f"{nb} ({pb['ioc']})"
    f = queries.career(a)
    f = f[f.opp_id == b]
    real = f[f.status != "W/O"]
    w, n = int(real.won.sum()), len(real)

    if n:
        last = real.iloc[-1]
        when = f"in {last.season}" if n == 1 or real.season.iloc[0] == last.season else f"from {real.season.iloc[0]} to {last.season}"
        story = [f"{n} meeting{'s' if n > 1 else ''} {when}. ", html.Strong(na if last.won else nb), f" won {'the last one' if n > 1 else 'it'}{f' {last.score}' if isinstance(last.score, str) else ''} ({last.event}, {last.day:%B %Y})."]
    else:
        story = [f"{na} and {nb} have never played each other in this database."]
    note = html.P(f"Men and women have separate tours. Here is {na} against {'his' if a[0] == 'M' else 'her'} main rival.", className="hh-note", role="status") if asked and all(asked) else None
    board = html.Section([pick, note, html.Div([side(pa, w, "a"), side(pb, n - w, "b")], className="hh-sides"), bar(w, n - w, "hh-bar big") if n else None, html.P(story, className="hh-story")], className="card hh-board")

    cards, listed = [], 0
    if n:
        cuts = [(s, real[real.surface == s], {"surface": s}) for s in ("Hard", "Clay", "Grass", "Carpet")]
        cuts += [("Grand Slams", real[real.tier == "G"], {"event": "GS"}), ("Finals", real[queries.finals(real)], {"round": "F"}), ("Went the distance", real[(real.sets + real.opp_sets) == real.best_of], None)]
        rows = [balance(label, int(g.won.sum()), int((~g.won).sum()), href=ui.url("/records", player=a, opponent=b, **more) if more else None) for label, g, more in cuts if len(g)]
        listed = min(max(0, 7 - len(rows)), len(f)) if len(rows) < 5 else 0       # room for the matches themselves
        more = [html.H3("Latest meetings" if listed < len(f) else "The meetings"), short_list(f.tail(listed), na, nb)] if listed else []
        cards.append(ui.card(html.Div([html.H2("Meetings won"), html.Div(rows, className="hh-rows" if not more else "hh-rows few"), html.P("Choose a surface or level to see the matches.", className="note"), *more], className="hh-fill")))
    chance = chance_card(pa, pb)
    if chance:
        cards.append(chance)
    if n > 1:
        cards.append(ui.card(html.H2("The rivalry over time"), html.P("Matches ahead after every meeting. Each dot is a match, in the colour of its winner.", className="note top"),
                             ui.graph(figure=charts.lead(f, na, nb), style={"height": "380px"}), wide=True))
    numbers, about = tale(pa, pb)
    cards.append(ui.card(html.H2("Careers side by side"), tape(numbers, na, nb), html.P(about, className="note")))
    if n:
        ta = metrics.total_rates(real)
        if ta["ace_pct"] == ta["ace_pct"]:
            flip = real.rename(columns={c: c.removeprefix("opp_") if c.startswith("opp_") else f"opp_{c}" for c in metrics.STAT_COLUMNS})
            tb = metrics.total_rates(flip)

            def show(t, k):
                return f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k])
            rows = [(label, show(ta, k), show(tb, k), 0 if show(ta, k) == show(tb, k) or ta[k] != ta[k] or tb[k] != tb[k] else 1 if (ta[k] > tb[k]) == up else -1) for k, (label, _, up) in metrics.RATES.items()]
            cards.append(ui.card(html.H2("Statistics in their meetings"), tape(rows, na, nb), html.P(f"From the {int((real.svpt.fillna(0) > 0).sum())} meetings with statistics.", className="note")))
    elo, half = charts.elo_lines({na: queries.career(a), nb: queries.career(b)}), len(cards) - (n > 1)
    if elo:
        cards.append(ui.card(html.H2("Elo ratings over time"), ui.graph(figure=elo, style={"height": "380px"}), html.P(["Strength after every match. ", dcc.Link("How Elo works", href="/elo")], className="note"), wide=half % 2 == 0))
    elif half % 2:
        cards[-1].className = "card wide"
    if len(f) > listed:
        cards.append(ui.card(html.H2("Every meeting"), meetings_table(f, na, nb), wide=True))
    cards.append(other_rivalries(a, b))
    return html.Div([head, board, html.Div(cards, className="grid"), go_to], className="stack hh-page")


@callback(Output("h2h-go", "href"), Input(ui.pick("h2h-a"), "value"), Input(ui.pick("h2h-b"), "value"), State("_pages_location", "search"), prevent_initial_call=True)
def go(a, b, search):
    if a and b and a[0] != b[0] and dash.ctx.triggered_id == ui.pick("h2h-b"):
        a, b = b, a         # someone from the other tour comes first, and the page finds the main rival
    new = ui.url("/h2h", a=a, b=b)
    return dash.no_update if not a or not b or new.endswith(search or "?") else new


# An open picker puts the focus on the chosen name, not on its search box. Typing a letter now goes to the search box.
