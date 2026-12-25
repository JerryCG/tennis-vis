"""Charts for one player's career, and for two players who met."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .. import queries
from . import moving, theme

SLAMS = {"Australian Open": "ao", "Roland Garros": "rg", "Wimbledon": "wc", "US Open": "us"}      # with the colour token of each
DEPTH = {"R128": 1, "R64": 2, "R32": 3, "R16": 4, "QF": 5, "SF": 6, "F": 7}
LISTS = {"M": 1973, "W": 1987}      # the first year with ranking lists
FULL = {"R128": "round of 128", "R64": "round of 64", "R32": "round of 32", "R16": "round of 16", "QF": "quarterfinal", "SF": "semifinal", "F": "final", "W": "champion"}


def still(fig, first=None, last=None):
    """Leave dragging to the page: a finger on the chart scrolls, and no zoom starts by accident. The page sets the height.
    Lines get their dates fixed, at least a year, and no transition: Plotly keeps the old range when it moves from one player to the next."""
    fig.update_layout(dragmode=False, height=None, autosize=True)
    if first is not None:
        room = max((last - first) * 0.012, (pd.Timedelta(days=365) - (last - first)) / 2)
        fig.update_layout(transition=dict(duration=0))
        fig.update_xaxes(type="date", range=[first - room, last + room])
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def when(day, known):
    """The day of a match. For most matches only the start of the tournament is known: then month and year."""
    return f"{day.day} {day:%b %Y}" if known else f"{day:%b %Y}"


def slam_results(f):
    """{(slam, season): how far the player got and the match that ended it}. The better run counts when a Slam was held twice in a year."""
    out = {}
    g = f[(f.tier == "G") & f["round"].isin(DEPTH) & f.event.isin(SLAMS)]
    for r in g[["event", "season", "round", "won", "opp_name", "score", "status"]].to_dict("records"):
        n = DEPTH[r["round"]] + (r["won"] and r["round"] == "F")
        old = out.get((r["event"], r["season"]))
        if not old or n >= old["depth"]:
            out[r["event"], r["season"]] = {"depth": n, "name": "W" if n == 8 else r["round"], "won": r["won"], "opponent": r["opp_name"], "score": r["score"], "status": r["status"]}
    return out


def titles_by_season(titles, first, last):
    if not titles:
        return None
    years = list(range(first, last + 1))
    fig = go.Figure()
    for tiers, (label, slot) in [*moving.LEVELS.items(), (("500", "250", "T"), ("Other tour titles", 1))]:
        n = [sum(t["season"] == y and t["tier"] in tiers for t in titles) for y in years]
        won = ["<br>".join(t["name"] for t in titles if t["season"] == y and t["tier"] in tiers) for y in years]
        if any(n):
            fig.add_bar(x=years, y=n, name=label, marker=dict(color=theme.SERIES[slot - 1], line=dict(color=theme.CARD, width=1.5)), customdata=won,
                        hovertemplate="<b>%{x}: %{y}</b><br>%{customdata}<extra></extra>")
    theme.style(fig, legend=len(fig.data) > 1 or fig.data[0].name != "Other tour titles", height=360)
    fig.update_layout(barmode="stack", bargap=0.16)
    fig.update_xaxes(showgrid=False, dtick=1 if len(years) <= 8 else 2 if len(years) <= 14 else 5, range=[first - 0.6, last + 0.6])
    most = max(sum(t["season"] == y for t in titles) for y in years)
    fig.update_yaxes(dtick=1 if most <= 4 else 2 if most <= 12 else 5, showline=False, ticks="")
    return still(fig)


def win_rates(f, since=None):
    """[(name, percentage of matches won, won-lost, colour token)] on each surface, and the same where it matters most. A percentage needs five matches.
    since: the first year with ranking lists, if the career started before it."""
    f = f[f.status != "W/O"]
    surfaces = [(s, f.surface == s, c) for s, c in (("Hard", "--s7"), ("Clay", "--s2"), ("Grass", "--s8"), ("Carpet", "--context"))]
    moments = [("Grand Slams", f.tier == "G", "--s1"), ("Finals", queries.finals(f), "--s1"), (f"Top 10 since {since}" if since else "Against the Top 10", f.opp_rank.fillna(9999) <= 10, "--s1"),
             ("Deciding sets", (f.sets + f.opp_sets == f.best_of).fillna(False) & (f.status == ""), "--s1")]
    return [[(name, 100 * float(g.won.mean()), f"{int(g.won.sum()):,}-{int((~g.won).sum()):,}", color) for name, keep, color in cuts if len(g := f[keep]) >= 5] for cuts in (surfaces, moments)]


def rivals(f, pid, limit=8):
    """Live bars: the most-played opponents, wins and losses. Each opens Head to Head. Only for a career with at least three opponents met more than once."""
    g = f[(f.status != "W/O") & f.opp_id.notna()].groupby("opp_id").agg(n=("won", "size"), w=("won", "sum"), name=("opp_name", "first"), ioc=("opp_ioc", "first"), last=("day", "max")).reset_index()
    g = g[g.n > 1].sort_values(["n", "w"], ascending=False).head(limit)
    if len(g) < 3:
        return None
    rows = [{"player_id": r.opp_id, "name": r.name_ or "Unknown", "ioc": r.ioc if isinstance(r.ioc, str) else None, "n": int(r.n), "won": int(r.w), "lost": int(r.n - r.w), "last": r.last}
            for r in g.rename(columns={"name": "name_"}).itertuples()]
    data = moving.bars(rows, "n", parts={"won": ("Won", 1), "lost": ("Lost", 2)}, step=48, text=lambda r: f"{r['won']}-{r['lost']}",
                       tip=lambda r: [["matches won", str(r["won"]), "var(--s1)"], ["matches lost", str(r["lost"]), "var(--s2)"], ["last match", f"{r['last']:%b %Y}"]])
    for r in data["rows"]:
        r["href"] = f"/h2h?a={pid}&b={r['id']}"
    return data


def _note(fig, x, y, text, first, last, up=True):
    """A short label at one point of a line, kept inside the chart."""
    at = (pd.Timestamp(x) - first) / max(last - first, pd.Timedelta(days=1))
    fig.add_annotation(x=x, y=y, text=text, showarrow=False, yshift=16 if up else -16, xanchor="left" if at < 0.22 else "right" if at > 0.78 else "center", font=dict(color=theme.INK, size=14))


def rank_line(h):
    """Ranking over the years, No. 1 on top. Estimated weeks are dotted."""
    h = h[h["rank"].notna()].copy()
    if len(h) < 3:
        return None
    h["date"] = pd.to_datetime(h.date)
    fig, sure = go.Figure(), h.kind == "official"
    parts = [(h[sure], "solid"), (pd.concat([h[sure].tail(1), h[~sure]]) if (~sure).any() else h[~sure], "dot")]
    for part, dash in parts:
        if part.empty:
            continue
        gone = part.date.diff().dt.days > 70        # no list, or not ranked: break the line
        breaks = part[gone].assign(rank=np.nan)
        breaks["date"] = breaks.date - pd.Timedelta(days=1)
        part = pd.concat([part, breaks]).sort_values("date")
        fig.add_scatter(x=part.date, y=part["rank"], mode="lines", line=dict(color=theme.SERIES[0], width=2.5, dash=dash, shape="hv"),
                        hovertemplate="<b>No. %{y}</b>" + (", estimated" if dash == "dot" else "") + "<br>%{x|%-d %b %Y}<extra></extra>")
    best = h[sure] if sure.any() else h
    best = best.loc[best["rank"].astype(float).idxmin()]
    top, high, worst = int(best["rank"]), float(h["rank"].min()), float(h["rank"].max())
    fig.add_scatter(x=[best.date], y=[top], mode="markers", marker=dict(color=theme.SERIES[0], size=11, line=dict(color=theme.CARD, width=2)), hoverinfo="skip")
    _note(fig, best.date, np.log10(top), f"No. {top}, {best.date:%b %Y}" + ("" if sure.any() else ", estimated"), h.date.min(), h.date.max())
    theme.style(fig, legend=False, height=360)
    ticks = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]
    fig.update_yaxes(type="log", range=[np.log10(max(worst, top * 3) * 1.15), np.log10(high * 0.55)], tickvals=ticks, ticktext=[str(t) for t in ticks], showline=False, ticks="")
    fig.update_xaxes(showgrid=False)
    fig.update_layout(hovermode="closest", hoverdistance=40)
    return still(fig, h.date.min(), h.date.max())


def elo_lines(frames, peak=None):
    """{name: matches}: Elo after every match, in the user's order. One player gets a filled line with the best rating named, near the date `peak`."""
    fig, ends = go.Figure(), []
    for (name, f), color in zip(frames.items(), theme.SERIES, strict=False):
        f = f[["day", "event", "elo_after"]][f.elo_after.notna() & f.day.notna()]
        if len(f) < 3:
            continue
        ends.append((name, f, color))
        text = np.stack([f.day.dt.strftime("%d %b %Y").str.lstrip("0"), f.event.fillna("")], axis=1)
        fig.add_scatter(x=f.day, y=f.elo_after, name=name, mode="lines", line=dict(color=color, width=2.5), customdata=text, hovertemplate="<b>%{y:.0f}</b> after %{customdata[1]}<br>%{customdata[0]}<extra>" + (name if len(frames) > 1 else "") + "</extra>")
    if not ends or len(ends) < len(frames):
        return None
    low, high = (float(fn(getattr(f.elo_after.astype(float), how)() for _, f, _ in ends)) for fn, how in ((min, "min"), (max, "max")))
    theme.style(fig, legend=len(ends) > 1, height=360)
    if len(ends) == 1:
        name, f, color = ends[0]
        fig.update_traces(fill="tozeroy", fillcolor=theme.fade(color, 0.14))
        top = f[f.elo_after == f.elo_after.max()]       # rounded ratings can tie: take the one on the known date
        best = top.loc[(top.day - pd.Timestamp(peak)).abs().idxmin()] if peak else top.iloc[0]
        fig.add_scatter(x=[best.day], y=[best.elo_after], mode="markers", marker=dict(color=color, size=11, line=dict(color=theme.CARD, width=2)), hoverinfo="skip", showlegend=False)
        _note(fig, best.day, float(best.elo_after), f"{int(best.elo_after)}, {best.day:%b %Y}", f.day.min(), f.day.max())
    room = max(high - low, 100)
    fig.update_yaxes(range=[low - room * 0.05, high + room * 0.12], tickformat="d", showline=False, ticks="")
    fig.update_xaxes(showgrid=False)
    fig.update_layout(hovermode="closest", hoverdistance=40)
    return still(fig, min(f.day.min() for _, f, _ in ends), max(f.day.max() for _, f, _ in ends))


