import math

import dash
import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, callback, clientside_callback, dcc, html

from tennisvis import queries, ui
from tennisvis.charts import theme
from tennisvis.charts.compare import Scale, finish, trace_id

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
RANKS = [1, 2, 3, 5, 10, 20, 50, 100, 200]
GRAPH = {"displayModeBar": False, "responsive": True}
WARNING = "These are associations across players, not effects: players who serve better also differ in other ways. Each player counts once, whatever the length of the career."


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
    return f"{math.exp(v):.0f}" if key == "log_rank" else f"{v:.2f}" if key == "dominance" else f"{v:,.0f}" if key in ("matches", "titles", "elo_peak", "height") else f"{v:.1f}"


def minus(v, digits):
    """A number with a real minus sign."""
    return f"{v:.{digits}f}".replace("-", "−")


def signed(v, digits):
    return f"{v:+.{digits}f}".replace("-", "−")


def switch(id, options, value):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value, inline=True, className="switch")


def measure(id, value):
    return ui.choice(id, FEATURES, value, clearable=False, maxHeight=460)


def section(*children):
    return html.Section(children, className="card ds-card")


def layout(**_):
    def pickers(*fields):
        return html.Div(fields, className="filters")
    return html.Div([
        ui.heading("DSTennis", "What goes with winning? Simple regressions across players, one dot for each."),
        dcc.Store(id="ds-small"), html.Div(id="ds-go", hidden=True),
        ui.card(ui.filters(ui.tour_switch("ds-tour"), html.Div([html.Div("At least this many matches with statistics", className="label"), switch("ds-min", {n: str(n) for n in (50, 100, 200, 300)}, 100)], className="field auto"),
                           ui.field("Point out players", dcc.Dropdown(id="ds-show", options=[], multi=True, placeholder="Type a name"), "wide"))),
        section(html.H2("One factor"), html.P("Each dot is one player over a whole career. The line is what is usual for that value: dots far above it did better than the factor says.", className="note top"),
                pickers(ui.field("Explain", measure("ds-y", "win_pct")), ui.field("With", measure("ds-x", "dominance"))),
                html.P(id="ds-one-says", className="ds-says"),
                html.Div([html.Div([html.Div([html.Span([html.I(className="ds-key champion"), "Grand Slam champions"]), html.Span([html.I(className="ds-key"), "Other players"]),
                                              html.Span([html.I(className="ds-key fitted"), "Fitted line with its 95% band"])], className="tv-key"),
                                    dcc.Graph(id="ds-one", figure=theme.empty("Loading…", height=600), config=GRAPH, style={"height": "600px"}), html.P(id="ds-one-note", className="note")], className="ds-plot"),
                          html.Div(id="ds-gaps", className="ds-gaps")], className="ds-one")),
        section(html.H2("Several factors together"), html.P("Many of these go together: good servers win more tie-breaks too. This model compares players who are alike in all the other chosen factors, so each one gets only its own part.", className="note top"),
                pickers(ui.field("Explain", measure("ds-y2", "win_pct"), "ds-explain"),
                        html.Div([html.Div("With", className="label"), dcc.Checklist(id="ds-x2", options=[{"label": v.removesuffix(" (%)"), "value": k} for k, v in FEATURES.items()], value=["ace", "df", "first_in", "second_won", "return_won"], className="ds-pills")], className="field wide")),
                html.P(id="ds-many-says", className="ds-says"),
                dcc.Graph(id="ds-many", figure=theme.empty("Loading…", height=400), config=GRAPH, style={"height": "400px"}), html.P(id="ds-many-note", className="note"), html.Div(id="ds-many-table")),
        html.P(WARNING, className="note ds-warning"),
    ], className="stack", id="ds-page")


clientside_callback(
    """() => {
        const page = document.getElementById('ds-page'), small = matchMedia('(max-width: 760px)');
        small.onchange = () => { if (document.getElementById('ds-page') === page) dash_clientside.set_props('ds-small', { data: small.matches }); };
        page.media = small;
        return small.matches;
    }""", Output("ds-small", "data"), Input("ds-page", "id"))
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


PLACES = [("middle right", 10, 0), ("middle left", -10, 0), ("middle center", 0, 17), ("middle center", 0, -17), ("middle left", -7, 13), ("middle right", 7, -13), ("middle right", 7, 13), ("middle left", -7, -13)]


