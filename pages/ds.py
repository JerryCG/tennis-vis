import json
import math
import random

import dash
import numpy as np
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import theme
from tennisvis.charts.compare import Scale, finish, trace_id
from tennisvis.charts.lines import short_names

dash.register_page(__name__, name="DSTennis", title="DSTennis: what goes with winning | TennisVis")

# key: (label, words for "more of it", size of a natural step). A percentage is the default kind.
MEASURES = {
    "win_pct": ("Matches won (%)", "matches won", 1), "points_won": ("Total points won (%)", "points won", 1), "dominance": ("Dominance ratio", None, 0.1), "ace": ("Aces (%)", "aces", 1),
    "df": ("Double faults (%)", "double faults", 1), "first_in": ("First serves in (%)", "first serves in", 1), "first_won": ("First-serve points won (%)", "first-serve points won", 1),
    "second_won": ("Second-serve points won (%)", "second-serve points won", 1), "return_won": ("Return points won (%)", "return points won", 1), "bp_saved": ("Break points saved (%)", "break points saved", 1),
    "bp_won": ("Break points won (%)", "break points won", 1), "breakers": ("Tie-breaks won (%)", "tie-breaks won", 10), "deciders": ("Deciding sets won (%)", "deciding sets won", 10),
    "height": ("Height (cm)", None, 10), "matches": ("Matches", None, 100), "titles": ("Titles", None, 10), "elo_peak": ("Best Elo rating", None, 100), "log_rank": ("Best ranking (log)", None, math.log(2)),
}
FEATURES = {k: v[0] for k, v in MEASURES.items()}
GROUPS = {      # of the factors in the second chart
    "Serve": ("ace", "df", "first_in", "first_won", "second_won"), "Return": ("return_won", "bp_won"), "Big points": ("bp_saved", "breakers", "deciders"), "Player": ("height", "matches"),
    "Results, which nearly repeat winning": ("win_pct", "points_won", "dominance", "titles", "elo_peak", "log_rank"),
}
MEANING = {
    "dominance": "Dominance ratio: the share of return points won, divided by the share of service points lost. Above 1 usually wins.",
    "log_rank": "Rankings are on a log scale: from No. 1 to No. 2 is as far as from No. 100 to No. 200.",
    "elo_peak": "Elo is a strength score that moves after every match.",
}
ASK = (("Do small edges win?", "win_pct", "dominance"), ("Does height help the serve?", "ace", "height"), ("Does height hurt the return?", "return_won", "height"),
       ("Do big servers win more?", "win_pct", "ace"), ("Is the second serve key?", "win_pct", "second_won"))
LEAST = ("50", "100", "200", "300")       # matches with statistics
TOGETHER = ["ace", "df", "first_in", "second_won", "return_won"]
RANKS = [1, 2, 3, 5, 10, 20, 50, 100, 200]
GRAPH = {"displayModeBar": False, "responsive": True}


def name(key):
    """A measure in the middle of a sentence: "aces", "best Elo rating"."""
    label = FEATURES[key].split(" (")[0]
    return label[0].lower() + label[1:]


def words(key, change):
    """A difference between players in words: 1.2 percentage points more aces."""
    up, size, what = change >= 0, abs(change), MEASURES[key][1]
    if key == "log_rank":
        by = math.exp(size)
        return f"a best ranking {'twice as' if abs(by - 2) < 0.02 else f'{by:.2g} times as'} far from No. 1" if up else f"a best ranking {by:.2g} times closer to No. 1"
    if key == "dominance":
        return f"a dominance ratio {size:.2g} {'higher' if up else 'lower'}"
    if key == "elo_peak":
        return f"a best Elo rating {size:.0f} points {'higher' if up else 'lower'}"
    if key == "height":
        return f"{size:.2g} cm {'more' if up else 'less'} height"
    if key in ("matches", "titles"):
        return f"{size:,.{0 if size >= 10 else 1}f} {'more' if up else 'fewer'} {key}"
    number = f"{size:.1f}".removesuffix(".0") if size >= 0.1 else f"{size:.2f}"
    return f"{number} percentage point{'' if number == '1' else 's'} {'more' if up else 'fewer'} {what}"


