"""The Slam champions map and the world maps."""

from collections import Counter, defaultdict

import numpy as np
import plotly.graph_objects as go

from ..countries import ISO3, country_name
from . import theme

HUBS = {"Australian Open": (-1.05, 0.72), "Roland Garros": (1.05, 0.72), "Wimbledon": (-1.05, -0.72), "US Open": (1.05, -0.72)}
LOGOS = {"Australian Open": "australianopen.png", "Roland Garros": "rolandgarros.jpg", "Wimbledon": "wimbledon.jpg", "US Open": "usopen.png"}
GEO = dict(showframe=False, showcoastlines=False, showland=True, landcolor="#2b2f36", showcountries=True, countrycolor="#474747", bgcolor=theme.CARD,
           showocean=False, showlakes=False, projection_type="natural earth", lataxis_range=[-56, 80], fitbounds=False)


def _spread(home, radius, steps=400):
    """Push overlapping circles apart while each is pulled back to its home position."""
    p = home + np.random.default_rng(7).normal(0, 0.01, home.shape)
    need = radius[:, None] + radius[None, :] + 0.012
    for _ in range(steps):
        d = p[:, None] - p[None, :]
        gap = np.sqrt((d ** 2).sum(-1)) + np.eye(len(p))
        push = np.clip(need - gap, 0, None)
        np.fill_diagonal(push, 0)
        p = p + (d / gap[..., None] * push[..., None]).sum(1) * 0.32 + (home - p) * 0.03
        p[:, 0] = p[:, 0].clip(-1.28, 1.28)
        p[:, 1] = p[:, 1].clip(-0.95, 0.95)
    return p


def champions_map(rows, asset, selected=None):
    """Every champion sits between the Slams they won: in the middle with all four, beside one with one."""
    by = defaultdict(Counter)
    names = {}
    for r in rows:
        by[r["player_id"]][r["slam"]] += 1
        names[r["player_id"]] = r["name"]
    ids = sorted(by, key=lambda i: (-sum(by[i].values()), names[i]))
    total = np.array([sum(by[i].values()) for i in ids])
    hub = {k: np.array(v) for k, v in HUBS.items()}
    home = np.array([sum(hub[s] * n for s, n in by[i].items()) / sum(by[i].values()) * 0.8 for i in ids])
    radius = 0.02 + 0.021 * np.sqrt(total)
    fixed = np.array(list(HUBS.values()))
    pos = _spread(np.vstack([home, fixed]), np.concatenate([radius, np.full(4, 0.15)]))[:len(ids)]

    fig = go.Figure()
    for low, high, width in ((1, 1, 0.8), (2, 3, 1.6), (4, 6, 3), (7, 99, 6)):
        x, y = [], []
        for i, p in zip(ids, pos, strict=True):
            if selected and i != selected:
                continue
            for s, n in by[i].items():
                if low <= n <= high:
                    x += [p[0], HUBS[s][0], None]
                    y += [p[1], HUBS[s][1], None]
        fig.add_scatter(x=x, y=y, mode="lines", line=dict(color="#84b9f3" if selected else theme.CONTEXT, width=width), opacity=0.9 if selected else 0.38,
                        hoverinfo="skip", showlegend=False)
    detail = [", ".join(f"{s} {by[i][s]}" for s in HUBS if by[i][s]) for i in ids]
    fig.add_scatter(
        x=pos[:, 0], y=pos[:, 1], mode="markers+text", customdata=[[i, d, int(t)] for i, d, t in zip(ids, detail, total, strict=True)], hovertext=[names[i] for i in ids],
        text=[f"{names[i].split()[-1]}" if t >= 4 or i == selected else "" for i, t in zip(ids, total, strict=True)],
        textposition="middle center", textfont=dict(color="#ffffff", size=[10 + min(6, t * 0.35) for t in total]),
        marker=dict(size=radius * 2 * 330, sizemode="diameter", color=np.log2(total), colorscale=[[0, "#0f4a96"], [1, "#2f7fd8"]], line=dict(color=theme.CARD, width=2),
                    opacity=[1 if not selected or i == selected else 0.35 for i in ids]),
        hovertemplate="<b>%{hovertext}</b>: %{customdata[2]}<br>%{customdata[1]}<extra></extra>", showlegend=False)
    theme.style(fig, height=640, legend=False)
    for s, (x, y) in HUBS.items():
        fig.add_layout_image(source=asset(f"slams/{LOGOS[s]}"), x=x, y=y, xref="x", yref="y", sizex=0.2, sizey=0.2, xanchor="center", yanchor="middle", layer="above")
        fig.add_annotation(x=x, y=y + (0.17 if y > 0 else -0.15), text=s.replace("Australian ", "Australian<br>").replace("Roland ", "Roland<br>"), showarrow=False, font=dict(color=theme.INK, size=14))
    fig.update_xaxes(visible=False, range=[-1.32, 1.32], fixedrange=True)
    fig.update_yaxes(visible=False, range=[-0.98, 0.98], fixedrange=True)
    fig.update_layout(margin=dict(l=4, r=4, t=4, b=4), dragmode=False)
    return fig