def name_dots(f, px, py, first, line, w, h):
    """Names beside the best-known dots: [(row, x, y, side)] in pixels. A name never touches another name, and only the best few may cover a dot or the line.
    px, py: the dots, w, h: the size of the plot. line: the height of the fitted line at a place."""
    order = np.argsort(-(f.name.isin(first).to_numpy() * 1e6 + f.slams.to_numpy(float) * 10 + f.titles.to_numpy(float)))
    boxes, out = [], []
    for n, i in enumerate(order[:60]):
        name, best = f.name.iat[i], None
        must, long = name in first, 7.4 * len(name)
        for side, dx, dy in PLACES:
            a = px[i] + dx - {"right": 0, "left": long, "center": long / 2}[side.split()[1]]
            box = a - 4, a + long + 4, py[i] + dy - 10, py[i] + dy + 10
            if box[0] < 0 or box[1] > w or box[2] < 0 or box[3] > h or any(box[0] < right and box[1] > left and box[2] < top and box[3] > low for left, right, low, top in boxes):
                continue
            ends = line(box[0]), line(box[1])
            under = int(((px > box[0] - 4) & (px < box[1] + 4) & (py > box[2] - 3) & (py < box[3] + 3) & (px != px[i])).sum()) + (min(ends) < box[3] and max(ends) > box[2])
            if best is None or under < best[0]:
                best = under, side, dx, dy, box
        if best and (must or best[0] <= (n < 3)):
            boxes.append(best[4])
            out.append((i, px[i] + best[2], py[i] + best[3], best[1]))
        if len(out) >= 16 + len(first):
            break
    return out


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
        return theme.empty("Choose two different measures.", height=height), box, "", "", None
    b, se, r2, v = fit
    f = f.assign(usual=b[0] + b[1] * f[x].astype(float))
    f["gap"] = f[y] - f.usual
    first = set(f.name[f.player_id.isin((shown or ())[:theme.MAX_PLAYERS])])

    line = np.linspace(float(f[x].min()), float(f[x].max()), 40)
    middle, half = b[0] + b[1] * line, 1.96 * np.sqrt(v[0, 0] + 2 * line * v[0, 1] + line ** 2 * v[1, 1])
    across, up = span(f[x], room=0.08), span(f[y], middle)
    if y == "log_rank":         # No. 1 belongs on top
        up = Scale(up.low + up.size, up.low)
    f = f.assign(x_=across(f[x]).round(4), y_=up(f[y]).round(4))
    fig = go.Figure()
    fig.add_scatter(x=across(np.r_[line, line[::-1]]), y=up(np.r_[middle + half, (middle - half)[::-1]]), mode="lines", line=dict(width=0, simplify=False), fill="toself", fillcolor=theme.fade(theme.INK, 0.16), hoverinfo="skip", uid="band")
    fig.add_scatter(x=across(line), y=up(middle), mode="lines", line=dict(color=theme.INK, width=3, simplify=False), hoverinfo="skip", uid="line")
    size = 9 if small else 11
    for part, color, uid in ((f[f.slams == 0], theme.fade(theme.TEAL, 0.72), "others"), (f[f.slams > 0], theme.ORANGE, "champions")):
        told = part.name.isin(first)
        fig.add_scatter(x=part.x_, y=part.y_, ids=part.player_id, mode="markers", uid=uid, marker=dict(color=color, opacity=1, size=[size + 7 if t else size for t in told], line=dict(color=[theme.INK if t else theme.CARD for t in told], width=[2.5 if t else 1 for t in told])),
                        customdata=[[n, show(x, a), show(y, c), show(y, u)] for n, a, c, u in zip(part.name, part[x], part[y], part.usual, strict=True)],
                        hovertemplate="<b>%{customdata[0]}</b><br>" + FEATURES[x] + ": <b>%{customdata[1]}</b><br>" + FEATURES[y] + ": <b>%{customdata[2]}</b>, usual %{customdata[3]}<extra></extra>")
    w, h = (310, 350) if small else (720, 530)      # the plot in pixels, roughly
    start, slope = float(up(b[0] + b[1] * across.low)) * h, b[1] * across.size / up.size * h / w

    def fitted(at):
        return start + slope * at
    named = name_dots(f, f.x_.to_numpy() * w, f.y_.to_numpy() * h, first, fitted, w, h)
    at = [i for i, *_ in named]
    fig.add_scatter(x=[a / w for _, a, _, _ in named], y=[c / h for _, _, c, _ in named], mode="text", text=f.name.iloc[at], textposition=[side for *_, side in named],
                    textfont=dict(color=theme.INK, size=14, weight=[700 if f.name.iat[i] in first else 500 for i in at]), hoverinfo="skip", uid=trace_id("names", x, y, tour, least, *(shown or ())))     # a new trace each time: the old names leave, the new ones appear when the dots have landed
    finish(fig, height=height, left=52, right=10, top=8, bottom=54, small=small, time=700)
    axis(fig, "x", x, across)
    axis(fig, "y", y, up)

    step = MEASURES[x][2]
    sure = abs(b[1]) > 1.96 * se[1]
    says = ["On average, ", html.B(words(x, step)), " goes with ", html.B(words(y, b[1] * step)), f". The line explains {100 * r2:.0f}% of the differences between these {len(f)} players." + ("" if sure else " So weak a link could also be chance.")]
    note = f"{FEATURES[y]} = {minus(b[0], 2)} {'+' if b[1] >= 0 else '−'} {abs(b[1]):.3f} × {FEATURES[x]}. Robust standard error {se[1]:.3f}, R² {r2:.2f}, {len(f)} players."
    return fig, box, note, says, gaps(f, y)