def elo_year(f):
    """Elo after every match of the last twelve months: a dot for each match, in the colour of a win or a loss."""
    f = f[f.elo_after.notna() & (f.status != "W/O")]
    f = f[f.day > f.day.max() - pd.Timedelta(days=365)]
    if len(f) < 5:
        return None
    said = [f"{'Beat' if won else 'Lost to'} {name}<br>{when(day, known)}, {event}" for won, name, day, known, event in zip(f.won, f.opp_name.fillna("Unknown"), f.day, f.played.notna(), f.event.fillna(""), strict=True)]
    fig = go.Figure()
    fig.add_scatter(x=f.day, y=f.elo_after, mode="lines", line=dict(color=theme.CONTEXT, width=1.5), hoverinfo="skip", showlegend=False)
    for name, keep, color in (("Won", f.won, theme.SERIES[0]), ("Lost", ~f.won, theme.SERIES[1])):
        fig.add_scatter(x=f.day[keep], y=f.elo_after[keep], name=name, mode="markers", marker=dict(color=color, size=9, line=dict(color=theme.CARD, width=1.5)),
                        customdata=[s for s, k in zip(said, keep, strict=True) if k], hovertemplate="<b>%{y:.0f}</b><br>%{customdata}<extra></extra>")
    theme.style(fig, legend=False, height=240)
    low, high = float(f.elo_after.min()), float(f.elo_after.max())
    room = max(high - low, 60)
    fig.update_yaxes(range=[low - room * 0.12, high + room * 0.12], tickformat="d", nticks=5, showline=False, ticks="")
    fig.update_xaxes(showgrid=False)
    fig.update_layout(hovermode="closest", hoverdistance=40)
    return still(fig, f.day.min(), f.day.max())