def birthplaces(rows):
    """One dot per birthplace, larger with more players."""
    places = defaultdict(list)
    for r in rows:
        if r["lat"] is not None:
            places[round(r["lat"], 1), round(r["lon"], 1)].append(r)
    keys = sorted(places, key=lambda k: -len(places[k]))
    hover = []
    for k in keys:
        who = "<br>".join(f"{r['rank']}. {r['name']}" for r in places[k][:12])
        hover.append(f"<b>{places[k][0]['birthplace'] or country_name(places[k][0]['ioc'])}</b><br>{who}" + ("<br>…" if len(places[k]) > 12 else ""))
    best = [min(r["rank"] for r in places[k]) for k in keys]
    fig = go.Figure(go.Scattergeo(
        lat=[k[0] for k in keys], lon=[k[1] for k in keys], text=hover, hovertemplate="%{text}<extra></extra>", mode="markers",
        marker=dict(size=[8 + 5 * np.sqrt(len(places[k]) - 1) for k in keys], color=[theme.SERIES[1] if b <= 10 else theme.SERIES[0] for b in best],
                    line=dict(color=theme.CARD, width=1.5), opacity=0.95)))
    theme.style(fig, height=560, legend=False)
    fig.update_geos(**GEO)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    return fig, sum(len(v) for v in places.values())


def countries(rows):
    """Players per country, shaded."""
    who = defaultdict(list)
    for r in rows:
        if r["ioc"] in ISO3:
            who[ISO3[r["ioc"]]].append(r)
    keys = sorted(who, key=lambda k: -len(who[k]))
    text = [f"<b>{country_name(who[k][0]['ioc'])}: {len(who[k])}</b><br>" + "<br>".join(f"{r['rank']}. {r['name']}" for r in who[k][:10]) + ("<br>…" if len(who[k]) > 10 else "") for k in keys]
    scale = theme.SEQUENTIAL
    fig = go.Figure(go.Choropleth(
        locations=keys, z=[len(who[k]) for k in keys], text=text, hovertemplate="%{text}<extra></extra>", marker_line=dict(color=theme.CARD, width=0.8), zmin=1,
        colorscale=[[i / (len(scale) - 1), c] for i, c in enumerate(scale)],
        colorbar=dict(title=dict(text="Players", font=dict(color=theme.MUTED)), thickness=10, len=0.6, tickfont=dict(color=theme.MUTED), outlinewidth=0, tickformat="d")))
    theme.style(fig, height=560, legend=False)
    fig.update_geos(**GEO)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    return fig


def country_trend(counts, keep=6):
    """{year: Counter of countries} -> lines for the countries with most player-years."""
    total = Counter()
    for c in counts.values():
        total.update(c)
    top = [k for k, _ in total.most_common(keep)]
    fig = go.Figure()
    years = sorted(counts)
    for k, color in zip(top, theme.SERIES, strict=False):
        fig.add_scatter(x=years, y=[counts[y].get(k, 0) for y in years], name=country_name(k), mode="lines", line=dict(color=color, width=2),
                        hovertemplate="%{y}<extra>" + country_name(k) + "</extra>")
    theme.style(fig, y="Players in the Top 100", legend=True, height=400)
    fig.update_layout(hovermode="x unified")
    fig.update_yaxes(rangemode="tozero")
    return fig