def show(key, v):
    """One player's value of a measure."""
    return f"{math.exp(v):.0f}" if key == "log_rank" else f"{v:.2f}" if key == "dominance" else f"{v:.0f}" if key == "elo_peak" else f"{v:,.0f}" if key in ("matches", "titles", "height") else f"{v:.1f}"


def minus(v, digits):
    """A number with a real minus sign."""
    return f"{v:.{digits}f}".replace("-", "−")


def signed(v, digits):
    return f"{v:+.{digits}f}".replace("-", "−")


def measure(id, value, label):
    """A menu inside a question. The unit shows only in its list."""
    options = [{"label": html.Span([html.Span(name(k), className="ds-name"), html.Span(v[len(name(k)):], className="hint")]), "value": k, "search": v} for k, v in FEATURES.items()]
    return html.Span([html.Span(label, className="label"), dcc.Dropdown(id=id, options=options, value=value, clearable=False, maxHeight=460)], className="field ds-menu")


def question(*parts):
    return html.Div(parts, role="heading", className="ds-question", **{"aria-level": "2"})


def layout(**given):
    """The address may hold the choices. Anything unknown in it is left out."""
    def known(key, options, usual):
        return given.get(key) if given.get(key) in options else usual
    tour, least = known("tour", ui.TOUR_NAMES, "M"), int(known("min", LEAST, "100"))
    y2, together = known("y2", FEATURES, "win_pct"), [k for k in given["x2"].split(",") if k in FEATURES] if given.get("x2") else TOGETHER
    options, shown = who(tour, least, (given.get("show") or "").split(","))
    return html.Div([
        ui.heading("DSTennis", "What goes with winning. These are links, not causes.", "/ds",
                   ui.field("Players with", ui.choice("ds-min", {int(n): f"{n}+ matches with statistics" for n in LEAST}, least, clearable=False), "ds-least"), ui.tour_switch("ds-tour", tour)),
        dcc.Store(id="ds-small"), html.Div(id="ds-go", hidden=True),
        html.Div([html.Span("Try"), *[html.Button(text, id={"type": "ds-ask", "i": i}, type="button") for i, (text, *_) in enumerate(ASK)]], className="try", role="group", **{"aria-label": "Questions to try"}),
        html.Section([
            question("Do ", measure("ds-x", known("x", FEATURES, "dominance"), "First measure"), " and ", measure("ds-y", known("y", FEATURES, "win_pct"), "Second measure"), " go together?"),
            html.Div([
                html.Div([html.P(id="ds-one-says", className="ds-says"),
                          html.Div([html.Span([html.I(className="ds-key champion"), "Grand Slam champion"]), html.Span([html.I(className="ds-key"), "Other player"]), html.Span([html.I(className="ds-key fitted"), "What is usual, with its 95% band"])], className="tv-key"),
                          html.Div(dcc.Graph(id="ds-one", figure=theme.empty("Loading…", height=600), config=GRAPH, style={"height": "600px"}), className="graph-box", style={"minHeight": "600px"}), html.Div(id="ds-one-note", className="ds-note")], className="ds-main"),
                html.Div([ui.field("Point out players", dcc.Dropdown(id="ds-show", options=options, value=shown, multi=True, placeholder="Type a name", labels={"no_options_found": "Not here: too few matches with statistics"})), html.Div(id="ds-gaps", className="ds-gaps")], className="ds-side"),
            ], className="ds-two")], className="card ds-card"),
        html.Section([
            question("What counts most for ", measure("ds-y2", y2, "What to explain"), " when all is weighed together?"),
            html.Div([
                html.Div([html.P(id="ds-many-says", className="ds-says"), html.Div(dcc.Graph(id="ds-many", figure=theme.empty("Loading…", height=400), config=GRAPH, style={"height": "400px"}), className="graph-box", style={"minHeight": "400px"}), html.Div(id="ds-many-note", className="ds-note")], className="ds-main"),
                html.Div(ui.fold("Choose the factors", *[html.Div([html.Div(group, className="label"), dcc.Checklist(id={"type": "ds-x2", "group": group}, options=pills(keys, y2), value=[k for k in keys if k in together], className="ds-pills")], className="field")
                                                         for group, keys in GROUPS.items()]), className="ds-side ds-factors"),
            ], className="ds-two")], className="card ds-card"),
        ui.onward(dcc.Link("Compare players one by one", href="/stats", id="ds-stats"), dcc.Link("The leaders in every statistic", href="/leaderboard", id="ds-leaders"), dcc.Link("What the data covers", href="/about#coverage")),
    ], className="stack", id="ds-page", **{"data-small": "ds-small"})