def gaps(f, y):
    """The players furthest above and below the line. A gap in the ranking is a ratio, and a smaller number is better."""
    ranks = y == "log_rank"

    def gap(g):
        return f"{math.exp(abs(g)):.1f}× {'worse' if g > 0 else 'better'}" if ranks else f"{'+' if g > 0 else '−'}{show(y, abs(g))}"

    def part(title, rows):
        return html.Div([html.H3(title), ui.table({"p": "Player", "is": "Actual", "u": "Usual", "g": "Gap"}, [
            {"p": ui.player_link(r.player_id, r.name_), "is": show(y, getattr(r, y)), "u": show(y, r.usual), "g": html.B(gap(r.gap), className="ds-gap")} for r in rows.rename(columns={"name": "name_"}).itertuples()],
            numeric=("is", "u", "g"))])
    f = f.sort_values("gap", ascending=ranks)
    return [part("Furthest above the line", f.head(7)), part("Furthest below the line", f.tail(7).iloc[::-1])]


# ---- several factors ----

@callback(Output("ds-many", "figure"), Output("ds-many", "style"), Output("ds-many-note", "children"), Output("ds-many-says", "children"), Output("ds-many-table", "children"),
          Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y2", "value"), Input("ds-x2", "value"), Input("ds-small", "data"))
@queries.cached(keep=40)
def many(tour, least, y, xs, small=False):
    if small is None:
        raise dash.exceptions.PreventUpdate
    def nothing(text):
        return theme.empty(text, height=300), {"height": "300px"}, "", "", None
    xs = [x for x in FEATURES if x in (xs or []) and x != y]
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
    says = ["Take two players who are alike in the other factors. The one with ", html.B(words(xs[0], sd[0])), " has ", html.B(words(y, b[0])), " on average."] if len(xs) > 1 else ["On average, ", html.B(words(xs[0], sd[0])), " goes with ", html.B(words(y, b[0])), "."]
    note = f"Dots are the change for one standard deviation, with the other factors held fixed. Bands are 95% intervals (robust); grey ones include zero, so the direction is not clear. R² {r2:.2f}, {len(f)} players."
    table = ui.table_view({"f": "Factor", "s": "One standard deviation", "b": "Change in " + noun, "i": "95% interval"},
                          [{"f": FEATURES[k], "s": f"{s:.2f}", "b": signed(v, 2), "i": f"{minus(a, 2)} to {minus(c, 2)}"} for k, s, v, a, c in zip(xs, sd, b, low, high, strict=True)], numeric=("s", "b", "i"))
    return fig, {"height": f"{height}px"}, note, says, table


@callback(Output("ds-show", "options"), Output("ds-show", "value"), Input("ds-tour", "value"), Input("ds-min", "value"), dash.State("ds-show", "value"))
def who(tour, least, shown):
    f = data(tour, least).sort_values(["slams", "titles"], ascending=False)
    ids = set(f.player_id)
    return [{"label": n, "value": i} for i, n in zip(f.player_id, f.name, strict=True)], [i for i in shown or [] if i in ids]


@callback(Output("ds-x2", "options"), Input("ds-y2", "value"))
def factors(y):
    return [{"label": v.removesuffix(" (%)"), "value": k, "disabled": k == y} for k, v in FEATURES.items()]
