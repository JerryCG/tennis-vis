import dash
import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, callback, html

from tennisvis import queries, ui
from tennisvis.charts import theme

dash.register_page(__name__, name="DSTennis", title="DSTennis: what goes with winning | TennisVis")
FEATURES = {
    "win_pct": "Matches won (%)", "points_won": "Total points won (%)", "dominance": "Dominance ratio", "ace": "Aces (%)", "df": "Double faults (%)", "first_in": "First serves in (%)",
    "first_won": "First-serve points won (%)", "second_won": "Second-serve points won (%)", "return_won": "Return points won (%)", "bp_saved": "Break points saved (%)", "bp_won": "Break points won (%)",
    "breakers": "Tie-breaks won (%)", "deciders": "Deciding sets won (%)", "height": "Height (cm)", "matches": "Matches", "titles": "Titles", "elo_peak": "Best Elo rating", "log_rank": "Best ranking (log)",
}


def layout(**_):
    return html.Div([
        ui.heading("DSTennis", "What goes with winning? Simple regressions across players, one dot or one bar at a time."),
        ui.filters(ui.tour_switch("ds-tour"), ui.field("At least this many matches with statistics", ui.choice("ds-min", [50, 100, 200, 300], 100, clearable=False), "auto")),
        html.Div([
            ui.card(html.H2("One factor"), ui.filters(ui.field("Explain", ui.choice("ds-y", FEATURES, "win_pct", clearable=False)), ui.field("With", ui.choice("ds-x", FEATURES, "dominance", clearable=False))),
                    ui.graph("ds-one", style={"height": "500px"}), html.P(id="ds-one-note", className="note")),
            ui.card(html.H2("Several factors together"), ui.filters(ui.field("Explain", ui.choice("ds-y2", FEATURES, "win_pct", clearable=False)),
                                                                   ui.field("With", ui.choice("ds-x2", FEATURES, ["ace", "df", "first_in", "second_won", "return_won"], multi=True), "wide")),
                    ui.graph("ds-many", style={"height": "500px"}), html.P(id="ds-many-note", className="note")),
        ], className="grid"),
        html.P("These are associations across players, not effects: players who serve better also differ in other ways. Each player counts once, whatever the length of the career.", className="note"),
    ], className="stack")


@queries.cached
def data(tour, least):
    f = queries.features(tour, least).copy()
    f["log_rank"] = np.log(f.best_rank.astype(float))
    return f


def ols(y, x):
    """Least squares with an intercept. Returns coefficients, robust (HC1) standard errors and R squared."""
    x = np.column_stack([np.ones(len(y)), x])
    if len(y) <= x.shape[1] or np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    inv = np.linalg.inv(x.T @ x)
    b = inv @ x.T @ y
    e = y - x @ b
    v = inv @ (x.T * e ** 2) @ x @ inv * len(y) / (len(y) - x.shape[1])
    spread = ((y - y.mean()) ** 2).sum()
    return b, np.sqrt(np.diag(v)), 1 - (e ** 2).sum() / spread if spread else np.nan


@callback(Output("ds-one", "figure"), Output("ds-one-note", "children"), Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y", "value"), Input("ds-x", "value"))
@queries.cached(keep=40)
def one(tour, least, y, x):
    f = data(tour, least).dropna(subset=list({x, y}))
    fit = ols(f[y].to_numpy(float), f[[x]].to_numpy(float)) if x != y else None
    if fit is None:
        return theme.empty("Choose two different measures."), ""
    b, se, r2 = fit
    fig = go.Figure(go.Scatter(x=f[x], y=f[y], mode="markers", text=f.name, name="Players", marker=dict(color=theme.SERIES[0], size=9, opacity=0.75, line=dict(color=theme.CARD, width=1)),
                               hovertemplate="<b>%{text}</b><br>" + FEATURES[x] + ": %{x:.4~g}<br>" + FEATURES[y] + ": %{y:.4~g}<extra></extra>"))
    ends = np.array([f[x].min(), f[x].max()], float)
    fig.add_scatter(x=ends, y=b[0] + b[1] * ends, mode="lines", name="Fitted line", line=dict(color=theme.SERIES[1], width=2.5), hoverinfo="skip")
    theme.style(fig, x=FEATURES[x], y=FEATURES[y], height=500, legend=True)
    note = f"{FEATURES[y]} = {b[0]:.2f} + {b[1]:.3f} × {FEATURES[x]}. Robust standard error {se[1]:.3f}, R² {r2:.2f}, {len(f)} players."
    return fig, note


@callback(Output("ds-many", "figure"), Output("ds-many-note", "children"), Input("ds-tour", "value"), Input("ds-min", "value"), Input("ds-y2", "value"), Input("ds-x2", "value"))
@queries.cached(keep=40)
def many(tour, least, y, xs):
    xs = [x for x in xs or [] if x != y]
    if not xs:
        return theme.empty("Choose at least one factor."), ""
    f = data(tour, least).dropna(subset=[y, *xs])
    x = f[xs].to_numpy(float)
    fit = ols(f[y].to_numpy(float), (x - x.mean(0)) / np.where(x.std(0) > 0, x.std(0), 1)) if len(f) else None
    if fit is None:
        return theme.empty("These factors overlap completely, so their roles cannot be told apart."), ""
    b, se, r2 = fit
    order = np.argsort(-np.abs(b[1:]))
    fig = go.Figure(go.Scatter(
        x=b[1:][order], y=[FEATURES[xs[i]] for i in order], mode="markers", marker=dict(size=12, color=theme.SERIES[0]), error_x=dict(type="data", array=1.96 * se[1:][order], color=theme.SERIES[0], thickness=2.5, width=0),
        customdata=(b - 1.96 * se)[1:][order], hovertemplate="%{y}<br><b>%{x:.2f}</b>, 95% interval %{customdata:.2f} to %{meta}<extra></extra>", meta=None, text=[f"{v:.2f}" for v in (b + 1.96 * se)[1:][order]]))
    fig.update_traces(hovertemplate="%{y}<br><b>%{x:.2f}</b>, 95% interval %{customdata:.2f} to %{text}<extra></extra>")
    fig.add_vline(x=0, line=dict(color=theme.AXIS, width=1.5))
    theme.style(fig, x=f"Change in {FEATURES[y].lower()} when the factor is one standard deviation higher", height=500, legend=False)
    fig.update_yaxes(autorange="reversed", tickfont=dict(color=theme.INK, size=14), showgrid=False, ticksuffix="  ")
    return fig, f"Dots are coefficients with the other factors held fixed, lines are 95% intervals (robust). R² {r2:.2f}, {len(f)} players."
