import datetime as dt
from collections import Counter

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import feeds, queries, ui
from tennisvis.charts import compare, lines, moving, race, theme  # noqa: F401  (lines and race register their feeds)

dash.register_page(__name__, name="Dynamics", title="Dynamics: how the top of tennis changed | TennisVis")

COUNTS = {"slams": "Grand Slams", "big": "Big titles", "all": "All titles"}
# The first players of the two line charts. The careers follow closely, so a replay never waits long for the next name. The two best of the latest champions join them.
GREATS = {"M": ["M104925", "M104745", "M103819", "M101948", "M101736"], "W": ["W200033", "W200414", "W200259", "W200293", "W200652"]}
RANKED = {"M": ["M104925", "M104745", "M103819", "M206173", "M207989"], "W": ["W200033", "W200414", "W200001", "W216347", "W214544"]}


def switch(id, options, value):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value, inline=True, className="switch")


def as_week(text):
    try:
        return {"data-week": dt.date.fromisoformat(text or "").isoformat()}
    except ValueError:
        return {}


def layout(tour=None, week=None, **_):
    today = dt.date.today()
    band = ui.heading("Dynamics", "Who led the rankings, when, and how the great careers grew.", at="/dynamics")
    band.className += " with-choice"
    band.children.append(html.Div(switch("dyn-tour", ui.TOUR_NAMES, tour if tour in ui.TOUR_NAMES else "M"), className="dyn-tour", role="group", **{"aria-label": "Tour"}))
    return html.Div([
        band,
        ui.card(html.Div([html.H2("Ranking race"), html.P(id="race-note", className="note")], className="dyn-head"),
                ui.live("race", id="race", height=520, label="The ten players with the most ranking points in every week, as moving bars", **as_week(week))),
        ui.card(html.H2("Titles over time"),
                ui.filters(ui.field("Players (up to 8)", html.Div(id="slam-pick"), "wide"),
                           ui.field("Count", switch("slam-count-by", COUNTS, "slams"), "auto"),
                           ui.field("Compare by", switch("slam-by", {"year": "Year", "age": "Age"}, "year"), "auto")),
                ui.live("lines", id="slam-count", height=560, label="Titles of the chosen players over time")),
        ui.card(html.H2("Ranking history"), html.P("Any players, week by week. Number 1 is at the top.", className="note top"),
                ui.filters(ui.field("Players (up to 8)", html.Div(id="rank-pick"), "wide")),
                ui.graph("rank-lines", style={"height": "480px"})),
        html.Div([
            ui.card(html.H2("The Top 100 on any date"),
                    ui.filters(ui.field("Date", dcc.DatePickerSingle(id="list-date", date=today, max_date_allowed=today, display_format="D MMM YYYY"), "auto")),
                    html.Div(id="list-table")),
            ui.card(html.Div(id="weeks-head"), ui.live("bars", id="weeks", height=800, label="Players with the most weeks at No. 1")),
        ], className="grid"),
    ], className="stack")


clientside_callback(        # the address keeps the choice, so a link or the back button brings it back. The race adds its week
    """tour => {
        if (location.pathname !== '/dynamics') return;
        const q = new URLSearchParams(location.search);
        if (tour === 'M') q.delete('tour'); else q.set('tour', tour);
        TV.note(location.pathname + (q.size ? '?' + q : ''));
    }""", Input("dyn-tour", "value"), prevent_initial_call=True)


def weeks_card(tour):
    """The heading and the bars of Weeks at No. 1. Weeks from estimated lists stand apart from the official ones."""
    rows = queries.weeks_at_top(tour)[:20]
    guessed = any(w["guess"] for w in rows)

    def text(w):
        said = [str(w["official"])] if w["official"] else []
        return " + ".join([*said, f"{w['guess']} est."] if w["guess"] else said)

    def tip(w):
        return [["official weeks", w["official"]], *([["estimated weeks since June 2026", w["guess"]]] if w["guess"] else []),
                ["first" if tour == "M" else "first in these lists", ui.day(w["since"])], ["latest", ui.day(w["until"])]]
    note = "A list counts until the next one, and the 2020 freeze is left out. "
    note += ("Striped weeks are estimated: the last official list is from 8 June 2026." if tour == "M" and guessed else "The lists run from August 1973 to 8 June 2026." if tour == "M"
             else "These lists run from January 1987 to 8 June 2026, so most weeks of Martina Navratilova and all of Chris Evert's are missing.")
    head = [html.H2("Weeks at No. 1" if tour == "M" else "Weeks at No. 1 since 1987"), html.P(note, className="note top")]
    return head, moving.bars(rows, "n", slot=4, step=40, tip=tip, **({"parts": {"official": ("Official lists", 4), "guess": ("Estimated", 4)}, "text": text} if guessed else {}))


@callback(Output("race", "data-src"), Output("race-note", "children"), Output("slam-pick", "children"), Output("rank-pick", "children"),
          Output("weeks-head", "children"), Output("weeks", "data-json"), Input("dyn-tour", "value"))
@queries.cached(keep=40)
def start(tour):
    slams = queries.slam_titles(tour)
    lately = {r["player_id"] for r in slams if r["season"] >= slams[-1]["season"] - 1}
    today = [p for p, _ in Counter(r["player_id"] for r in slams).most_common() if p in lately and p not in GREATS[tour]]
    note = "The ten players with the most ranking points, week by week. Colours are countries. "
    note += ("Points were about doubled in 2009. Lists after 8 June 2026 are estimated." if tour == "M"
             else "Points were an average per tournament until 1996, and about doubled in 2009.")
    head, bars = weeks_card(tour)
    return (feeds.url("race", tour=tour), note, ui.player_picker("slams", [*GREATS[tour], *today[:2]], multi=True, tour=tour),
            ui.player_picker("rank", RANKED[tour], multi=True), head, ui.pack(bars))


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
    fig = compare.rank_lines({p["name"]: queries.rank_history(i) for i, p in found.items()}) if found else theme.empty("Choose at least one player.")
    return fig.update_layout(height=480)        # as high as its box: when the figure is drawn again Plotly takes the height from here


@callback(Output("list-table", "children"), Input("dyn-tour", "value"), Input("list-date", "date"))
@queries.cached(keep=40)
def ranking(tour, date):
    day = queries.nearest_list(tour, ui.as_date(date) or dt.date.today())
    rows = queries.ranking(tour, day)
    guess = any(r["kind"] == "estimated" for r in rows)
    note = f"Official list of {ui.day(day)}."
    if guess or day > dt.date(2026, 6, 8):
        note = [html.B("Estimated"), f" list of {ui.day(day)}, made from match results. The last official one is from 8 June 2026. "
                "In our tests the first ten places were always right. After that ~ means “about”, and from 51 on only a range is given."]
    return [html.P(note, className="note top"), html.Div(ui.table(
        {"r": "Rank", "p": "Player", "a": "Age", "pts": "Points"},
        [{"r": ui.rank_text(r["rank"], r["kind"]), "p": [ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"])], "a": ui.age(r["dob"], day), "pts": f"{r['points']:,}" if r["points"] else ""}
         for r in rows], numeric=("r", "a", "pts")), className="tall dyn-list")]
