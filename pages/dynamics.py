import datetime as dt
from collections import Counter

import dash
from dash import ALL, Input, Output, State, callback, dcc, html

from tennisvis import feeds, queries, ui
from tennisvis.charts import compare, lines, moving, race, theme  # noqa: F401  (lines and race register their feeds)

dash.register_page(__name__, name="Dynamics", title="Dynamics: how the top of tennis changed | TennisVis")

COUNTS = {"slams": "Grand Slams", "big": "Big titles", "all": "All titles"}


def switch(id, options, value):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value, inline=True, className="switch")


def layout(**_):
    today = dt.date.today()
    band = ui.heading("Dynamics", "Who led the rankings, when, and how the great careers grew.")
    band.children.append(html.Div(switch("dyn-tour", ui.TOUR_NAMES, "M"), className="dyn-tour", role="group", **{"aria-label": "Tour"}))
    return html.Div([
        band,
        ui.card(html.Div([html.H2("Ranking race"), html.P(id="race-note", className="note")], className="dyn-head"),
                ui.live("race", id="race", height=520, label="The ten players with the most ranking points in every week, as moving bars")),
        ui.card(html.H2("Titles over time"),
                ui.filters(ui.field("Players (up to 8)", html.Div(id="slam-pick"), "wide"),
                           ui.field("Count", switch("slam-count-by", COUNTS, "slams"), "auto"),
                           ui.field("Compare by", switch("slam-by", {"year": "Year", "age": "Age"}, "year"), "auto")),
                ui.live("lines", id="slam-count", height=560, label="Titles of the chosen players over time")),
        ui.card(html.H2("Ranking history"), html.P("Any players, week by week. Number 1 is at the top.", className="note top"),
                ui.filters(ui.field("Players (up to 8)", ui.player_picker("rank", ["M104925", "M104745", "M103819", "M206173", "M207989"], multi=True), "wide")),
                ui.graph("rank-lines", style={"height": "480px"})),
        html.Div([
            ui.card(html.H2("The Top 100 on any date"),
                    ui.filters(ui.field("Date", dcc.DatePickerSingle(id="list-date", date=today, max_date_allowed=today, display_format="D MMM YYYY"), "auto")),
                    html.Div(id="list-table")),
            ui.card(html.H2("Weeks at No. 1"), ui.live("bars", id="weeks", height=800, label="Players with the most weeks at No. 1"),
                    html.P("Counted from the lists since 1973 (men) and 1987 (women). A list counts until the next one, and the 2020 freeze is left out.", className="note")),
        ], className="grid"),
    ], className="stack")


@callback(Output("race", "data-src"), Output("race-note", "children"), Output("slam-pick", "children"), Output("weeks", "data-json"), Input("dyn-tour", "value"))
@queries.cached(keep=40)
def start(tour):
    top = Counter(r["player_id"] for r in queries.slam_titles(tour))
    order = [p for p, _ in top.most_common()]
    active = [p for p in order if (queries.player(p)["last_season"] or 0) >= dt.date.today().year - 1]
    best = [*order[:5], *[p for p in active if p not in order[:5]][:2]]        # the all-time best and the best still playing
    note = "The ten players with the most ranking points, week by week. Colours are countries. "
    note += ("Points were about doubled in 2009. Lists after 8 June 2026 are estimated." if tour == "M"
             else "Points were an average per tournament until 1996, and about doubled in 2009.")
    weeks = queries.weeks_at_top(tour, 20)
    bars = ui.pack(moving.bars(weeks, "n", slot=4, step=40, tip=lambda w: [["first time", ui.day(w["since"])], ["latest", ui.day(w["until"])]]))
    return feeds.url("race", tour=tour), note, ui.player_picker("slams", best, multi=True, tour=tour), bars


@callback(Output("slam-count", "data-src"), inputs={"ids": Input(ui.pick("slams", ALL), "value"), "by": Input("slam-by", "value"), "count": Input("slam-count-by", "value")},
          state={"tour": State("dyn-tour", "value")})
def slam_lines(ids, by, tour, count="slams"):
    if not ids:         # the picker is not on the page yet
        raise dash.exceptions.PreventUpdate
    return feeds.url("lines", tour=tour, players=",".join((ids[0] or [])[:theme.MAX_PLAYERS]), by=by, count=count)


@callback(Output("rank-lines", "figure"), Input(ui.pick("rank"), "value"))
@queries.cached(keep=40)
def rank_lines(ids):
    found = queries.players((ids or [])[:theme.MAX_PLAYERS])
    return compare.rank_lines({p["name"]: queries.rank_history(i) for i, p in found.items()}) if found else theme.empty("Choose at least one player.")


@callback(Output("list-table", "children"), Input("dyn-tour", "value"), Input("list-date", "date"))
@queries.cached(keep=40)
def ranking(tour, date):
    day = queries.nearest_list(tour, ui.as_date(date) or dt.date.today())
    rows = queries.ranking(tour, day)
    guess = any(r["kind"] == "estimated" for r in rows)
    note = f"List of {ui.day(day)}. " + ("Estimated from match results; the last official list is from 8 June 2026." if guess or day > dt.date(2026, 6, 8) else "Official list.")
    return [html.P(note, className="note top"), html.Div(ui.table(
        {"r": "Rank", "p": "Player", "a": "Age", "pts": "Points"},
        [{"r": ui.rank_text(r["rank"], r["kind"]), "p": [ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"])], "a": ui.age(r["dob"], day), "pts": f"{r['points']:,}" if r["points"] else ""}
         for r in rows], numeric=("r", "a", "pts")), className="tall dyn-list")]
