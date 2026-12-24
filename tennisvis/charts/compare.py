"""Charts that compare players. Each takes {name: match rows} in the user's order, and colours follow that order."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .. import metrics
from . import theme
from .density import kde

SLAMS = ("Australian Open", "Roland Garros", "Wimbledon", "US Open")
SHORT = {"Australian Open": "Australian", "Roland Garros": "R. Garros", "Wimbledon": "Wimbledon", "US Open": "US"}
MASTERS = ("Indian Wells Masters", "Miami Masters", "Monte Carlo Masters", "Madrid Masters", "Rome Masters", "Canada Masters",
           "Cincinnati Masters", "Shanghai Masters", "Paris Masters", "Hamburg Masters")


def _share(won):
    return 100 * won.mean() if len(won) else None


def titles(frames, mode="all"):
    """Finals won, by level or by tournament."""
    won = {n: f[["tier", "event"]][f.won & (f["round"] == "F")] for n, f in frames.items()}
    if mode == "gs":
        cats, series = [SHORT[s] for s in SLAMS], {n: [int((f[f.tier == "G"].event == s).sum()) for s in SLAMS] for n, f in won.items()}
    elif mode == "1000":
        events = [e for f in won.values() for e in f[f.tier == "M"].event]
        order = [m for m in MASTERS if m in events] + sorted(set(events) - set(MASTERS))
        cats, series = [m.removesuffix(" Masters") for m in order], {n: [int((f[f.tier == "M"].event == m).sum()) for m in order] for n, f in won.items()}
        if not order:
            return theme.empty("None of these players has won a 1000 title in this selection.")
    else:
        levels = [("Slams", ["G"]), ("1000", ["M"]), ("Tour Finals", ["F"]), ("Olympics", ["O"]), ("Other tour titles", ["500", "250", "T"])]
        cats, series = [c for c, _ in levels], {n: [int(f.tier.isin(t).sum()) for _, t in levels] for n, f in won.items()}
    return theme.bars([*cats, "All"], {n: [*v, sum(v)] for n, v in series.items()}, y="Titles")


def moving_win_rate(frames, window=50):
    fig = go.Figure()
    colors = theme.player_colors(list(frames))
    for name, f in frames.items():
        f = f[f.status != "W/O"]
        if len(f) < window:
            continue
        rate = f.won.astype(float).rolling(window).mean() * 100
        fig.add_scatter(x=list(range(1, len(f) + 1)), y=rate.round(1), name=name, mode="lines", line=dict(color=colors[name], width=2), customdata=f.day.dt.strftime("%b %Y"),
                        hovertemplate="%{y:.0f}% after match %{x} (%{customdata})<extra>" + name + "</extra>")
    if not fig.data:
        return theme.empty(f"No player here has {window} matches in this selection.")
    theme.style(fig, x="Matches played", y=f"Wins in the last {window} matches, %", legend=True)
    fig.update_layout(hovermode="x unified")
    return fig


def win_rate(frames, by="surface", finals=False):
    """Win percentage by surface, by Grand Slam, or by Grand Slam round."""
    if by == "round":
        cats = ["R128", "R64", "R32", "R16", "QF", "SF", "F"]
        pickers = [lambda f, c=c: f[(f.tier == "G") & (f["round"] == c)] for c in cats]
    elif by == "slam":
        cats = [SHORT[s] for s in SLAMS]
        pickers = [lambda f, s=s: f[(f.tier == "G") & (f.event == s)] for s in SLAMS]
    elif by == "level":
        cats = ["Slams", "1000", "Tour Finals", "500", "250", "Other tour"]
        pickers = [lambda f, t=t: f[f.tier == t] for t in ("G", "M", "F", "500", "250", "T")]
    else:
        cats = ["Hard", "Clay", "Grass", "Carpet"]
        pickers = [lambda f, c=c: f[f.surface == c] for c in cats]
    series = {}
    for name, f in frames.items():
        f = f[["won", "tier", "event", "round", "surface"]][(f.status != "W/O") & ((f["round"] == "F") if finals else True)]
        series[name] = [_share(p(f).won) for p in pickers]
    fig = theme.bars(cats, series, fmt="{:.0f}%", y="Matches won, %")
    fig.update_yaxes(range=[0, 112], tickvals=[0, 25, 50, 75, 100])
    return fig


def distribution(frames, rate):
    """How a per-match rate is spread. The dotted line is each player's median match."""
    label = metrics.RATES[rate][0]
    fig, colors, peak = go.Figure(), theme.player_colors(list(frames)), 0
    for name, f in frames.items():
        v = metrics.with_rates(f[metrics.STAT_COLUMNS][f.svpt.fillna(0) >= 20])[rate].dropna()
        v = v.clip(upper=v.quantile(0.995)) if len(v) else v
        curve = kde(v) if len(v) >= 10 else None
        if curve is None:
            continue
        x, y = curve
        peak = max(peak, y.max())
        mid = float(v.median())
        shown = f"{mid:.2f}" if rate == "dominance" else f"{mid:.1f}%"
        fig.add_scatter(x=x, y=y, name=f"{name}: {shown}", mode="lines", line=dict(color=colors[name], width=2), legendgroup=name,
                        hovertemplate="%{x:.2f}" + ("" if rate == "dominance" else "%") + "<extra>" + f"{name}, {len(v):,} matches</extra>")
        fig.add_scatter(x=[mid, mid], y=[0, float(np.interp(mid, x, y))], mode="lines", line=dict(color=colors[name], width=1.5, dash="dot"),
                        showlegend=False, legendgroup=name, hoverinfo="skip")
    if not fig.data:
        return theme.empty("No match statistics for this selection. They start in 1991 for men and 2003 for women.")
    theme.style(fig, x=f"{label} per match" + ("" if rate == "dominance" else ", %"), legend=True)
    fig.update_yaxes(showticklabels=False, showgrid=False, title_text="More matches →", range=[0, peak * 1.08])
    return fig


