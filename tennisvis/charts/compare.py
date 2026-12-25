"""Charts that compare players. Each takes {name: match rows} in the user's order. `colors` is {name: colour};
without it colours follow the order. `small` is for phones: charts then run downwards, where there is room.

Counts are bars and rates in many groups are dots, because bars must start at zero and would all look alike.
What a page writes around a chart (the measure, the number beside each name, the table) travels in fig.layout.meta."""

import math
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .. import metrics, queries
from . import theme
from .density import above, kde
from .lines import short_names

SLAMS = ("Australian Open", "Roland Garros", "Wimbledon", "US Open")
SHORT = {"Australian Open": "Australian", "Roland Garros": "R. Garros", "Wimbledon": "Wimbledon", "US Open": "US"}
MASTERS = ("Indian Wells Masters", "Miami Masters", "Monte Carlo Masters", "Madrid Masters", "Rome Masters", "Canada Masters",
           "Cincinnati Masters", "Shanghai Masters", "Paris Masters", "Hamburg Masters")
TITLES = ("G", "M", "F", "O", "500", "250", "T")         # levels that count as tour titles
STATS_FROM = "They start in 1991 for men and 2003 for women."
NO_STATS = "No match statistics for this selection. " + STATS_FROM
NO_MATCHES = "No matches in this selection."
FIRST_1000 = 1990        # the 1000 events begin here, in this data as in the tours' own records
NUMBER = dict(family=theme.FONT, color=theme.INK, weight=600)


# ---- shared shapes ----
# Plotly moves marks well only while the axes stand still: when a range changes, it draws the new axis after the marks have moved. So these charts put
# every value on a scale from 0 to 1 and write the ticks themselves. Then the ticks change at once, and bars, dots and lines glide to their places.

def trace_id(*parts):
    """The identity of a trace: the browser moves a trace that keeps its id. It ends up in a CSS selector, so only letters and digits."""
    return "t" + re.sub(r"[^A-Za-z0-9]+", "-", "-".join(map(str, parts)))


class Scale:
    """Values of one axis as shares of its range, with round ticks."""

    def __init__(self, low, high):
        self.low, self.size = low, (high - low) or 1

    def __call__(self, v):
        return None if v is None else (np.asarray(v, float) - self.low) / self.size

    def ticks(self, count, show, whole=False):
        """Round values inside the range, at most `count` steps apart."""
        raw = max(self.size / count, 1 if whole else 0)
        tens = 10 ** math.floor(math.log10(raw))
        step = next(m * tens for m in (1, 2, 2.5, 5, 10) if m * tens >= raw * 0.999 and not (whole and m * tens % 1))
        at = np.arange(math.ceil(self.low / step - 1e-6), math.floor((self.low + self.size) / step + 1e-6) + 1) * step
        return dict(range=[0, 1], tickvals=self(at), ticktext=[show(v) for v in at])


def _known(v):
    return v is not None and v == v


def _top(series):
    return max((v for s in series.values() for v in s if _known(v)), default=1) or 1


def _wide(texts, size=15):
    """Room for the longest of some labels, in pixels. Charts get fixed margins, so nothing shifts while they move."""
    return 8 + int(0.53 * size * max((len(part) for t in texts for part in str(t).split("<br>")), default=0))


def finish(fig, *, height, left=4, right=8, top=12, bottom=30, small=False, hover="closest", time=600):
    """Quiet axes, larger type and calm motion on top of the site's style."""
    theme.style(fig, height=height, legend=False)
    fig.update_layout(margin=dict(l=left, r=right, t=top, b=bottom), hovermode=hover, dragmode=False, hoverlabel=dict(font_size=15), transition=dict(duration=time, easing="cubic-in-out", ordering="traces first"))
    for update in (fig.update_xaxes, fig.update_yaxes):
        update(tickfont=dict(color=theme.MUTED, size=14 if small else 15), zeroline=False, ticks="", fixedrange=True, linecolor=theme.GRID, automargin=False)
    return fig


def _about(fig, note, key=None, cats=None, table=None):
    """The words around a chart: a line on what it measures, {name: number for the key}, and the table."""
    fig.update_layout(meta=dict(note=note, key=key or {}, cats=cats or [], table=table or {}))
    return fig


def _heads(fig, cats, at):
    """The name of each group above its marks, where it costs no width. They are ticks, so they change together with the axis."""
    fig.update_yaxes(visible=True, showticklabels=True, showgrid=False, showline=False, ticklabelposition="inside", ticklabeloverflow="allow", tickvals=at, ticktext=cats, tickfont=dict(color=theme.INK, size=15))


def years(days):
    """The span of some dates: 1991–93."""
    a, b = days.min().year, days.max().year
    return str(a) if a == b else f"{a}–{b % 100:02d}" if a // 100 == b // 100 else f"{a}–{b}"


