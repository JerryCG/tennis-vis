import datetime as dt

import dash
from dash import Input, Output, State, callback, dcc, html

from tennisvis import metrics, queries, ui
from tennisvis.charts import compare, theme


def title(a="M104925", b="M104745", **_):
    pa, pb = queries.player(a), queries.player(b)
    return f"{pa['name']} v {pb['name']} | TennisVis" if pa and pb else "Head to Head | TennisVis"


dash.register_page(__name__, path="/h2h", name="Head to Head", title=title)


def split_bar(rows, a, b):
    """One bar per row, split between the two players."""
    fig = theme.go.Figure()
    labels = [r[0] for r in rows]
    for i, (name, color) in enumerate(((a, theme.SERIES[0]), (b, theme.SERIES[1])), 1):
        fig.add_bar(y=labels, x=[r[i] / (r[1] + r[2]) if r[1] + r[2] else 0 for r in rows], name=name, orientation="h", marker=dict(color=color, line=dict(color=theme.CARD, width=2)),
                    text=[r[2 + i] for r in rows], textposition="inside", insidetextanchor="start" if i == 1 else "end", textfont=dict(color="#ffffff", size=14), hovertemplate="%{y}: <b>%{text}</b><extra>" + name + "</extra>")
    theme.style(fig, height=70 + 42 * len(rows), legend=True)
    fig.update_layout(barmode="stack", bargap=0.3)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=theme.INK, size=14), ticksuffix="  ")
    fig.update_xaxes(visible=False, range=[0, 1])
    return fig


def layout(a="M104925", b="M104745", **_):
    return page(a, b)


@queries.cached(keep=6)
def page(a, b):
    pa, pb = queries.player(a), queries.player(b) if b else None
    pick = html.Div([ui.filters(ui.field("Player", ui.player_picker("h2h-a", a if pa else None), "wide"), ui.field("Opponent", ui.player_picker("h2h-b", b if pb else None), "wide")), dcc.Location(id="h2h-go", refresh="callback-nav")])
    head = ui.heading("Head to Head", "Every meeting of two players, and who the ratings would favour today.")
    if not pa or not pb or a == b:
        return html.Div([head, pick, ui.card(html.P("Choose two different players."))], className="stack")
    na, nb = pa["name"], pb["name"]
    f = queries.career(a)
    f = f[f.opp_id == b]
    real = f[f.status != "W/O"]
    w, n = int(real.won.sum()), len(real)
    cards = []

    if n:
        rows = [("All", w, n - w, w, n - w)]
        for label, g in [(s, real[real.surface == s]) for s in ("Hard", "Clay", "Grass", "Carpet")] + [("Grand Slams", real[real.tier == "G"]), ("Finals", real[real["round"] == "F"]), ("Went the distance", real[(real.sets + real.opp_sets) == real.best_of])]:
            if len(g):
                x = int(g.won.sum())
                rows.append((label, x, len(g) - x, x, len(g) - x))
        fig = split_bar(rows, na, nb)
        cards.append(ui.card(html.H2("Meetings won"), ui.graph(figure=fig, style={"height": f"{fig.layout.height}px"})))

    if a[0] == b[0]:
        best = 5 if a[0] == "M" else 3
        chances = [("Hard", "Hard", 3), ("Clay", "Clay", 3), ("Grass", "Grass", 3)] + ([("Slam, hard", "Hard", 5), ("Slam, clay", "Clay", 5), ("Slam, grass", "Grass", 5)] if best == 5 else [])
        rows = []
        for label, s, sets in chances:
            c = queries.win_chance(a, b, s, sets)
            if c is not None:
                rows.append((label, c, 1 - c, f"{100 * c:.0f}%", f"{100 * (1 - c):.0f}%"))
        if rows:
            fig = split_bar(rows, na, nb)
            old = [p["name"] for p in (pa, pb) if p["last_season"] and p["last_season"] < dt.date.today().year - 1]
            note = "From each player's latest Elo ratings, scaled to match results since 2015. "
            note += f"{' and '.join(old)} {'has' if len(old) == 1 else 'have'} retired or stopped playing, so this uses the last rating." if old else ""
            cards.append(ui.card(html.H2("Who would win today?"), ui.graph(figure=fig, style={"height": f"{fig.layout.height}px"}), html.P(note, className="note")))

    if n:
        ta = metrics.total_rates(real)
        if ta["ace_pct"] == ta["ace_pct"]:
            flip = real.rename(columns={c: c.removeprefix("opp_") if c.startswith("opp_") else f"opp_{c}" for c in metrics.STAT_COLUMNS})
            tb = metrics.total_rates(flip)

            def show(t, k):
                return f"{t[k]:.2f}" if k == "dominance" else ui.pct(t[k])
            rows = [{"m": label, "a": html.Strong(show(ta, k)) if (ta[k] > tb[k]) == up and ta[k] != tb[k] else show(ta, k), "b": html.Strong(show(tb, k)) if (tb[k] > ta[k]) == up and ta[k] != tb[k] else show(tb, k)}
                    for k, (label, _, up) in metrics.RATES.items()]
            cards.append(ui.card(html.H2("Statistics in their meetings"), ui.table({"m": "", "a": na, "b": nb}, rows, numeric=("a", "b")), html.P(f"From the {int((real.svpt.fillna(0) > 0).sum())} meetings with statistics. The better number is bold.", className="note")))
    frames = {na if na != nb else f"{na} ({pa['ioc']})": queries.career(a), nb if na != nb else f"{nb} ({pb['ioc']})": queries.career(b)}
    cards.append(ui.card(html.H2("Elo ratings over time"), ui.graph(figure=compare.elo_lines(frames), style={"height": "420px"})))
    if len(f):
        rows = [{"d": ui.day(r["day"]), "e": r["event"], "s": r["surface"], "r": r["round"], "w": na if r["won"] else nb, "c": r["score"], "t": f"{int(r['minutes']) // 60}:{int(r['minutes']) % 60:02d}" if r["minutes"] == r["minutes"] and r["minutes"] else ""} for r in f.iloc[::-1].to_dict("records")]
        cards.append(ui.card(html.H2("Every meeting"), html.Div(ui.table({"d": "Date", "e": "Tournament", "s": "Surface", "r": "Round", "w": "Winner", "c": "Score", "t": "Time"}, rows, numeric=("t",)), className="tall"), wide=True))
    score = html.Div([html.Div([ui.player_link(a, na), html.Div(w, className="big")], className="side-a"), html.Div("v", className="v"), html.Div([ui.player_link(b, nb), html.Div(n - w, className="big")], className="side-b")], className="scoreline")
    return html.Div([head, pick, score if n else ui.card(html.P(f"{na} and {nb} have never played each other in this database.")), html.Div(cards, className="grid")], className="stack")


@callback(Output("h2h-go", "href"), Input(ui.pick("h2h-a"), "value"), Input(ui.pick("h2h-b"), "value"), State("_pages_location", "search"), prevent_initial_call=True)
def go(a, b, search):
    new = ui.url("/h2h", a=a, b=b)
    return dash.no_update if not a or not b or new.endswith(search or "?") else new
