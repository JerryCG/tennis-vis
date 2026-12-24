import dash
from dash import Input, Output, State, callback, dcc, html

from tennisvis import metrics, queries, ui

dash.register_page(__name__, name="Records Search", title="Records Search: any match of any player | TennisVis")
PAGE = 50
ROUNDS = {"F": "Final", "SF": "Semifinal", "QF": "Quarterfinal", "R16": "Round of 16", "R32": "Round of 32", "R64": "Round of 64", "R128": "Round of 128", "RR": "Round robin", "BR": "Bronze medal"}
EVENTS = {**queries.EVENT_GROUPS, **{s: s for s in queries.SLAMS}}
OPPONENTS = [(k, {"Big2": "Big 2 (Djokovic, Nadal)", "Big3": "Big 3 (with Federer)", "Big4": "Big 4 (with Murray)"}[k]) for k in queries.GROUPS] + [(k, f"Top {n} opponents") for k, n in queries.TOPS.items()]
LITE = {"i": "#", "day": "Date", "event": "Tournament", "surface": "Surface", "round": "Round", "wl": "", "opp": "Opponent", "opp_rank": "Rank", "score": "Score", "time": "Time"}
FULL = LITE | {"rank": "Own rank"} | {k: v[1] for k, v in metrics.RATES.items()}
NUMBERS = ("i", "opp_rank", "rank", "time", *metrics.RATES)


def layout(player="M104925", opponent=None, event=None, surface=None, round=None, result=None, start=None, end=None, level="tour", **_):
    player = player if queries.player(player) else "M104925"
    opponent = opponent if opponent in queries.GROUPS or opponent in queries.TOPS or queries.player(opponent) else None
    return html.Div([
        ui.heading("Records Search", "Every match of a player, filtered any way you like."),
        ui.card(
            ui.filters(ui.field("Player", ui.player_picker("rec", player), "wide"), ui.field("Opponent", ui.player_picker("rec-opp", opponent, placeholder="All opponents", extra=OPPONENTS), "wide"),
                       ui.field("Dates", dcc.DatePickerRange(id="rec-dates", start_date=start, end_date=end, clearable=True, display_format="D MMM YYYY", start_date_placeholder_text="Start", end_date_placeholder_text="End"), "auto")),
            ui.filters(ui.field("Tournament", dcc.Dropdown(id="rec-event", options=[{"label": v, "value": k} for k, v in EVENTS.items()], value=event, placeholder="All tournaments")),
                       ui.field("Surface", ui.choice("rec-surface", ["Hard", "Clay", "Grass", "Carpet"], surface, "All surfaces")),
                       ui.field("Round", ui.choice("rec-round", ROUNDS, round, "All rounds")),
                       ui.field("Result", ui.choice("rec-result", {"Win": "Won", "Lose": "Lost", "Tie-break Win": "Won in a deciding tie-break", "Tie-break Lose": "Lost in a deciding tie-break"}, result, "All results")),
                       ui.field("Streak", ui.choice("rec-streak", {"Longest Wins": "Longest winning streak", "Longest Losses": "Longest losing streak"}, None, "No streak")),
                       ui.field("Level", ui.choice("rec-level", {"tour": "Tour level", "all": "All levels, with ITF and qualifying"}, level, clearable=False)),
                       ui.field("Columns", ui.choice("rec-columns", {"lite": "Main", "all": "All statistics"}, "lite", clearable=False), "auto")),
        ),
        html.Div(id="rec-summary", className="tiles"),
        ui.card(html.Div([html.Button("Newer", id="rec-prev", className="plain", n_clicks=0), html.Span(id="rec-where"), html.Button("Older", id="rec-next", className="plain", n_clicks=0),
                          html.Button("Download CSV", id="rec-csv", className="plain push", n_clicks=0)], className="pager"),
                dcc.Store(id="rec-page", data=0), dcc.Download(id="rec-file"), html.Div(id="rec-table"),
                html.P("Older matches show the first day of the tournament, because their own date is not known.", className="note")),
    ], className="stack")


@callback(Output("rec-event", "options"), Input(ui.pick("rec"), "value"))
@queries.cached
def events(pid):
    names = queries.career(pid).query("tier in ['G','F','M','O','500','250','T','D']").event.value_counts() if pid else {}
    return [{"label": v, "value": k} for k, v in EVENTS.items()] + [{"label": n, "value": n} for n in sorted(names.index if len(names) else []) if n not in EVENTS and n]