def coverage(frames):
    """How far the match statistics speak for each player: {name: (matches with statistics, all matches, years of the former, few?)}.
    Few means less than a third of the matches, as for careers that were nearly over when statistics began."""
    out = {}
    for name, f in frames.items():
        f = f[["day", "svpt"]][f.status != "W/O"]
        known = f[f.svpt.fillna(0) > 0]
        out[name] = len(known), len(f), years(known.day) if len(known) else "", len(known) < len(f) / 3
    return out


def few(cover, shown, start="Faded:"):
    """The warning when statistics cover only a small part of the matches of a player."""
    return f" {start} fewer than a third of the matches have statistics. {STATS_FROM}" if any(known and thin and n in shown for n, (known, *_, thin) in cover.items()) else ""


def _list(words):
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def _bars(fig, at, series, colors, show, notes, high, flat, **kw):
    """One set of bars per player. Nothing is an unseen bar of two pixels, not a missing one: only then can it grow into a real bar when the numbers change."""
    for name, values in series.items():
        size = [max(v / high, 0.006) if _known(v) else 0.006 for v in values]
        fig.add_bar(x=size if flat else at, y=at if flat else size, orientation="h" if flat else "v", name=name, uid=trace_id(name), marker=dict(color=colors[name], opacity=[1 if _known(v) and v else 0 for v in values]),
                    text=[show(v) if _known(v) else "–" for v in values], textposition="outside", textangle=0, cliponaxis=False, customdata=notes[name], hovertemplate="<b>%{customdata}</b><br>" + name + "<extra></extra>", **kw)


def _middles(n):
    """n places side by side between 0 and 1."""
    return ((np.arange(n) + 0.5) / max(1, n)).round(5)


def _columns(cats, series, colors, show, notes, height, high=None, unit=""):
    """Bars side by side, each with its number on top."""
    fig, high, at = go.Figure(), high or _top(series), _middles(len(cats))
    _bars(fig, at, series, colors, show, notes, high, False, textfont=dict(NUMBER, size=16 if len(series) * len(cats) <= 24 else 15))
    finish(fig, height=height, left=_wide([f"{high:,.0f}{unit}"]) + 6, bottom=50 if any("<br>" in c for c in cats) else 32)
    fig.update_traces(marker_cornerradius=5)
    fig.update_layout(bargap=0.24 if len(series) > 1 else 0.5, bargroupgap=0.08)
    fig.update_yaxes(showline=False, **Scale(0, high).ticks(4 if unit else 6, lambda v: f"{v:,.0f}{unit}", whole=True) | dict(range=[0, 1.1]))
    fig.update_xaxes(range=[0, 1], tickvals=at, ticktext=cats, showgrid=False, tickfont=dict(color=theme.INK), linecolor=theme.AXIS)
    return fig


def _strips(cats, series, colors, show, notes, high=None, height=None):
    """The same bars lying down, for phones and half cards: every number has room, and the group's name stands above its bars."""
    n, head, gap = max(1, len(series)), 24, 12
    if height:
        height = max(height, len(cats) * (15 * n + head + gap) + 8)
        bar = max(15, min(46 if n > 1 else 72, ((height - 8) / len(cats) - head - gap) / n))
    else:
        bar = 22 if n > 1 else 28
        height = (n * bar + head + gap) * len(cats) + 8
    shift = (head - gap) / 2 / (height - 8)         # the head needs more room than the gap below
    fig, high, at = go.Figure(), high or _top(series), _middles(len(cats)) + shift
    _bars(fig, at, series, colors, show, notes, high, True, constraintext="none", textfont=dict(NUMBER, size=15 if bar < 24 else 16))
    finish(fig, height=height, left=2, right=2, top=4, bottom=4, small=True)
    fig.update_traces(marker_cornerradius=4)
    fig.update_layout(bargap=1 - n * bar * len(cats) / (height - 8), bargroupgap=0.1)
    fig.update_xaxes(visible=False, range=[0, 1.14])
    fig.update_yaxes(range=[1, 0])
    _heads(fig, cats, at - (n * bar / 2 + 12) / (height - 8))
    return fig


def _bubbles(cats, series, colors, notes, small):
    """Counts for many players and many groups: a grid of circles with the number inside."""
    fig, high, at, across = go.Figure(), _top(series), _middles(len(cats)), 1.14 * _middles(len(series))       # the same axes as the strips, so that a change from one to the other stands still
    for x, (name, values) in zip(across, series.items(), strict=True):
        fig.add_scatter(x=[x] * len(cats), y=at, name=name, uid=trace_id(name, len(cats)), mode="markers+text", text=[f"{v:,}" if _known(v) else "–" for v in values], customdata=notes[name],
                        textfont=dict(NUMBER, size=14 if small else 15, color=[theme.INK if v else theme.MUTED for v in values]),
                        marker=dict(size=[0 if not v else 20 + (18 if small else 24) * (v / high) ** 0.5 for v in values], opacity=1, color=theme.fade(colors[name], 0.32), line=dict(color=colors[name], width=2)),
                        hovertemplate="<b>%{customdata}</b><br>" + name + "<extra></extra>", cliponaxis=False)
    height = (74 if small else 46) * len(cats) + 20
    finish(fig, height=height, small=small, left=2 if small else _wide(cats) + 6, right=2, bottom=6)
    fig.update_xaxes(visible=False, range=[0, 1.14])
    fig.update_yaxes(range=[1, 0], tickvals=at, ticktext=[c + " " for c in cats], tickfont=dict(color=theme.INK), showline=False, showgrid=False)
    if small:
        _heads(fig, cats, at - 32 / (height - 18))
    return fig


