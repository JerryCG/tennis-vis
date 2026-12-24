"""Charts for one player's career."""

import plotly.graph_objects as go

from . import theme

SLAMS = ("Australian Open", "Roland Garros", "Wimbledon", "US Open")
DEPTH = {"R128": 1, "R64": 2, "R32": 3, "R16": 4, "QF": 5, "SF": 6, "F": 7}
NAMES = {1: "1R", 2: "2R", 3: "3R", 4: "4R", 5: "QF", 6: "SF", 7: "F", 8: "W"}
FULL = {1: "first round", 2: "second round", 3: "third round", 4: "fourth round", 5: "quarterfinal", 6: "semifinal", 7: "final", 8: "champion"}


def slam_timeline(f):
    """Best result at each Slam in each season."""
    g = f[(f.tier == "G") & f["round"].isin(DEPTH)]
    if g.empty:
        return None
    best = {}
    for season, event, round_, won in zip(g.season, g.event, g["round"], g.won, strict=True):
        n = DEPTH[round_] + (1 if won and round_ == "F" else 0)
        best[event, season] = max(best.get((event, season), 0), n)
    years = list(range(int(g.season.min()), int(g.season.max()) + 1))
    z = [[best.get((s, y)) for y in years] for s in SLAMS]
    fig = go.Figure(go.Heatmap(
        z=z, x=[str(y) for y in years], y=list(SLAMS), xgap=2, ygap=2, showscale=False, zmin=1, zmax=8, hoverongaps=False,
        text=[[f"<b>{NAMES[v]}</b>" if v == 8 else NAMES.get(v, "") for v in row] for row in z], texttemplate="%{text}", textfont=dict(color="#ffffff", size=13),
        customdata=[[FULL.get(v, "") for v in row] for row in z], hovertemplate="%{y} %{x}: %{customdata}<extra></extra>",
        colorscale=[[0, "#22262c"], [0.3, "#1d3149"], [0.6, "#184a86"], [0.86, "#1b64be"], [0.861, "#338ced"], [1, "#338ced"]]))
    theme.style(fig, height=250, legend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=theme.INK), ticksuffix="  ")
    fig.update_xaxes(showgrid=False, type="category", side="top")
    return fig


LEVELS = [("Grand Slams", ["G"]), ("Tour Finals and Olympics", ["F", "O"]), ("1000", ["M"]), ("Other tour titles", ["500", "250", "T"])]


def titles_by_season(titles, first, last):
    if not titles:
        return None
    years = list(range(first, last + 1))
    fig = go.Figure()
    for (label, tiers), color in zip(LEVELS, theme.SERIES, strict=False):
        n = [sum(t["season"] == y and t["tier"] in tiers for t in titles) for y in years]
        won = [", ".join(t["name"] for t in titles if t["season"] == y and t["tier"] in tiers) for y in years]
        if any(n):
            fig.add_bar(x=years, y=n, name=label, marker=dict(color=color, line=dict(color=theme.CARD, width=1.5)), customdata=won,
                        hovertemplate="%{x}: <b>%{y}</b><br>%{customdata}<extra>" + label + "</extra>")
    theme.style(fig, y="Titles", legend=True, height=340)
    fig.update_layout(barmode="stack", bargap=0.2)
    fig.update_xaxes(showgrid=False, dtick=1 if len(years) <= 14 else 2)
    fig.update_yaxes(dtick=1 if max(sum(t["season"] == y for t in titles) for y in years) <= 6 else 2)
    return fig


def surface_split(f):
    """Win percentage and record by surface, at tour level."""
    rows = []
    for s in ("Hard", "Clay", "Grass", "Carpet"):
        g = f[(f.surface == s) & (f.status != "W/O")]
        if len(g):
            rows.append((s, 100 * g.won.mean(), int(g.won.sum()), int((~g.won).sum())))
    if not rows:
        return None
    fig = go.Figure(go.Bar(x=[r[1] for r in rows], y=[r[0] for r in rows], orientation="h", marker_color=[theme.SURFACE_COLORS[r[0]] for r in rows],
                           text=[f"{r[1]:.0f}%  ({r[2]}-{r[3]})" for r in rows], textposition="outside", textfont=dict(color=theme.INK, size=14), cliponaxis=False,
                           hovertemplate="%{y}: <b>%{text}</b><extra></extra>"))
    theme.style(fig, height=80 + 44 * len(rows), legend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=theme.INK, size=14), ticksuffix="  ")
    fig.update_xaxes(range=[0, 135], ticks="", showline=False, showticklabels=False, showgrid=False, zeroline=False)
    return fig
