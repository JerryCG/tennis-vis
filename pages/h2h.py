import dash
from dash import Input, Output, State, callback, dcc, html

from tennisvis import live, metrics, queries, ui
from tennisvis.charts import career as charts

GREAT = {
    "M": (("M206173", "M207989"), ("M104925", "M104745"), ("M104925", "M103819"), ("M104745", "M103819"), ("M101948", "M101736"), ("M101414", "M101222"), ("M100437", "M100581"), ("M100029", "M100016")),
    "W": (("W216347", "W214544"), ("W200033", "W200748"), ("W200003", "W200079"), ("W200748", "W200001"), ("W200414", "W200652"), ("W200293", "W200414"), ("W200293", "W200259"), ("W200144", "W200190")),
}
RATED = 20      # matches before a rating means much
DRAWN = 5       # meetings before a chart of them says more than the list
CUT = 3         # and before it helps to divide them by surface
OUTSIDE = {"Q": "qualifying match", "C": "Challenger match", "I": "Futures match", "E": "exhibition", "J": "junior match"}      # what a meeting is that does not count, see queries.career
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def rivals(pid):
    """Who a player met, most often first: a frame with name and n, by id."""
    f = queries.career(pid)
    return f[f.scored & f.opp_id.notna()].groupby("opp_id").agg(name=("opp_name", "first"), n=("won", "size")).sort_values("n", ascending=False, kind="stable")


def pair(a=None, b=None):
    """The two players of an address, or none. One player alone, or with someone from the other tour, gets the most-played opponent."""
    def rival(pid):
        return next(iter(rivals(pid).index), None)
    if a and not b and queries.player(a):
        b = rival(a)
    elif b and not a and queries.player(b):
        a = rival(b)
    elif a and b and a[0] != b[0] and queries.player(a) and queries.player(b):
        b = rival(a) or b
    return a, b


dash.register_page(__name__, path="/h2h", name="Head to Head", title="Head to Head | 果子狸のTennisVis")


# ---- parts: side A is always --s1 and on the left, side B --s2 and on the right ----

def bar(x, y, cls="hh-bar"):
    share = 100 * x / (x + y) if x + y else 50
    return html.Div(html.I(), className=cls + (" whole" if share in (0, 100) else ""), style={"--share": f"{share:.2f}%"})


def balance(label, x, y, left=None, right=None, href=None):
    """A number for each side, and between them a bar divided in the same way."""
    parts = [html.Span(label), html.B(left or x), bar(x, y), html.B(right or y)]
    return dcc.Link(parts, href=href, className="hh-row") if href else html.Div(parts, className="hh-row")


def tape(rows, a, b):
    """Two columns of numbers around their names. rows: (label, left, right, 1 / -1 / 0 for the better side)."""
    head = html.Thead(html.Tr([html.Th(a, scope="col"), html.Td(), html.Th(b, scope="col")]))
    return html.Table([head, html.Tbody([html.Tr([html.Td(x, className="better" if better > 0 else None), html.Th(label, scope="row"), html.Td(y, className="better" if better < 0 else None)]) for label, x, y, better in rows])], className="hh-tape", style={"--rows": len(rows) + 1})


def options(beside):
    """The list of a picker before anything is typed: the ten players somebody met most often, then the best known of that tour."""
    met = rivals(beside).head(10)
    known = [r for r in queries.search("", beside[0], 30) if r["player_id"] != beside and r["player_id"] not in met.index]
    return [{"label": html.Span([name, html.Span(f" {n} meeting{'s' if n > 1 else ''}", className="hint")]), "value": i, "search": name} for i, name, n in met.itertuples()] + \
           [{"label": r["name"], "value": r["player_id"], "search": r["name"]} for r in known]


def picker(name, label, value=None, beside=None):
    """A player to choose. A box that is drawn again with the same player loses its name, so it is made anew when one of the two changes."""
    box = ui.player_picker(name, value, placeholder="Choose a player")
    if beside:
        likely = options(beside)
        box.options = [o for o in box.options if o["value"] == value and value not in {x["value"] for x in likely}] + likely
    field = ui.field(label, box, "hh-pick")
    field.key = f"{name} {value} {beside}"
    return field