def _lanes(values, near):
    """Dots that would nearly cover each other get different heights. Returns {name: lane}, with 0 in the middle."""
    last, out = {}, {}
    for name, v in sorted(values.items(), key=lambda kv: kv[1]):
        lane = next((k for k in (0, 1, -1) if v - last.get(k, -1e9) >= near), None)
        if lane is None:
            lane = min((0, 1, -1), key=lambda k: last[k])
        last[lane], out[name] = v, lane
    return out


def _dots(cats, series, colors, notes, small, digits, height=None, wide=False, hollow=()):
    """Rates: one row per group, one dot per player. The ends of each row carry their numbers, so labels never collide."""
    known = [v for s in series.values() for v in s if _known(v)]
    low, high = min(known), max(known)
    pad = max((high - low) * (0.24 if small else 0.13), 1.2)
    scale = Scale(max(-pad * 0.4, low - pad), high + pad)
    height = height or (74 if small else 58) * len(cats) + 48
    pixel, step = 1 / (330 if small else 930 if wide else 400), 18 / (height - 42)       # roughly: labels and lanes need no more
    at = _middles(len(cats)) * (0.94 if small else 0.99) + (0.06 if small else 0)
    rows = [{n: float(scale(s[i])) for n, s in series.items() if _known(s[i])} for i in range(len(cats))]
    lanes = [_lanes(r, 8 * pixel) for r in rows]
    fig = go.Figure()
    fig.add_scatter(x=[0, 1, None] * len(cats), y=[v for a in at for v in (a, a, None)], mode="lines", line=dict(color=theme.GRID, width=1, simplify=False), hoverinfo="skip", uid=trace_id("rows", len(cats)))
    track = [(min(r.values()), max(r.values()), i) for i, r in enumerate(rows) if r]
    fig.add_scatter(x=[v for a, b, _ in track for v in (a, b, None)], y=[v for *_, i in track for v in (at[i], at[i], None)], mode="lines", line=dict(color=theme.AXIS, width=5, simplify=False), hoverinfo="skip", uid=trace_id("track", len(track)))
    ends = [(rows[i][n], i, n, side) for a, b, i in track for v, side in ((a, "left"), (b, "right")) if side == "right" or a != b for n in [next(n for n, x in rows[i].items() if x == v)]]
    fig.add_scatter(x=[v + 13 * pixel * (1 if side == "right" else -1) for v, _, _, side in ends], y=[at[i] + step * lanes[i][n] for _, i, n, _ in ends], mode="text", text=[f"{series[n][i]:.{digits}f}" for _, i, n, _ in ends],
                    textposition=[f"middle {side}" for *_, side in ends], textfont=dict(NUMBER, size=15), hoverinfo="skip", cliponaxis=False, uid=trace_id("ends", len(ends)))
    for name in series:
        fig.add_scatter(x=[r.get(name) for r in rows], y=[at[i] + step * lanes[i].get(name, 0) for i in range(len(cats))], name=name, uid=trace_id(name), mode="markers", customdata=notes[name],
                        marker=dict(size=14, color=theme.CARD, line=dict(color=colors[name], width=3)) if name in hollow else dict(size=17, color=colors[name], line=dict(color=theme.CARD, width=2)), hovertemplate="<b>%{customdata}</b><br>" + name + "<extra></extra>", cliponaxis=False)
    finish(fig, height=height, small=small, left=4 if small else _wide(cats) + 14, right=4)
    fig.update_xaxes(showline=False, **scale.ticks(4 if small else 6, lambda v: f"{v:g}%"))
    fig.update_yaxes(range=[1, 0], tickvals=at, ticktext=[c + "   " for c in cats], tickfont=dict(color=theme.INK), showline=False, showgrid=False, showticklabels=not small)
    if small:
        _heads(fig, cats, at - 28 / (height - 42))
    return fig