def lead(f, a, b):
    """Who was ahead in a rivalry after every meeting. Above zero player a led, below it player b."""
    f = f[f.status != "W/O"]
    day, won = pd.DatetimeIndex(f.day), f.won.to_numpy()
    wins, losses = won.cumsum(), (~won).cumsum()
    gap = wins - losses
    end = day[-1] + max((day[-1] - day[0]) * 0.02, pd.Timedelta(days=20))
    fig = go.Figure()
    for name, color, sign in ((a, theme.SERIES[0], 1), (b, theme.SERIES[1], -1)):
        x, y, before = [None], [None], 0        # one closed shape for every spell in front
        for start, stop, g in zip(day, [*day[1:], end], np.maximum(gap * sign, 0).tolist(), strict=True):
            if g:
                x, y = [*x, *([] if before else [start]), start, stop], [*y, *([] if before else [0]), sign * g, sign * g]
            elif before:
                x, y = [*x, start, None], [*y, 0, None]
            before = g
        if before:
            x, y = [*x, end], [*y, 0]
        fig.add_scatter(x=x, y=y, name=f"{name} ahead", mode="lines", line=dict(color=color, width=2), fill="toself", fillcolor=theme.fade(color, 0.28), hoverinfo="skip")
    note = [f"{d:%b %Y}, {e}, {r}<br><b>{a if w else b}</b> won {s}<br>{x}-{y} after this match" for d, e, r, w, s, x, y in zip(day, f.event.fillna(""), f["round"], won, f.score.fillna(""), wins, losses, strict=True)]
    fig.add_scatter(x=day, y=gap, mode="markers", showlegend=False, marker=dict(color=[theme.SERIES[0] if w else theme.SERIES[1] for w in won], size=10, line=dict(color=theme.CARD, width=1.5)), customdata=note, hovertemplate="%{customdata}<extra></extra>")
    theme.style(fig, legend=True, height=380)
    top, low = max(gap.max(), 0), min(gap.min(), 0)
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100) if (top - low) / s <= 7)
    ticks = list(range(int(-(-low // step)) * step, int(top) + 1, step))
    fig.update_yaxes(range=[low - max(1, 0.07 * (top - low)), top + max(1, 0.07 * (top - low))], tickvals=ticks, ticktext=["even" if t == 0 else f"+{abs(t)}" for t in ticks], showline=False, ticks="", zeroline=True, zerolinewidth=2)
    fig.update_xaxes(showgrid=False, showline=False)
    fig.update_layout(hovermode="closest", hoverdistance=30)
    return still(fig, day[0], end)