FILTERS = [State(ui.pick("rec"), "value"), State(ui.pick("rec-opp"), "value"), State("rec-surface", "value"), State("rec-event", "value"), State("rec-round", "value"),
           State("rec-result", "value"), State("rec-streak", "value"), State("rec-dates", "start_date"), State("rec-dates", "end_date"), State("rec-level", "value")]


@callback(Output("rec-page", "data"), Input("rec-prev", "n_clicks"), Input("rec-next", "n_clicks"), *[Input(s.component_id, s.component_property) for s in FILTERS], State("rec-page", "data"),
          prevent_initial_call=True)
def turn(_a, _b, *rest):
    page = rest[-1] or 0
    return max(0, page - 1) if dash.ctx.triggered_id == "rec-prev" else page + 1 if dash.ctx.triggered_id == "rec-next" else 0


def show(value, key):
    if value is None or value != value:
        return ""
    return f"{value:.2f}" if key == "dominance" else f"{value:.1f}" if key in metrics.RATES else f"{int(value)}"


@callback(Output("rec-table", "children"), Output("rec-summary", "children"), Output("rec-where", "children"), Output("rec-prev", "disabled"), Output("rec-next", "disabled"),
          Input("rec-page", "data"), Input("rec-columns", "value"), *[Input(s.component_id, s.component_property) for s in FILTERS])
def search(page, columns, *chosen):
    if not chosen[0]:
        return html.P("Choose a player to start."), [], "", True, True
    f = queries.records(*chosen)
    n = len(f)
    page = min(page or 0, max(0, (n - 1) // PAGE))
    part = f.iloc[page * PAGE:(page + 1) * PAGE]
    if columns == "all":
        part = metrics.with_rates(part)
    rows = []
    for i, r in enumerate(part.to_dict("records"), page * PAGE + 1):
        rows.append({"i": i, "day": ui.day(r["day"]), "event": dcc.Link(r["event"], href=ui.url("/tournaments", tour=r["player_id"][0], name=r["event"], season=r["season"])) if r["tier"] in queries.TOUR and r["tier"] != "D" else r["event"],
                     "surface": r["surface"], "round": r["round"], "wl": html.Span("Won" if r["won"] else "Lost", className="won" if r["won"] else "lost"), "opp": ui.player_link(r["opp_id"], r["opp_name"]),
                     "opp_rank": show(r["opp_rank"], ""), "rank": show(r["rank"], ""), "score": r["score"], "time": f"{int(r['minutes']) // 60}:{int(r['minutes']) % 60:02d}" if r["minutes"] == r["minutes"] and r["minutes"] else ""}
                    | ({k: show(r[k], k) for k in metrics.RATES} if columns == "all" else {}))
    real = f[f.status != "W/O"]
    won, lost = int(real.won.sum()), int((~real.won).sum())
    tiles = [ui.tile("Matches", f"{len(real):,}"), ui.tile("Won-lost", ui.record(won, lost), ui.pct(100 * won / (won + lost)) if won + lost else None), ui.tile("Titles", int((f.won & (f["round"] == "F") & (f.tier != "D")).sum())),
             ui.tile("Tie-breaks", ui.record(real.breakers.sum(), real.opp_breakers.sum())),
             ui.tile("Average time", f"{int(real.minutes.mean()) // 60}h {int(real.minutes.mean()) % 60:02d}m" if real.minutes.notna().any() else "–")]
    where = f"{page * PAGE + 1:,} to {page * PAGE + len(part):,} of {n:,}, newest first" if n else "No matches fit these filters"
    return ui.table(FULL if columns == "all" else LITE, rows, numeric=NUMBERS) if n else None, tiles, where, page == 0, (page + 1) * PAGE >= n


@callback(Output("rec-file", "data"), Input("rec-csv", "n_clicks"), *FILTERS, prevent_initial_call=True)
def download(clicks, *chosen):
    if not clicks or not chosen[0]:
        raise dash.exceptions.PreventUpdate
    f = metrics.with_rates(queries.records(*chosen))
    name = queries.player(chosen[0])["name"]
    keep = ["day", "event", "label", "surface", "round", "won", "opp_name", "rank", "opp_rank", "score", "minutes", *metrics.STAT_COLUMNS, *metrics.RATES]
    return dcc.send_data_frame(f[keep].rename(columns={"day": "date", "opp_name": "opponent"}).to_csv, f"tennisvis {name}.csv", index=False, float_format="%.4g", date_format="%Y-%m-%d")