def _counts(cats, series, colors, small, what, half=False, height=430):
    """Counts by group, in the form that fits the number of bars."""
    if half:        # groups nobody belongs to, such as five-set comebacks of women
        keep = [i for i in range(len(cats)) if any(s[i] for s in series.values())] or list(range(len(cats)))
        cats, series = [cats[i] for i in keep], {n: [s[i] for i in keep] for n, s in series.items()}
    names = [c.replace("<br>", " ") for c in cats]
    notes = {n: [f"{v:,} {what(v, c)}" if _known(v) else f"{c}: these matches are older" for v, c in zip(s, names, strict=True)] for n, s in series.items()}
    many = len(series) * len(cats)
    if many > (20 if small else 48) and len(series) > 2:
        return _bubbles(cats, series, colors, notes, small)
    if small or half:
        return _strips(names, series, colors, lambda v: f"{v:,}", notes, height=None if small else height)
    return _columns(cats, series, colors, lambda v: f"{v:,}", notes, height)


# ---- the charts ----

def titles(frames, mode="all", colors=None, small=False):
    """Titles, by level or by tournament."""
    colors = colors or theme.player_colors(list(frames))
    won = {n: f[["tier", "event"]][title_won(f)] for n, f in frames.items()}
    if mode == "gs":
        note, cats, series = "Grand Slam titles by tournament.", [SHORT[s] if small else s for s in SLAMS], {n: [int((f[f.tier == "G"].event == s).sum()) for s in SLAMS] for n, f in won.items()}
    elif mode == "1000":
        events = [e for f in won.values() for e in f[f.tier == "M"].event]
        order = [m for m in MASTERS if m in events] + sorted(set(events) - set(MASTERS))
        if not order:
            return theme.empty(f"None of these players has won a 1000 title in this selection. These events are counted from {FIRST_1000}.")
        note, cats, series = f"Titles at the 1000 events, the biggest after the Slams, counted from {FIRST_1000}.", [m.removesuffix(" Masters") for m in order], {n: [int((f[f.tier == "M"].event == m).sum()) for m in order] for n, f in won.items()}
        if not small and len(cats) > 7:
            cats = [c.replace(" ", "<br>", 1) for c in cats]
    else:
        levels = [("Slams", ["G"]), ("1000 events", ["M"]), ("Tour Finals", ["F"]), ("Olympics", ["O"]), ("Other tour titles", ["500", "250", "T"])]
        note, cats, series = "Finals won, by level. The number beside each name is the total.", [c for c, _ in levels], {n: [int(f.tier.isin(t).sum()) for _, t in levels] for n, f in won.items()}
        old = {n: before_1000(f) for n, f in frames.items()}
        cats[1] += f"<br>since {FIRST_1000}" if any(old.values()) else ""
        series = {n: [None if t == ["M"] and old[n] == "all" else v for v, (_, t) in zip(s, levels, strict=True)] for n, s in series.items()}
    total = {n: sum(v or 0 for v in s) for n, s in series.items()}
    fig = _counts(cats, series, colors, small, lambda n, c: f"{'title' if n == 1 else 'titles'}, {c}")
    return _about(fig, note, {n: f"{v:,}" for n, v in total.items()}, [*[c.replace("<br>", " ") for c in cats], "All"], {n: ["–" if v is None else str(v) for v in [*s, total[n]]] for n, s in series.items()})


def title_won(f):
    """Which rows of a career won a title, as counted on every page: a round called F can have several matches, and some events do not count."""
    return f.won & (f["round"] == "F") & f.counts & f.tier.isin(TITLES)


def before_1000(f):
    """Are some of these matches, or "all" of them, older than the 1000 events?"""
    return f.season.min() < FIRST_1000 and ("all" if f.season.max() < FIRST_1000 else "some") if len(f) else ""


POINTS = 220        # in every moving line, whatever its length: lines with the same number of points change shape smoothly