def standing(p):
    """The place in the newest list, and how sure it is. For players without one, the years they played."""
    if not p["rank_now"]:
        return f"{p['first_season']} to {p['last_season']}" if p["first_season"] else None
    place = f"No. {ui.rank_text(p['rank_now'], p['rank_kind']).lstrip('~')}"
    if p["rank_kind"] == "estimated":
        return f"about {place} (estimated)"
    return f"{place} on {ui.day(live.meta()['through'][p['tour']]['ranking' if p['rank_kind'] == 'official' else 'estimated ranking'])}"


def side(p, beside, name, label):
    """One of the two, with the name as the picker."""
    now = standing(p)
    return html.Div([html.Img(src=f"/assets/flags/{p['ioc'] or 'none'}.svg", alt="", width=88, height=88),
                     html.Div([picker(name, label, p["player_id"], beside), html.P([html.Span(ui.flag_name(p["ioc"])), *([html.Span(", ", className="hh-comma"), html.Span(now)] if now else [])]),
                               dcc.Link("Player page", href=f"/player/{p['player_id']}", title=f"All about {p['name']}")], className="hh-who")], className="hh-side")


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

    def weeks(p, kind="official"):
        return next((w[kind] for w in queries.weeks_at_top(p["tour"]) if w["player_id"] == p["player_id"]), 0)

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
    lists = f"{'the lists began' if pa['tour'] == 'M' else 'our lists begin'} in {charts.LISTS[pa['tour']]}"
    note = f" Rankings are left out: {lists}, after the best years of {' and '.join(early)}." if early else f" Rankings are from the official lists, to {ui.official_end(pa['tour'])}." if pa["rank_now"] or pb["rank_now"] else ""
    if note and not early and (weeks(pa, "guess") or weeks(pb, "guess")):
        note += " Estimated weeks are not counted."
    return rows, f"The better number is in colour.{note}"


def statistics(real, na, nb):
    """What both did in the meetings that have statistics: a table and how many there are."""
    ta = metrics.total_rates(real)
    if ta["ace_pct"] != ta["ace_pct"]:
        return None
    tb = metrics.total_rates(real.rename(columns={c: c.removeprefix("opp_") if c.startswith("opp_") else f"opp_{c}" for c in metrics.STAT_COLUMNS}))

    def show(t, k):
        return f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k])
    rows = [(label, show(ta, k), show(tb, k), 0 if show(ta, k) == show(tb, k) or ta[k] != ta[k] or tb[k] != tb[k] else 1 if (ta[k] > tb[k]) == up else -1) for k, (label, _, up) in metrics.RATES.items()]
    return tape(rows, na, nb), int((real.svpt.fillna(0) > 0).sum())


def chance(pa, pb):
    """Who the ratings favour: a share of 100 matches, then by surface. Nothing before both have enough rated matches."""
    a, b, na, nb = pa["player_id"], pb["player_id"], pa["name"], pb["name"]
    rated = [queries.ratings(p).get("All") for p in (a, b)]
    if not all(r and r["played"] >= RATED for r in rated):
        return None
    n, today = round(100 * queries.win_chance(a, b)), queries.playing(pa) and queries.playing(pb)
    full, rest = divmod(n, 4)
    dots = html.Div(className="hh-hundred", role="img", style={"--full": f"{4 * full}%", "--col": f"{100 * full / 24:.3f}%", "--rest": f"{25 * rest}%"}, **{"aria-label": f"{n} of 100 matches to {na}, {100 - n} to {nb}"})

    def lines(best):
        rows = [(s, queries.win_chance(a, b, s, best)) for s in ("Hard", "Clay", "Grass")]
        return [balance(s, c, 1 - c, f"{100 * c:.0f}%", f"{100 - round(100 * c)}%") for s, c in rows]
    groups = [html.Div([html.H3("Best of three sets"), *lines(3)])]
    if a[0] == "M":
        groups.append(html.Div([html.H3("Best of five, as at Grand Slams"), *lines(5)]))
    old = [f"{p['name']}'s is from {r['last_date']:%b %Y}" for p, r in zip((pa, pb), rated, strict=True) if not queries.playing(p)]
    return ui.card(html.H2("Who would win now?" if today else "Who would win, by their last ratings?"),
                   html.Div([html.Div(f"{n}%", className="hh-chance a"), html.Div(f"{100 - n}%", className="hh-chance b"), dots], className="hh-today"),
                   html.P([f"In 100 matches {'today' if today else 'at their last ratings'}, best of three sets, ", html.Strong(na), f" would win about {n} and ", html.Strong(nb), f" about {100 - n}."], className="hh-means"),
                   html.Div(groups, className="hh-groups"),
                   html.P([f"From {'the latest' if today else 'the last'} Elo rating of each, scaled to match results since 2015. ", f"{' and '.join(old)}. " if old else "", dcc.Link("What a lead is worth", href=ui.url("/elo", tour="W" if a[0] == "W" else None) + "#lead")], className="note"))


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else f"{n:,}"