BREAKS = {
    "faced": ("Break points faced per service point", lambda f: (f.bp_faced.sum(), f.svpt.sum())),
    "saved": ("Break points saved", lambda f: (f.bp_saved.sum(), f.bp_faced.sum())),
    "earned": ("Break points earned per return point", lambda f: (f.opp_bp_faced.sum(), f.opp_svpt.sum())),
    "won": ("Break points won", lambda f: ((f.opp_bp_faced - f.opp_bp_saved).sum(), f.opp_bp_faced.sum())),
}


def break_points(frames, kind="saved"):
    label, count = BREAKS[kind]
    cuts = {"All": lambda f: f, "Slams": lambda f: f[f.tier == "G"], "Finals": lambda f: f[f["round"] == "F"],
            "Hard": lambda f: f[f.surface == "Hard"], "Clay": lambda f: f[f.surface == "Clay"], "Grass": lambda f: f[f.surface == "Grass"]}

    def rate(f):
        a, b = count(f)
        return 100 * a / b if b else None
    keep = ["tier", "round", "surface", "svpt", "opp_svpt", "bp_faced", "bp_saved", "opp_bp_faced", "opp_bp_saved"]
    frames = {n: f[keep][f.svpt.fillna(0) > 0] for n, f in frames.items()}
    series = {n: [rate(cut(f)) for cut in cuts.values()] for n, f in frames.items()}
    if not any(v is not None for s in series.values() for v in s):
        return theme.empty("No match statistics for this selection. They start in 1991 for men and 2003 for women.")
    return theme.bars(list(cuts), series, fmt="{:.1f}%", y=f"{label}, %")


def thrill(frames, kind="wl"):
    frames = {n: f[["won", "status", "best_of", "score", "tier", "breakers", "opp_breakers"]][f.status != "W/O"] for n, f in frames.items()}
    if kind in ("wl", "gswl"):
        if kind == "gswl":
            frames = {n: f[f.tier == "G"] for n, f in frames.items()}
        return theme.bars(["Wins", "Losses"], {n: [int(f.won.sum()), int((~f.won).sum())] for n, f in frames.items()}, y="Matches" if kind == "wl" else "Grand Slam matches")
    turns = {n: metrics.turnarounds(f) for n, f in frames.items()}
    if kind == "bigheart":
        return theme.bars(["Lost first set,<br>won in three", "Lost first two sets,<br>won in five", "Tie-breaks won"],
                          {n: [turns[n]["up3"], turns[n]["up5"], int(f.breakers.sum())] for n, f in frames.items()}, y="Times")
    return theme.bars(["Won first set,<br>lost in three", "Won first two sets,<br>lost in five", "Tie-breaks lost"],
                      {n: [turns[n]["down3"], turns[n]["down5"], int(f.opp_breakers.sum())] for n, f in frames.items()}, y="Times")


def versus_grid(ids, frames):
    """Wins of the row player over the column player."""
    names = list(frames)
    z, text = [], []
    for a in names:
        f = frames[a][frames[a].status != "W/O"]
        row = [f[f.opp_id == ids[b]] if a != b else None for b in names]
        z.append([None if r is None or r.empty else 100 * r.won.mean() for r in row])
        text.append(["" if r is None else "–" if r.empty else f"{int(r.won.sum())}-{int((~r.won).sum())}" for r in row])
    fig = go.Figure(go.Heatmap(z=z, x=names, y=names, text=text, texttemplate="%{text}", textfont=dict(size=15, color="#ffffff"), xgap=2, ygap=2, showscale=False,
                               zmin=0, zmax=100, colorscale=[[0, "#8f3f12"], [0.5, "#383835"], [1, "#1b64be"]], hoverongaps=False,
                               hovertemplate="%{y} against %{x}: <b>%{text}</b><extra></extra>"))
    theme.style(fig, height=480, legend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=theme.INK))
    fig.update_xaxes(side="top", showgrid=False, tickfont=dict(color=theme.INK))
    return fig