def moving_win_rate(frames, window=50, colors=None, small=False):
    """Share of the last `window` matches won, after each match."""
    colors = colors or theme.player_colors(list(frames))
    rates, ends = {}, {}
    for name, f in frames.items():
        f = f[f.status != "W/O"]
        if len(f) >= window:
            rates[name] = ((f.won.astype(float).rolling(window).mean() * 100).to_numpy()[window - 1:], f.day.dt.strftime("%b %Y").to_numpy()[window - 1:])
    if not rates:
        return theme.empty(f"No player here has {window} matches in this selection.")
    longest = max(len(r) for r, _ in rates.values()) + window - 1
    low, high = min(r.min() for r, _ in rates.values()), max(r.max() for r, _ in rates.values())
    pad = max((high - low) * 0.06, 3)
    across, up = Scale(window - longest * 0.01, longest * (1.025 if small else 1.01)), Scale(max(-1, low - pad), min(102, high + pad))
    fig = go.Figure()
    for name, (rate, when) in rates.items():
        at = np.linspace(0, len(rate) - 1, POINTS)
        near = np.rint(at).astype(int)         # the match each point stands for: hover gives its exact numbers
        fig.add_scatter(x=across(at + window).round(4), y=up(np.interp(at, np.arange(len(rate)), rate)).round(4), name=name, uid=trace_id(name), mode="lines",
                        line=dict(color=colors[name], width=3 if len(frames) <= 4 and not small else 2.5 if len(frames) <= 4 or not small else 2, shape="spline", smoothing=0.8, simplify=False), customdata=[[f"{rate[i]:.0f}", f"{i + window:,}", when[i]] for i in near],
                        hovertemplate="<b>%{customdata[0]}%</b> " + name + ", match %{customdata[1]}, %{customdata[2]}<extra></extra>")
        ends[name] = float(across(len(rate) + window - 1)), float(up(rate[-1]))
    height, right = 340 if small else 460, 8 if small else 132
    called = dict(zip(ends, short_names(list(ends)) if small or len(ends) > 4 else ends, strict=True))
    sides = _beside(ends, called, 300 if small else 920, height - 66, right)
    for name, (x, y) in ends.items():
        fig.add_scatter(x=[x], y=[y], name=name, uid=trace_id(name, "end"), mode="markers+text", text=[f" {called[name]} "], textposition=sides[name], textfont=dict(color=theme.INK, size=14 if small else 15, weight=600),
                        marker=dict(size=9 if small else 11, color=colors[name], line=dict(color=theme.CARD, width=2)), hoverinfo="skip", cliponaxis=False)
    finish(fig, height=height, small=small, hover="x unified", left=_wide(["100%"]) + 4, right=right, bottom=54)
    fig.update_xaxes(showgrid=False, title=dict(text="Matches played", font_size=15, standoff=8), unifiedhovertitle=dict(text=f"Last {window} matches"), showspikes=True, spikemode="across", spikethickness=1, spikedash="solid",
                     spikecolor=theme.AXIS, spikesnap="cursor", **across.ticks(4 if small else 8, lambda v: f"{v:,.0f}", whole=True))
    fig.update_yaxes(showline=False, **up.ticks(6, lambda v: f"{v:.0f}%", whole=True))
    return _about(fig, f"Share of the last {window} matches won, after each match. The number beside each name is the best stretch.", {n: f"{r.max():.0f}%" for n, (r, _) in rates.items()})


def _beside(ends, called, w, h, right):
    """Where each name stands at the end of its line: a side where it touches no other name or dot. The page draws a rim around the letters, so lines may pass behind.
    w, h: the plot in pixels, roughly; right: the margin beside it."""
    dots, boxes, out = {n: (x * w, (1 - y) * h) for n, (x, y) in ends.items()}, [], {}
    for name, (x, y) in sorted(dots.items(), key=lambda d: -d[1][0]):
        long, best = 8 + 7.6 * len(called[name]), None
        for side, a, b in (("middle right", x, y), ("top center", x - long / 2, y - 16), ("bottom center", x - long / 2, y + 16), ("top left", x - long, y - 12), ("bottom left", x - long, y + 12), ("top right", x, y - 12), ("bottom right", x, y + 12), ("middle left", x - long, y)):
            box = a, a + long, b - 9, b + 9
            over = sum(box[0] < c[1] and box[1] > c[0] and box[2] < c[3] and box[3] > c[2] for c in [*boxes, *((p - 6, p + 6, q - 6, q + 6) for n, (p, q) in dots.items() if n != name)])
            over += 9 * (box[1] > w + right or box[0] < 0 or box[2] < -10 or box[3] > h)
            if best is None or over < best[0]:
                best = over, side, box
        boxes.append(best[2])
        out[name] = best[1]
    return out