def kind(tier, status):
    """What a meeting is that does not count."""
    return "walkover" if status == "W/O" else OUTSIDE[tier]


def aside(f, na, nb):
    """What the score leaves out, in one line: "Plus one Challenger match, won by Carlos Alcaraz." And whether all or some of the matches in it were below tour level."""
    real, said, parts = f[f.scored], [], []
    low = int((~real.tier.isin(queries.TOUR)).sum())
    if low:
        said.append("They have not met at tour level." if low == len(real) else f"{number(low).capitalize()} of them {'was' if low == 1 else 'were'} below tour level.")
    left = [(kind(r.tier, r.status), r.won) for r in f[~f.scored].itertuples()]
    for word in sorted({w for w, _ in left}, key=[*OUTSIDE.values(), "walkover"].index):
        wins = [won for w, won in left if w == word]
        n, won = len(wins), sum(wins)
        who = "" if word == "walkover" else f" ({won}-{n - won})" if 0 < won < n else f", {'' if n == 1 else 'both ' if n == 2 else 'all '}won by {na if won else nb}"
        parts.append(f"{number(n)} {word}{'' if n == 1 else 'es' if word.endswith('match') else 's'}{who}")
    if parts:
        said.append(f"{'Plus' if len(real) else 'Only'} {', and '.join(filter(None, [', '.join(parts[:-1]), parts[-1]]))}.")
    return " ".join(said)


def level(real):
    """The level at which Records Search finds the matches of the score, and no others."""
    return None if real.tier.isin(queries.TOUR).all() else "pro"


def cuts(real, a, b):
    """The score by surface and where it matters most. Each part opens its matches."""
    parts = [(s, real[real.surface == s], {"surface": s}) for s in ("Hard", "Clay", "Grass", "Carpet")]
    parts += [("Grand Slams", real[real.tier == "G"], {"event": "GS"}), ("Finals", real[queries.finals(real)], {"round": "F"}), ("Deciding sets", real[queries.deciders(real)], None)]
    return html.Div([balance(label, int(g.won.sum()), int((~g.won).sum()), href=ui.url("/records", player=a, opponent=b, **more, level=level(real)) if more else None) for label, g, more in parts if len(g)], className="hh-cuts")


def meetings(f, a, b):
    """The list, newest first, with the score after each match. What does not count has a quiet mark. The day is known only for some; else the month."""
    rows, x, y = [], 0, 0
    for r in f.to_dict("records"):
        if r["scored"]:
            x, y = x + bool(r["won"]), y + (not r["won"])
        event = dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["player_id"][0], name=r["event"], season=r["season"])) if r["tier"] in queries.TOUR and r["tier"] != "D" else r["event"]
        details = [x for x in (r["round"], r["surface"].lower() if isinstance(r["surface"], str) else None) if isinstance(x, str)]
        rows.append({"d": ui.day(r["played"]) or f"{r['day']:%b %Y}", "e": [event, html.Span("".join(f", {x}" for x in details), className="hh-more"), None if r["scored"] else html.Span(f"{kind(r['tier'], r['status']).removesuffix(' match').capitalize()}, not counted", className="hh-off")], "s": r["surface"], "r": r["round"],
                     "w": html.Span(a if r["won"] else b, className=f"hh-won {'a' if r['won'] else 'b'}"), "c": r["score"], "n": f"{x}-{y}" if r["scored"] else "",
                     "t": f"{int(r['minutes']) // 60}:{int(r['minutes']) % 60:02d}" if r["minutes"] == r["minutes"] and r["minutes"] else ""})
    columns = {"d": "Date", "e": "Tournament", "s": "Surface", "r": "Round", "w": "Winner", "c": "Score", "n": "Balance", **({"t": "Time"} if any(r["t"] for r in rows) else {})}
    off = int((~f.scored).sum())
    return ui.table(columns, rows[::-1], numeric=("t", "n"), first=10, what=f"matches, {off} not counted" if off else "meetings")