def slam_count(rows, names, by="year"):
    """Slam titles so far, by date or by the player's age."""
    fig, colors = go.Figure(), theme.player_colors(names)
    last = max((r["start"] for r in rows), default=None)
    ends = []
    for name in names:
        mine = [r for r in rows if r["name"] == name]
        if not mine:
            continue
        if by == "age":
            mine = [r for r in mine if r["dob"]]
            x = [round((r["start"] - r["dob"]).days / 365.25, 2) for r in mine]
        else:
            x = [r["start"] for r in mine]
        if not x:
            continue
        y = list(range(1, len(x) + 1))
        note = [f"{r['slam']} {r['season']}" for r in mine]
        if by != "age":
            x, y, note = [*x, last], [*y, y[-1]], [*note, "now"]
        fig.add_scatter(x=x, y=y, name=name, mode="lines+markers", line=dict(color=colors[name], width=2, shape="hv"),
                        marker=dict(size=[7] * len(mine) + [0] * (len(x) - len(mine)), color=colors[name]), customdata=note, hovertemplate="<b>%{y}</b> %{customdata}<extra>" + name + "</extra>")
        ends.append(name)
    if not ends:
        return theme.empty("None of these players has won a Grand Slam.")
    theme.style(fig, x="Age" if by == "age" else None, y="Grand Slam titles", legend=True, height=500)
    fig.update_yaxes(rangemode="tozero", dtick=4)
    return fig


def rank_lines(histories, names=None):
    """{name: rank history}. Number 1 is at the top; estimated weeks are dotted."""
    fig, colors = go.Figure(), theme.player_colors(list(histories))
    for name, h in histories.items():
        if h.empty:
            continue
        h = h.copy()
        h["date"] = pd.to_datetime(h.date)
        gaps = h.date.diff().dt.days > 70        # no list, or not ranked: break the line
        for part, dash in ((h[h.kind == "official"], "solid"), (h[h.kind != "official"], "dot")):
            if part.empty:
                continue
            if dash == "dot":
                joined = h[h.kind == "official"].tail(1)
                part = pd.concat([joined, part])
            breaks = part[gaps.reindex(part.index, fill_value=False)].assign(rank=np.nan)
            breaks["date"] = breaks.date - pd.Timedelta(days=1)
            part = pd.concat([part, breaks]).sort_values("date")
            est = dash == "dot"
            fig.add_scatter(x=part.date, y=part["rank"], name=name, legendgroup=name, showlegend=not est, mode="lines", line=dict(color=colors[name], width=2, dash=dash, shape="hv"),
                            hovertemplate="No. %{y}" + (" (estimated)" if est else "") + "<extra>" + name + "</extra>")
    if not fig.data:
        return theme.empty("No ranking history. Lists start in 1973 for men and 1987 for women.")
    theme.style(fig, y="Ranking", legend=len(histories) > 1)
    ticks = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]
    worst = max(np.nanmax(t.y.astype(float)) for t in fig.data)
    fig.update_yaxes(type="log", range=[np.log10(worst * 1.15), np.log10(0.85)], tickvals=ticks, ticktext=[str(t) for t in ticks])
    fig.update_layout(hovermode="x unified")
    return fig


def elo_lines(frames, surface=None, by="date", dobs=None):
    """Elo after every match. `by` is date or age."""
    fig, colors = go.Figure(), theme.player_colors(list(frames))
    for name, f in frames.items():
        f = f[f.elo_after.notna() & (f.day.notna())]
        if f.empty:
            continue
        x = f.day
        if by == "age":
            if not dobs or dobs.get(name) is None or pd.isna(dobs[name]):
                continue
            x = ((f.day - pd.Timestamp(dobs[name])).dt.days / 365.25).round(2)
        fig.add_scatter(x=x, y=f.elo_after, name=name, mode="lines", line=dict(color=colors[name], width=2),
                        customdata=np.stack([f.day.dt.strftime("%d %b %Y"), f.event.fillna("")], axis=1),
                        hovertemplate="<b>%{y:.0f}</b> %{customdata[0]}, %{customdata[1]}<extra>" + name + "</extra>")
    if not fig.data:
        return theme.empty("No rated matches.")
    theme.style(fig, x="Age" if by == "age" else None, y="Elo rating", legend=len(frames) > 1)
    return fig