def pills(keys, y):
    return [{"label": FEATURES[k].split(" (")[0], "value": k, "disabled": k == y} for k in keys]


clientside_callback(        # the address keeps the choices, so a link or the back button brings them back, and the links at the foot take them along
    """(tour, least, y, x, y2, x2, show) => {
        const q = new URLSearchParams(), all = lists => lists.flat().filter(Boolean).sort().join(',');
        const given = { tour: [tour, 'M'], min: [least, 100], y: [y, 'win_pct'], x: [x, 'dominance'], y2: [y2, 'win_pct'], x2: [all(x2) || 'none', '""" + ",".join(sorted(TOGETHER)) + """'], show: [(show || []).join(','), ''] };
        for (const [k, [v, usual]] of Object.entries(given)) if (String(v) !== String(usual)) q.set(k, v);
        if (location.pathname === '/ds') TV.note('/ds' + (q.size ? '?' + String(q).replaceAll('%2C', ',') : ''));
        return ['/stats' + (given.show[0] ? '?players=' + given.show[0] : ''), '/leaderboard' + (tour === 'W' ? '?tour=W' : '')];
    }""", Output("ds-stats", "href"), Output("ds-leaders", "href"), Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y", "value"), Input("ds-x", "value"), Input("ds-y2", "value"), Input({"type": "ds-x2", "group": ALL}, "value"), Input("ds-show", "value"))
# a question sets both menus, and the one that is asked now is marked
clientside_callback("""clicks => { const id = dash_clientside.callback_context.triggered_id; return id && clicks.some(Boolean) ? """ + json.dumps([ask[1:] for ask in ASK]) + """[id.i] : Array(2).fill(dash_clientside.no_update); }""",
                    Output("ds-y", "value"), Output("ds-x", "value"), Input({"type": "ds-ask", "i": ALL}, "n_clicks"), prevent_initial_call=True)
clientside_callback("(y, x) => " + json.dumps([ask[1:] for ask in ASK]) + ".map(a => String(a[0] === y && a[1] === x))", Output({"type": "ds-ask", "i": ALL}, "aria-pressed"), Input("ds-y", "value"), Input("ds-x", "value"))
clientside_callback("() => TV.small()", Output("ds-small", "data"), Input("ds-page", "id"))       # and data-small tells it later changes
# A click on a dot opens the player. Not on touch screens, where a tap shows the numbers.
clientside_callback("""click => { const id = click && click.points[0].id; if (id && matchMedia('(hover: hover)').matches) TV.go('/player/' + id); return ''; }""",
                    Output("ds-go", "children"), Input("ds-one", "clickData"), prevent_initial_call=True)


@queries.cached
def data(tour, least):
    f = queries.features(tour, least).copy()
    f["log_rank"] = np.log(f.best_rank.astype(float))
    return f.sort_values("player_id")


def ols(y, x):
    """Least squares with an intercept. Returns coefficients, robust (HC1) standard errors, R squared and the robust variance matrix."""
    x = np.column_stack([np.ones(len(y)), x])
    if len(y) <= x.shape[1] or np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    inv = np.linalg.inv(x.T @ x)
    b = inv @ x.T @ y
    e = y - x @ b
    v = inv @ (x.T * e ** 2) @ x @ inv * len(y) / (len(y) - x.shape[1])
    spread = ((y - y.mean()) ** 2).sum()
    return b, np.sqrt(np.diag(v)), 1 - (e ** 2).sum() / spread if spread else np.nan, v


# ---- one factor ----

def span(*values, room=0.05):
    """The scale of an axis: everything on it, with a little room."""
    low, high = min(float(np.min(v)) for v in values), max(float(np.max(v)) for v in values)
    pad = (high - low) * room or 1
    return Scale(low - pad, high + pad)


def axis(fig, which, key, scale):
    """Range, ticks and title of one axis. Ranks are fitted as logarithms but read as ranks."""
    ranks = [r for r in RANKS if 0 <= scale(math.log(r)) <= 1]
    ticks = dict(range=[0, 1], tickvals=[float(scale(math.log(r))) for r in ranks], ticktext=[str(r) for r in ranks]) if key == "log_rank" else scale.ticks(6, lambda v: f"{v:,g}")
    getattr(fig, f"update_{which}axes")(showline=False, title=dict(text=FEATURES[key].replace("(log)", "(log scale)"), font=dict(color=theme.INK, size=16), standoff=10), **ticks)


PLACES = [("middle right", 10, 0), ("middle left", -10, 0), ("middle center", 0, 17), ("middle center", 0, -17), ("middle left", -7, 13), ("middle right", 7, -13), ("middle right", 7, 13), ("middle left", -7, -13),
          ("middle left", 9, -18), ("middle right", -9, 18), ("middle left", 9, 18), ("middle right", -9, -18)]
# further away, at the end of a thin line
FAR = [("middle right" if x > 0 else "middle left", r * x, r * y) for r in (28, 40, 54, 70, 88) for x, y in [(math.cos(a), math.sin(a)) for a in np.radians([20, 38, 56, 124, 142, 160, 200, 218, 236, 304, 322, 340])]]


def crosses(link, box):
    """Whether a thin line, as a few points on it, runs through a box."""
    return link is not None and bool(((link[0] > box[0]) & (link[0] < box[1]) & (link[1] > box[2]) & (link[1] < box[3])).any())


def spots(i, long, far, px, py, band, w, h):
    """The places for one name, best first: [(cost, box, line to it, x, y, side)]. None is on the fitted line, and one that covers a dot costs 100."""
    out = []
    for n, (side, dx, dy) in enumerate(PLACES + FAR if far else PLACES):
        x, y, away = px[i] + dx, py[i] + dy, n >= len(PLACES)
        left = x - {"right": 0, "left": long, "center": long / 2}[side.split()[1]]
        box = left - 4, left + long + 4, y - 10, y + 10
        low, high = band(np.linspace(box[0], box[1], 7))
        if box[0] < 0 or box[1] > w or box[2] < 0 or box[3] > h or ((low < box[3]) & (high > box[2])).any():
            continue
        under = (px > box[0] - 4) & (px < box[1] + 4) & (py > box[2] - 3) & (py < box[3] + 3)
        under[i] = False
        cost, link = 100 * int(under.sum()), None
        if away:
            link = np.linspace(px[i], x, 9), np.linspace(py[i], y, 9)
            low, high = band(link[0])
            touched = np.hypot(px[:, None] - link[0], py[:, None] - link[1]).min(1) < 6
            cost += math.hypot(dx, dy) + 40 * bool(((link[1] > low) & (link[1] < high)).any()) + 15 * int(touched.sum())
        out.append((cost, box, link, x, y, side))
    return sorted(out, key=lambda s: s[0])


def name_dots(names, px, py, stars, band, w, h):
    """Names for dots, the most important first: [(row, x, y, side, far away?)] in pixels.
    The first `stars` get a name if there is a way: one that finds no good place chooses earlier in the next try. The others fill the gaps.
    px, py: the dots, w, h: the size of the plot. band: the lower and upper edge of the fitted line at some places."""
    def put(rows, taken, most):
        out = dict(taken)
        for i in rows:
            for spot in places[i]:
                _, a, link, *_ = spot
                if spot[0] <= most and not any(a[0] < b[1] and a[1] > b[0] and a[2] < b[3] and a[3] > b[2] or crosses(link, b) or crosses(other, a) for _, b, other, *_ in out.values()):
                    out[i] = spot
                    break
        return out
    places = [spots(i, 7.4 * len(n), i < stars, px, py, band, w, h) for i, n in enumerate(names)]
    order, best, dice = list(range(stars)), None, random.Random(1)       # always the same tries
    for _ in range(60):
        out = put(order, {}, 1e9)
        costs = [out[i][0] if i in out else 300 + 100 * (stars - i) for i in range(stars)]
        if best is None or sum(costs) < best[0]:
            best = sum(costs), out
        poor = [i for i in order if costs[i] >= 100]
        if not poor:
            break
        rest = [i for i in order if i not in poor]
        dice.shuffle(rest)
        order = poor + rest
    out = put(range(stars, len(names)), best[1], 0)
    return [(i, x, y, side, link is not None) for i, (_, _, link, x, y, side) in list(out.items())[:stars + 6]]


@callback(Output("ds-one", "figure"), Output("ds-one", "style"), Output("ds-one-note", "children"), Output("ds-one-says", "children"), Output("ds-gaps", "children"),
          Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y", "value"), Input("ds-x", "value"), Input("ds-show", "value"), Input("ds-small", "data"))
@queries.cached(keep=40)
def one(tour, least, y, x, shown=None, small=False):
    if small is None:       # the browser has not said yet
        raise dash.exceptions.PreventUpdate
    height = 420 if small else 600
    box = {"height": f"{height}px"}
    f = data(tour, least).dropna(subset=list({x, y}))
    fit = ols(f[y].to_numpy(float), f[[x]].to_numpy(float)) if x != y else None
    if fit is None:
        return theme.empty("Choose two different measures.", height=height), box, None, None, None
    b, se, r2, v = fit
    f = f.assign(usual=b[0] + b[1] * f[x].astype(float))
    if y == "log_rank":
        f["usual"] = f.usual.clip(lower=0)      # nobody is better than No. 1
    f["gap"] = f[y] - f.usual
    first = set(f.player_id) & set((shown or ())[:theme.MAX_PLAYERS])

    line = np.linspace(float(f[x].min()), float(f[x].max()), 40)
    middle, half = b[0] + b[1] * line, 1.96 * np.sqrt(v[0, 0] + 2 * line * v[0, 1] + line ** 2 * v[1, 1])
    across, up = span(f[x], room=0.06), span(f[y], middle)
    across, up = Scale(across.low, across.low + across.size * 1.13), Scale(up.low, up.low + up.size * 1.05)       # room for the names of the best, who are often at the top right
    if y == "log_rank":         # No. 1 belongs on top
        up = Scale(up.low + up.size, up.low)
    f = f.assign(x_=across(f[x]).round(4), y_=up(f[y]).round(4))
    fig = go.Figure()
    fig.add_scatter(x=across(np.r_[line, line[::-1]]), y=up(np.r_[middle + half, (middle - half)[::-1]]), mode="lines", line=dict(width=0, simplify=False), fill="toself", fillcolor=theme.fade(theme.INK, 0.16), hoverinfo="skip", uid="band")
    fig.add_scatter(x=across(line), y=up(middle), mode="lines", line=dict(color=theme.INK, width=3, simplify=False), hoverinfo="skip", uid="line")
    size = 9 if small else 11
    for part, color, uid in ((f[f.slams == 0], theme.fade(theme.TEAL, 0.72), "others"), (f[f.slams > 0], theme.ORANGE, "champions")):
        told = part.player_id.isin(first)
        fig.add_scatter(x=part.x_, y=part.y_, ids=part.player_id, mode="markers", uid=uid, marker=dict(color=color, opacity=1, size=[size + 7 if t else size for t in told], line=dict(color=[theme.INK if t else theme.CARD for t in told], width=[2.5 if t else 1 for t in told])),
                        customdata=[[n, show(x, a), show(y, c), show(y, u)] for n, a, c, u in zip(part.name, part[x], part[y], part.usual, strict=True)],
                        hovertemplate="<b>%{customdata[0]}</b><br>" + FEATURES[x] + ": <b>%{customdata[1]}</b><br>" + FEATURES[y] + ": <b>%{customdata[2]}</b>, usual %{customdata[3]}<extra></extra>")
    w, h = (280, 350) if small else (700, 530)      # the plot in pixels, roughly: in a wider one the names only get more room

    def band(at):
        x_ = across.low + at / w * across.size
        middle, half = b[0] + b[1] * x_, 1.96 * np.sqrt(v[0, 0] + 2 * x_ * v[0, 1] + x_ ** 2 * v[1, 1])
        edges = np.sort([up(middle - half) * h, up(middle + half) * h], axis=0)
        return edges[0] - 2, edges[1] + 2
    known = f.assign(first=f.player_id.isin(first)).sort_values(["first", "slams", "titles"], ascending=False)
    names, points = known.name.tolist()[:60], (known.x_.to_numpy() * w, known.y_.to_numpy() * h)
    if small:
        names = short_names(names)
    named = name_dots(names, *points, min(len(names), (6 if small else 10) + len(first)), band, w, h)
    links = []
    for i, a, c, _, far in named:
        if far:         # a thin line, from the edge of the dot to the name
            px, py = points[0][i], points[1][i]
            start = 9 / math.hypot(a - px, c - py)
            links += [((px + (a - px) * start) / w, (py + (c - py) * start) / h), (a / w, c / h), (None, None)]
    this = x, y, tour, least, *(shown or ())        # new traces each time: the old names leave, the new ones appear when the dots have landed
    fig.add_scatter(x=[p[0] for p in links], y=[p[1] for p in links], mode="lines", line=dict(color=theme.MUTED, width=1.5), hoverinfo="skip", uid=trace_id("links", *this))
    fig.add_scatter(x=[a / w for _, a, *_ in named], y=[c / h for _, _, c, *_ in named], mode="text", text=[names[i] for i, *_ in named], textposition=[side for *_, side, _ in named],
                    textfont=dict(color=theme.INK, size=14, weight=[700 if i < len(first) else 500 for i, *_ in named]), hoverinfo="skip", uid=trace_id("names", *this), cliponaxis=False)
    finish(fig, height=height, left=52, right=10, top=8, bottom=54, small=small, time=700)
    axis(fig, "x", x, across)
    axis(fig, "y", y, up)

    step = MEASURES[x][2]
    sure, falls = abs(b[1]) > 1.96 * se[1], (b[1] < 0) != ("log_rank" in (x, y))        # a smaller ranking is a better one
    says = [html.Strong(answer(r2, sure, falls)), " On average, ", html.B(words(x, step)), " goes with ", html.B(words(y, b[1] * step)), f". The line explains {100 * r2:.0f}% of the differences between these {len(f)} players." + ("" if sure else " So weak a link could also be chance.")]
    note = [html.P(SINCE[tour], className="note"), *meanings(x, y), details(f"{FEATURES[y]} = {minus(b[0], 2)} {'+' if b[1] >= 0 else '−'} {abs(b[1]):.3f} × {FEATURES[x]}. Robust standard error {se[1]:.3f}, R² {r2:.2f}, {len(f)} players. {COUNTED}")]
    return fig, box, note, says, gaps(f, y)


SINCE = {
    "M": "Only tour matches from 1991 on count, because the match statistics begin then. Careers that began earlier are shown in part.",
    "W": "Serve and return count from 2003 on, because the match statistics begin then, and results from 1991 on. Careers that began earlier are shown in part.",
}
COUNTED = ("Each player counts once, whatever the length of the career. Serve and return come from the tour matches that have statistics, matches won, tie-breaks and deciding sets from all tour matches since 1991, "
           "and titles, best ranking and best Elo from the whole career.")


def answer(r2, sure, falls=False):
    """How closely two measures go together, in a word. falls: more of one goes with less of the other."""
    if falls:
        return "Closely, but in opposite directions." if r2 >= 0.5 else "Yes, in opposite directions." if r2 >= 0.15 else "A little, in opposite directions." if r2 >= 0.03 and sure else "Hardly."
    return "Yes, closely." if r2 >= 0.5 else "Yes." if r2 >= 0.15 else "A little." if r2 >= 0.03 and sure else "Hardly."


def meanings(*keys):
    return [html.P(text, className="note") for k, text in MEANING.items() if k in keys]


def details(*lines):
    return html.Details([html.Summary("The regression"), *[html.P(line, className="note") if isinstance(line, str) else line for line in lines]], className="table-view")


def gaps(f, y):
    """The players furthest above and below the line. A gap in the ranking is a ratio, and a smaller number is better."""
    ranks = y == "log_rank"

    def gap(g):
        return f"{math.exp(abs(g)):.1f}× {'worse' if g > 0 else 'better'}" if ranks else f"{'+' if g > 0 else '−'}{show(y, abs(g))}"

    def part(title, rows):
        return html.Div([html.H3(title), ui.table({"p": "Player", "is": "Actual", "u": "Usual", "g": "Gap"}, [
            {"p": ui.player_link(r.player_id, r.name_), "is": show(y, getattr(r, y)), "u": show(y, r.usual), "g": html.B(gap(r.gap), className="ds-gap")} for r in rows.rename(columns={"name": "name_"}).itertuples()],
            numeric=("is", "u", "g"), first=3, what="players")])
    f = f.sort_values("gap", ascending=ranks)
    return [part("Furthest above the line", f.head(7)), part("Furthest below the line", f.tail(7).iloc[::-1])]


# ---- several factors ----

@callback(Output("ds-many", "figure"), Output("ds-many", "style"), Output("ds-many-note", "children"), Output("ds-many-says", "children"),
          Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y2", "value"), Input({"type": "ds-x2", "group": ALL}, "value"), Input("ds-small", "data"))
@queries.cached(keep=40)
def many(tour, least, y, groups, small=False):
    """groups: the chosen factors, one list for each of GROUPS."""
    if small is None:
        raise dash.exceptions.PreventUpdate

    def nothing(text):
        return theme.empty(text, height=300), {"height": "300px"}, None, None
    xs = [x for x in FEATURES if x != y and any(x in (g or ()) for g in groups)]
    if not xs:
        return nothing("Choose at least one factor.")
    f = data(tour, least).dropna(subset=[y, *xs])
    x = f[xs].to_numpy(float)
    sd = np.where(x.std(0) > 0, x.std(0), 1)
    fit = ols(f[y].to_numpy(float), (x - x.mean(0)) / sd) if len(f) else None
    if fit is None:
        return nothing("These factors overlap completely, so their roles cannot be told apart.")
    b, se, r2, _ = fit
    order = np.argsort(-np.abs(b[1:]))
    b, se, sd, xs = b[1:][order], se[1:][order], sd[order], [xs[i] for i in order]
    low, high = b - 1.96 * se, b + 1.96 * se
    colors = [theme.CONTEXT if a < 0 < c else theme.TEAL if v > 0 else theme.ORANGE for v, a, c in zip(b, low, high, strict=True)]
    left, right = min(0, low.min()), max(0, high.max())
    size, across = right - left, Scale(left - (right - left) * 0.05, right + (right - left) * (0.2 if small else 0.09))
    height, names = len(xs) * (64 if small else 54) + 66, [FEATURES[k] for k in xs]
    rows = ((np.arange(len(xs)) + 0.5) / len(xs)) * (0.96 if small else 1) + (0.04 if small else 0)
    fig = go.Figure()
    zero = float(across(0))
    fig.add_scatter(x=[zero, zero], y=[0, 1], mode="lines", line=dict(color=theme.MUTED, width=2), hoverinfo="skip", uid="zero")
    for i, k in enumerate(xs):
        fig.add_scatter(x=across([low[i], high[i]]), y=[rows[i]] * 2, mode="lines", line=dict(color=theme.fade(colors[i], 0.45), width=12), hoverinfo="skip", uid=trace_id("range", k))
    fig.add_scatter(x=across(b), y=rows, ids=xs, mode="markers", marker=dict(size=19, opacity=1, color=colors, line=dict(color=theme.CARD, width=2)), uid="dots",
                    customdata=[[FEATURES[k], signed(v, 2), minus(a, 2), minus(c, 2)] for k, v, a, c in zip(xs, b, low, high, strict=True)],
                    hovertemplate="%{customdata[0]}<br><b>%{customdata[1]}</b>, 95% interval %{customdata[2]} to %{customdata[3]}<extra></extra>")
    fig.add_scatter(x=across(high + size * (0.045 if small else 0.018)), y=rows, mode="text", text=[signed(v, 1) for v in b], textposition="middle right", textfont=dict(color=theme.INK, size=16, weight=650), hoverinfo="skip", uid=trace_id("numbers", len(xs)), cliponaxis=False)
    finish(fig, height=height, left=4 if small else 14 + int(8.4 * max(map(len, names))), right=6, top=4, bottom=58, small=small)
    noun = FEATURES[y].lower().replace("elo", "Elo")
    fig.update_xaxes(showline=False, title=dict(text=f"Change in {noun}" + ("" if small else ", for one standard deviation more"), font=dict(color=theme.INK, size=15), standoff=8), **across.ticks(5 if small else 9, lambda v: minus(v, 2).removesuffix("0").removesuffix("0").removesuffix(".")))
    fig.update_yaxes(range=[1, 0], tickvals=rows, ticktext=[n + "  " for n in names], tickfont=dict(color=theme.INK, size=16), showline=False, showticklabels=not small)
    if small:
        for i, n in zip(rows, names, strict=True):
            fig.add_annotation(x=0, y=i, xref="paper", yref="y", yshift=12, yanchor="bottom", xanchor="left", text=n, showarrow=False, bgcolor=theme.CARD, borderpad=2, font=dict(color=theme.INK, size=15))
    lead = f"{FEATURES[xs[0]].split(' (')[0]}." if low[0] > 0 or high[0] < 0 else "Nothing clearly."
    says = [html.Strong(lead), *([" Of two players who are alike in the other factors, the one with ", html.B(words(xs[0], sd[0])), " has ", html.B(words(y, b[0])), " on average."] if len(xs) > 1 else
                                 [" On average, ", html.B(words(xs[0], sd[0])), " goes with ", html.B(words(y, b[0])), "."])]
    table = ui.table({"f": "Factor", "s": "One standard deviation", "b": "Change in " + noun, "i": "95% interval"},
                     [{"f": FEATURES[k], "s": f"{s:.2f}", "b": signed(v, 2), "i": f"{minus(a, 2)} to {minus(c, 2)}"} for k, s, v, a, c in zip(xs, sd, b, low, high, strict=True)], numeric=("s", "b", "i"))
    note = [html.P("Factors overlap: good servers also win more tie-breaks. Here each one gets only its own part. A dot is the change for a typical step up, one standard deviation, and the band its 95% interval. A grey band includes zero, so the direction is not clear.", className="note"),
            *meanings(y, *xs), details(f"R² {r2:.2f}, {len(f)} players, robust intervals. {COUNTED}", table)]
    return fig, {"height": f"{height}px"}, note, says


@callback(Output("ds-show", "options"), Output("ds-show", "value"), Input("ds-tour", "value"), Input("ds-min", "value"), State("ds-show", "value"))
def who(tour, least, shown):
    f = data(tour, least).sort_values(["slams", "titles"], ascending=False)
    ids = set(f.player_id)
    return [{"label": n, "value": i} for i, n in zip(f.player_id, f.name, strict=True)], [i for i in shown or [] if i in ids]


@callback(Output({"type": "ds-x2", "group": ALL}, "options"), Input("ds-y2", "value"), prevent_initial_call=True)
def factors(y):
    return [pills(keys, y) for keys in GROUPS.values()]