def great(tour, but=(), most=None):
    """The rivalries of one tour with their scores, the newest first."""
    known, scores = queries.players(p for two in GREAT[tour] for p in two), queries.rivalries(GREAT[tour])

    def link(a, b):
        x, y = known[a], known[b]
        return html.Li(dcc.Link([html.Span([ui.flag(x["ioc"]), html.Span(x["name"])]), html.Span([html.B(scores[a, b][0]), html.B(scores[a, b][1])]), html.Span([html.Span(y["name"]), ui.flag(y["ioc"])])], href=ui.url("/h2h", a=a, b=b)))
    return html.Ul([link(*two) for two in scores if set(two) != set(but)][:most], className="hh-great")


# ---- the page ----

def layout(a=None, b=None, **_):
    two = pair(a, b)
    return page(*two, None if two == (a, b) else (a, b))


@queries.cached(keep=2)
def page(a, b, asked):
    """asked: the address, if it does not name these two players."""
    pa, pb = queries.player(a) if a else None, queries.player(b) if b else None
    ready = pa and pb and a != b and a[0] == b[0]
    return html.Div([ui.heading("Head to Head", "Every meeting of any two players since 1877.", at="/h2h"), *(match(pa, pb, asked) if ready else start(pa, pb)), dcc.Location(id="h2h-go", refresh="callback-nav")], className="stack hh-page", id="h2h-page", **({"data-title": f"{pa['name']} v {pb['name']}"} if ready else {}))


def start(pa, pb):
    """No pair yet: two fields, and rivalries to look at."""
    a, b = pa["player_id"] if pa else None, pb["player_id"] if pb and pb is not pa else None
    return [html.Section([html.Div([picker("h2h-a", "Player", a, b), html.Span("v", className="hh-v"), picker("h2h-b", "Opponent", b, a)], className="hh-choose"),
                          html.P("Choose two different players.", className="hh-story", role="status") if pa and pb else None], className="card hh-board"),
            ui.card(html.H2("Great rivalries"), html.Div([html.Div([html.H3(name), great(tour)]) for tour, name in ui.TOUR_NAMES.items()], className="hh-two")),
            ui.onward(ui.mine("The strongest now, by Elo", "/elo"), dcc.Link("Compare up to eight players", href="/stats"), ui.mine("The latest champions and upsets", "/latest"))]