def win_rate(frames, by="surface", finals=False, colors=None, small=False):
    """Win percentage by surface, by Grand Slam, or by Grand Slam round."""
    colors = colors or theme.player_colors(list(frames))
    if by == "round":
        cats = ["1st round", "2nd round", "3rd round", "4th round", "Quarter-final", "Semi-final", "Final"]
        pickers = [lambda f, c=c: f[(f.tier == "G") & (f["round"] == c)] for c in ("R128", "R64", "R32", "R16", "QF", "SF", "F")]
        note = "Matches won in each round of the Grand Slams."
    elif by == "slam":
        cats, note = [SHORT[s] if small else s for s in SLAMS], "Matches won at each Grand Slam."
        pickers = [lambda f, s=s: f[(f.tier == "G") & (f.event == s)] for s in SLAMS]
    elif by == "level":
        cats, note = ["Slams", "1000 events", "Tour Finals", "500", "250", "Other tour"], "Matches won at each level of the tour."
        pickers = [lambda f, t=t: f[f.tier == t] for t in ("G", "M", "F", "500", "250", "T")]
    else:
        cats, note = ["Hard", "Clay", "Grass", "Carpet"], "Matches won on each surface."
        pickers = [lambda f, c=c: f[f.surface == c] for c in cats]
    if finals:
        note = note.replace("Matches", "Finals")
    cells, whole = {}, {}
    for name, f in frames.items():
        f = f[["won", "tier", "event", "round", "surface"]][(f.status != "W/O") & (queries.finals(f) if finals else True)]
        parts = [p(f).won for p in pickers]
        cells[name] = [(int(w.sum()), len(w)) for w in parts]
        whole[name] = (sum(w for w, _ in cells[name]), sum(n for _, n in cells[name])) if by in ("round", "slam") else (int(f.won.sum()), len(f))
    keep = [i for i in range(len(cats)) if any(c[i][1] for c in cells.values())]
    if not keep:
        return theme.empty("No finals in this selection." if finals else "No matches in this selection.")
    cats, cells = [cats[i] for i in keep], {n: [c[i] for i in keep] for n, c in cells.items()}
    series = {n: [100 * w / k if k else None for w, k in c] for n, c in cells.items()}
    notes = {n: [f"{100 * w / k:.1f}% {cat}, {w:,} of {k:,}" if k else f"{cat}: no matches" for (w, k), cat in zip(c, cats, strict=True)] for n, c in cells.items()}
    many = len(series) * len(cats)
    if many > (16 if small else 40) and len(series) > 2:
        fig = _dots(cats, series, colors, notes, small, 0, wide=True)
    elif small:
        fig = _strips(cats, series, colors, lambda v: f"{v:.0f}%", notes, high=100)
    else:
        fig = _columns(cats, series, colors, lambda v: f"{v:.0f}%" if many <= 24 else f"{v:.0f}", notes, 430, high=100, unit="%")
    return _about(fig, note, {n: f"{100 * w / k:.0f}%" if k else "–" for n, (w, k) in whole.items()}, cats, {n: [f"{100 * w / k:.1f}% ({w:,}/{k:,})" if k else "–" for w, k in c] for n, c in cells.items()})


def distribution(frames, rate, colors=None, small=False):
    """How a per-match rate is spread: one hill per player, the median match marked."""
    colors = colors or theme.player_colors(list(frames))
    label, unit = metrics.RATES[rate][0], "" if rate == "dominance" else "%"
    show = (lambda v: f"{v:.2f}") if rate == "dominance" else (lambda v: f"{v:.1f}%")
    values = {}
    for name, f in frames.items():
        v = metrics.with_rates(f[metrics.STAT_COLUMNS][f.svpt.fillna(0) >= 20])[rate].dropna()
        if len(v) >= 10 and np.ptp(v) > 0:
            values[name] = v
    if not values:
        return theme.empty(NO_STATS if any(len(f) for f in frames.values()) else NO_MATCHES)
    cover = coverage(frames)
    low, high = min(float(v.quantile(0.002)) for v in values.values()), max(float(v.quantile(0.995)) for v in values.values())
    low = 0 if low < (high - low) * 0.15 else low
    scale = Scale(low, high + (high - low) * 0.02)
    x = np.linspace(low, high, 140)
    curves = {n: kde(v, len(x), low, high)[1] for n, v in values.items()}
    n, across = len(values), scale(x).round(4)
    rise = 1.0 if n == 1 else 1.5 if n <= 4 else 1.7       # how far a hill may climb into the row above
    whole = n - 1 + rise * 1.04         # all rows together, in rows
    hill = rise / max(c.max() for c in curves.values()) / whole
    fig = go.Figure()
    for i, (name, y) in enumerate(curves.items()):
        base, mid, thin = (n - 1 - i) / whole, float(values[name].median()), cover[name][3]
        c = theme.fade(colors[name], 0.5) if thin else colors[name]
        up = (base + y * hill).round(4)
        fig.add_scatter(x=[0, 1], y=[base, base], mode="lines", line=dict(color=theme.GRID, width=1), hoverinfo="skip", uid=trace_id(name, "base"))
        fig.add_scatter(x=across, y=up, name=name, uid=trace_id(name), mode="lines", line=dict(color=c, width=3, simplify=False), fill="tonexty", fillcolor=theme.fade(colors[name], 0.1 if thin else 0.34),
                        customdata=[f"{share:.0f}% of matches above {show(at)}" for share, at in zip(above(values[name], x), x, strict=True)], hovertemplate="%{customdata}<br><b>" + name + "</b><extra></extra>")
        fig.add_scatter(x=[float(scale(mid))] * 2, y=[base, float(np.interp(mid, x, up))], mode="lines", line=dict(color=c, width=2, dash="4px,3px"), hoverinfo="skip", uid=trace_id(name, "median"))
    names = [f"{n if len(n) <= 16 else n[0] + '. ' + n.split(' ', 1)[-1]}{'<br>' if small else ' '}<b>{show(float(v.median()))}</b><br><span style='font-size:14px'>{len(v):,} matches" + ("" if small else f", {cover[n][2]}") + "</span>" for n, v in values.items()]
    finish(fig, height=max(330, 70 + n * 70) if small else 430, small=small, left=_wide([re.sub("<(?!br).*?>", "", t) for t in names]) + 6, right=4)
    fig.update_layout(hoverdistance=70)         # anywhere on a hill
    fig.update_xaxes(showline=False, layer="below traces", **scale.ticks(4 if small else 6, lambda v: f"{v:g}{unit}"))
    fig.update_yaxes(range=[-0.012, 1], tickvals=[(n - 1 - i + (0.42 if n > 5 else 0.36)) / whole for i in range(n)], ticktext=[t.replace("<br>", "  <br>") + "  " for t in names], tickfont=dict(color=theme.INK, size=15), showgrid=False, showline=False)
    absent = [n if not cover[n][0] else f"{n} ({cover[n][0]} of {cover[n][1]:,} matches)" for n in frames if n not in values]
    absent = f" Too few statistics for {_list(absent)}." if absent else ""
    counted = {k: f"{len(v):,}" for k, v in values.items()}
    quart = {k: [show(float(v.quantile(q))) for q in (0.1, 0.25, 0.5, 0.75, 0.9)] for k, v in values.items()}
    return _about(fig, f"{label}, match by match. The higher the hill, the more matches like that. The dashed line and the number mark the median match." + few(cover, values) + absent, None,
                  ["Matches", "Lowest 10%", "Lowest 25%", "Median match", "Best 25%" if metrics.RATES[rate][2] else "Highest 25%", "Best 10%" if metrics.RATES[rate][2] else "Highest 10%"],
                  {k: [counted[k], *quart[k]] for k in values})


BREAKS = {
    "faced": ("Break points faced in 100 service points. Lower is better.", lambda f: (f.bp_faced.sum(), f.svpt.sum())),
    "saved": ("Share of break points saved on serve.", lambda f: (f.bp_saved.sum(), f.bp_faced.sum())),
    "earned": ("Break points earned in 100 return points.", lambda f: (f.opp_bp_faced.sum(), f.opp_svpt.sum())),
    "won": ("Share of break points won on return.", lambda f: ((f.opp_bp_faced - f.opp_bp_saved).sum(), f.opp_bp_faced.sum())),
}


def break_points(frames, kind="saved", colors=None, small=False):
    colors = colors or theme.player_colors(list(frames))
    note, count = BREAKS[kind]
    cuts = {"All": lambda f: f, "Slams": lambda f: f[f.tier == "G"], "Finals": lambda f: f[queries.finals(f)],
            "Hard": lambda f: f[f.surface == "Hard"], "Clay": lambda f: f[f.surface == "Clay"], "Grass": lambda f: f[f.surface == "Grass"]}
    keep = ["tier", "round", "counts", "surface", "svpt", "opp_svpt", "bp_faced", "bp_saved", "opp_bp_faced", "opp_bp_saved"]
    whole, cover = frames, coverage(frames)
    frames = {n: f[keep][f.svpt.fillna(0) > 0] for n, f in frames.items()}
    cells = {n: [tuple(map(int, count(cut(f)))) for cut in cuts.values()] for n, f in frames.items()}
    if not any(b for c in cells.values() for _, b in c):
        return theme.empty(NO_STATS if any(len(f) for f in whole.values()) else NO_MATCHES)
    enough = min(30, max(b for c in cells.values() for _, b in c))         # a rate from a handful of points would only stretch the scale
    use = [i for i in range(len(cuts)) if any(c[i][1] >= enough for c in cells.values())]
    if any(0 < b < enough for c in cells.values() for _, b in c):
        note += f" Rates from fewer than {enough} points are only in the table."
    cats, cells = [list(cuts)[i] for i in use], {n: [c[i] for i in use] for n, c in cells.items()}
    series = {n: [100 * a / b if b >= enough else None for a, b in c] for n, c in cells.items()}
    notes = {n: [f"{100 * a / b:.1f}% {cat}, {a:,} of {b:,}" if b else "" for (a, b), cat in zip(c, cats, strict=True)] for n, c in cells.items()}
    fig = _dots(cats, series, colors, notes, small, 1, height=None if small else 520, hollow=[n for n, c in cover.items() if c[3]])
    return _about(fig, note + few(cover, whole, "Hollow dots:"), {n: f"{s[0]:.1f}%" if _known(s[0]) else "–" for n, s in series.items()}, cats, {n: [f"{100 * a / b:.1f}% ({a:,}/{b:,})" if b else "–" for a, b in c] for n, c in cells.items()})