def match(pa, pb, asked):
    a, b, tour = pa["player_id"], pb["player_id"], pa["tour"]
    if pa["name"] == pb["name"]:
        pa, pb = ({**p, "name": f"{p['name']} (from {p['first_season']})"} for p in (pa, pb))
    na, nb = pa["name"], pb["name"]
    f = queries.career(a)
    f = f[f.opp_id == b]
    real = f[f.scored]
    w, n = int(real.won.sum()), len(real)

    # the score
    if n:
        last = real.iloc[-1]
        when = f" in {last.season}. " if n == 1 or real.season.iloc[0] == last.season else f" from {real.season.iloc[0]} to {last.season}. "
        story = [html.A(f"{n} meeting{'s' if n > 1 else ''}", href="#meetings"), when, html.Strong(na if last.won else nb), f" won {'the last one' if n > 1 else 'it'} ", *([html.Span(last.score, className="hh-sets"), " "] if isinstance(last.score, str) else []), f"({last.event}, {last.day:%b %Y})."]
    else:
        story = [f"{na} and {nb} have {'no meeting that counts' if len(f) else 'never played each other in this database'}."]
    note = html.P(f"Men and women have separate tours. Here is {na} against {'his' if tour == 'M' else 'her'} main rival.", className="hh-story", role="status") if asked and all(asked) else None
    score = html.Div([html.B(w, className="a"), dcc.Link(html.Span("Swap"), href=ui.url("/h2h", a=b, b=a), className="hh-swap", title="Swap the two sides"), html.B(n - w, className="b")], className="hh-score")
    out = [html.Section([note, html.Div([side(pa, b, "h2h-a", "Player"), score, side(pb, a, "h2h-b", "Opponent")], className="hh-sides"), bar(w, n - w, "hh-bar big") if n else None, html.P(story, className="hh-story"), html.P(aside(f, na, nb), className="hh-aside") if len(f) and (n < len(f) or level(real)) else None,
                         cuts(real, a, b) if n >= CUT else None], className="card hh-board", **{"aria-label": f"{na} against {nb}"})]

    # every meeting
    if len(f):
        chart = [html.P("Matches ahead after every meeting. Each dot is a match, in the colour of its winner.", className="note top"), ui.graph(figure=charts.lead(f, na, nb), className="hh-lead", style={"height": "360px"})] if n >= DRAWN else []
        out.append(ui.card(html.H2("Every meeting" if len(f) > 1 else "Their only meeting"), *chart,
                           html.Div([meetings(f, na, nb), dcc.Link("Filter these matches in Records Search", href=ui.url("/records", player=a, opponent=b, level=level(real) if n else "all")) if len(f) > 1 else None], className="hh-meetings"), id="meetings"))

    # who would win, then the careers
    numbers, about = tale(pa, pb)
    compare = [" ", dcc.Link("Compare all their matches", href=ui.url("/stats", players=f"{a},{b}"))]
    stats = statistics(real, na, nb) if n else None
    careers = ui.card(html.H2("Careers side by side"), tape(numbers, na, nb), html.P([about, *([] if stats else compare)], className="note"))
    first = chance(pa, pb)
    if first:
        lines = charts.elo_lines({na: queries.career(a), nb: queries.career(b)})
        elo = ui.card(html.H2("Elo ratings over time"), ui.graph(figure=lines, className="hh-elo", style={}), html.P(["Strength after every match. ", dcc.Link("How Elo works", href=ui.url("/elo", tour="W" if tour == "W" else None) + "#how")], className="note"))
        out.append(html.Div([first, elo] if stats else [first, careers], className="grid"))
    if stats:
        out.append(html.Div([careers, ui.card(html.H2("Statistics in their meetings"), stats[0], html.P([f"From the {stats[1]} meeting{'s' if stats[1] > 1 else ''} with statistics.", *compare], className="note"))], className="grid"))
    elif first:
        out.append(elo)
    else:
        careers.className = "card hh-alone"
        out.append(careers)
    return [*out, ui.card(html.H2("Great rivalries"), great(tour, (a, b), 6)),
            ui.onward(dcc.Link("Their career lines", href=ui.url("/dynamics", tour="W" if tour == "W" else None, players=f"{a},{b}") + "#careers"), dcc.Link("The strongest now, by Elo", href=ui.url("/elo", tour="W" if tour == "W" else None)), dcc.Link("Another two players", href="/h2h"))]


@callback(Output("h2h-go", "href"), Input(ui.pick("h2h-a"), "value"), Input(ui.pick("h2h-b"), "value"), State("_pages_location", "search"), prevent_initial_call=True)
def go(a, b, search):
    if a and b and a[0] != b[0] and dash.ctx.triggered_id == ui.pick("h2h-b"):
        a, b = b, a         # someone from the other tour comes first, and the page finds the main rival
    new = ui.url("/h2h", a=a, b=b)
    return dash.no_update if not a or not b or new.endswith(search or "?") else new


@callback(Output(ui.pick("h2h-b"), "options", allow_duplicate=True), Input(ui.pick("h2h-a"), "value"), State(ui.pick("h2h-b"), "value"), prevent_initial_call=True)
def opponents(a, b):
    """The first player is chosen: the other list now begins with the likely ones."""
    return options(a) if a and not b else dash.no_update


@callback(Output(ui.pick("h2h-a"), "options", allow_duplicate=True), Input(ui.pick("h2h-b"), "value"), State(ui.pick("h2h-a"), "value"), prevent_initial_call=True)
def players(b, a):
    return options(b) if b and not a else dash.no_update