def thrill(frames, kind="bigheart", colors=None, small=False):
    colors = colors or theme.player_colors(list(frames))
    frames = {n: f[["won", "status", "best_of", "score", "tier", "breakers", "opp_breakers"]][f.status != "W/O"] for n, f in frames.items()}
    if kind in ("wl", "gswl"):
        if kind == "gswl":
            frames = {n: f[f.tier == "G"] for n, f in frames.items()}
        cats, note = ["Wins", "Losses"], "Wins and losses" + (" at the Slams." if kind == "gswl" else ".")
        series = {n: [int(f.won.sum()), int((~f.won).sum())] for n, f in frames.items()}
        key, what = {n: f"{100 * w / (w + x):.0f}%" if w + x else "–" for n, (w, x) in series.items()}, lambda n, c: c.lower() if n != 1 else {"Wins": "win", "Losses": "loss"}[c]
        note += " The number beside each name is the share won."
    else:
        turns = {n: metrics.turnarounds(f) for n, f in frames.items()}
        if kind == "bigheart":
            cats, note = ["Lost first set,<br>won in three", "Lost first two sets,<br>won in five", "Tie-breaks won"], "Big Heart counts comebacks and tie-breaks won."
            series = {n: [turns[n]["up3"], turns[n]["up5"], int(f.breakers.sum())] for n, f in frames.items()}
        else:
            cats, note = ["Won first set,<br>lost in three", "Won first two sets,<br>lost in five", "Tie-breaks lost"], "Crystal Heart counts leads and tie-breaks lost."
            series = {n: [turns[n]["down3"], turns[n]["down5"], int(f.opp_breakers.sum())] for n, f in frames.items()}
        key, what = {}, lambda n, c: f"{'time' if n == 1 else 'times'}: {c[0].lower() + c[1:]}" if "," in c else c.lower()
    fig = _counts(cats, series, colors, small, what, half=True)
    return _about(fig, note, key, [c.replace("<br>", " ") for c in cats], {n: [f"{v:,}" for v in s] for n, s in series.items()})


def _career_style(fig, count, **kw):
    """The look shared by the career lines on the Dynamics and Elo pages. They know nothing of the width, so names stay in the legend."""
    theme.style(fig, legend=count > 1, **kw)
    for update in (fig.update_xaxes, fig.update_yaxes):
        update(tickfont=dict(color=theme.MUTED, size=14), zeroline=False, ticks="", linecolor=theme.GRID)
    fig.update_yaxes(showline=False)
    fig.update_xaxes(showgrid=False, showspikes=True, spikemode="across", spikethickness=1, spikedash="solid", spikecolor=theme.AXIS, spikesnap="cursor")
    fig.update_layout(hovermode="x unified", dragmode=False, legend=dict(font_size=15, itemwidth=30), hoverlabel=dict(font_size=15), margin=dict(l=4, r=12, b=4),
                      transition_duration=0)        # the legend and the labels change the margins, and Plotly would draw the axes and the lines in different places on the way
    return fig


def rank_lines(histories, colors):
    """{name: rank history}, {name: colour}. Number 1 is at the top; estimated weeks are dotted. The page writes the names above the chart."""
    fig = go.Figure()
    wide = 3 if len(histories) <= 4 else 2.5
    for name, h in histories.items():
        if h.empty:
            continue
        h = h.copy()
        h["date"] = pd.to_datetime(h.date)
        gaps = h.date.diff().dt.days > 70        # no list, or not ranked: break the line
        for part, dash in ((h[h.kind == "official"], "solid"), (h[h.kind != "official"], "2px,4px")):
            if part.empty:
                continue
            est = dash != "solid"
            if est:
                joined = h[h.kind == "official"].tail(1)
                part = pd.concat([joined, part])
            breaks = part[gaps.reindex(part.index, fill_value=False)].assign(rank=np.nan)
            breaks["date"] = breaks.date - pd.Timedelta(days=1)
            part = pd.concat([part, breaks]).sort_values("date")
            fig.add_scatter(x=part.date, y=part["rank"], name=name, mode="lines", line=dict(color=colors[name], width=wide, dash=dash, shape="hv"),
                            hovertemplate="<b>No. %{y:d}</b> " + name + (", estimated" if est else "") + "<extra></extra>")
    if not fig.data:
        return theme.empty("No ranking history. Lists start in 1973 for men and 1987 for women.")
    _career_style(fig, 1)
    ticks = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]
    worst = max(np.nanmax(t.y.astype(float)) for t in fig.data)
    fig.update_yaxes(type="log", range=[np.log10(worst * 1.15), np.log10(0.85)], tickvals=ticks, ticktext=["No. 1", *map(str, ticks[1:])])
    fig.update_xaxes(hoverformat="%-d %b %Y")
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
        fig.add_scatter(x=x, y=f.elo_after, name=name, mode="lines", line=dict(color=colors[name], width=3 if len(frames) <= 4 else 2.5),
                        customdata=np.stack([f.day.dt.strftime("%d %b %Y"), f.event.fillna("")], axis=1),
                        hovertemplate="<b>%{y:.0f}</b> " + name + ", %{customdata[1]}<extra></extra>")
    if not fig.data:
        return theme.empty("No rated matches.")
    _career_style(fig, len(frames), x="Age" if by == "age" else None)
    fig.update_xaxes(hoverformat=".1f" if by == "age" else "%-d %b %Y")
    if by == "age":
        fig.update_xaxes(unifiedhovertitle=dict(text="Age %{x}"))
    return fig
