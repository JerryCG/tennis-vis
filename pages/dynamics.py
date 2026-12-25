import datetime as dt
import json
from collections import Counter

import dash
from dash import Input, Output, State, callback, clientside_callback, dcc, html

from tennisvis import feeds, queries, ui
from tennisvis.charts import compare, lines, moving, race, theme  # noqa: F401  (lines and race register their feeds)

dash.register_page(__name__, name="Dynamics", title="Dynamics: how the top of tennis changed | TennisVis")

# "Careers compared" shows titles over time or the ranking week by week. Titles have three switches of their own.
VIEWS = {"titles": "Titles", "ranking": "Ranking"}
SHOWS = {"scores": "Scores", "ranks": "Ranks"}
COUNTS = {"slams": "Grand Slams", "big": "Big titles", "all": "All titles"}
TIMES = {"year": "Year", "age": "Age"}
NOTES = {"scores": "Each step up is a title.", "ranks": "On equal totals, the first to get there leads.", "ranking": "Week by week, with number 1 at the top. Dotted weeks are estimated."}
# The first players there. Their careers follow closely, so a replay never waits long for the next name. The two best of the latest champions join them.
GREATS = {"M": ["M104925", "M104745", "M103819", "M101948", "M101736"], "W": ["W200033", "W200414", "W200259", "W200293", "W200652"]}
OFFICIAL = dt.date(2026, 6, 8)      # the day of the last official lists


def switch(id, options, value):
    return dcc.RadioItems(id=id, options=[{"label": v, "value": k} for k, v in options.items()], value=value if value in options else next(iter(options)), inline=True, className="switch")


def head(title, note, *control):
    """The heading line of a card: its title, one line about it, and at the right end what changes only this card."""
    return html.Div([html.H2(title), note, *control], className="dyn-head")


def layout(tour=None, week=None, players=None, view=None, show=None, count=None, by=None, **_):
    """`week` belongs to the race and to the Top 100: both show the list of that week. Without it the race plays and the newest list is shown."""
    tour = tour if tour in ui.TOUR_NAMES else "M"
    dates, week = queries.list_dates(tour), as_week(week)
    day = min(max(week, dates[0]), dates[-1]) if week else dates[-1]
    first = first_players(tour)
    slots = [p if p and queries.player(p) else None for p in (players or "").split(",")][:theme.MAX_PLAYERS]
    slots = slots if any(slots) else first
    view, show = view if view in VIEWS else "titles", show if show in SHOWS else "scores"
    weeks_head, weeks = weeks_card(tour)
    return html.Div([
        ui.heading("Dynamics", "Who led the rankings, and how careers compare.", "/dynamics", ui.tour_switch("dyn-tour", tour)),
        ui.card(head("Ranking race", html.P("The Top 10 by points. Colours are countries.", className="note"), html.A(href="#top100", id="race-list", hidden=True)),
                ui.live("race", feeds.url("race", tour=tour), id="race", height=400, label="The ten players with the most ranking points in every week, as moving bars",
                        **{"data-week": day.isoformat() if week else "", "data-tells": "list-date"}), id="race-card"),
        html.Div([
            ui.card(head("The Top 100 on any date", None, html.Div(dcc.DatePickerSingle(id="list-date", date=day, min_date_allowed=dates[0], max_date_allowed=dates[-1], display_format="D MMM YYYY"))),
                    html.Div(ranking(tour, day), id="list-table"), id="top100"),
            ui.card(html.Div(weeks_head, id="weeks-head"), html.Div(weeks, id="weeks-body"), id="weeks"),
        ], className="grid dyn-pair"),
        html.Section([
            head("Careers compared", html.P(id="career-note", className="note"), switch("career-view", VIEWS, view)),
            ui.filters(ui.field("Players (up to 8)", html.Div(career_picker(slots), id="career-pick"), "wide"),
                       ui.fold("What the lines show", ui.field("Count", switch("career-count", COUNTS, count), "auto"), ui.field("Compare by", switch("career-by", TIMES, by), "auto"),
                               ui.field("Show as", switch("career-show", SHOWS, show), "auto"), id="career-titles")),
            ui.live("lines", id="slam-count", height=400, label="Titles of the chosen players over time", **{"data-mode": show}),
            html.Div([html.Div(id="rank-key", className="tv-key"), ui.graph("rank-lines", style={"height": "100%"})], id="career-ranking"),
            dcc.Store(id="career-slots", data=slots),
        ], className="card", id="careers", **{"data-view": view, "data-first": ",".join(first)}),
        ui.onward(dcc.Link("Elo ratings", id="dyn-elo", href="/elo"), dcc.Link("Compare their statistics", id="dyn-stats", href="/stats"), dcc.Link("The Top 100 on the map", id="dyn-geo", href="/geotennis")),
    ], className="stack", id="dyn-page")


def as_week(text):
    try:
        return dt.date.fromisoformat(text or "")
    except ValueError:
        return None


def first_players(tour):
    slams = queries.slam_titles(tour)
    lately = {r["player_id"] for r in slams if r["season"] >= slams[-1]["season"] - 1}
    today = [p for p, _ in Counter(r["player_id"] for r in slams).most_common() if p in lately and p not in GREATS[tour]]
    return [*GREATS[tour], *today[:2]]


def career_picker(slots):
    return ui.player_picker("careers", [p for p in slots if p], multi=True)


def weeks_card(tour):
    """The heading and the bars of Weeks at No. 1. Weeks from estimated lists stand apart from the official ones."""
    rows = queries.weeks_at_top(tour)
    guessed = any(w["guess"] for w in rows)

    def text(w):
        said = [str(w["official"])] if w["official"] else []
        return " + ".join([*said, f"{w['guess']} est."] if w["guess"] else said)

    def tip(w):
        return [["official weeks", w["official"]], *([["estimated weeks since June 2026", w["guess"]]] if w["guess"] else []),
                ["first" if tour == "M" else "first in these lists", ui.day(w["since"])], ["latest", ui.day(w["until"])]]
    parts = {"parts": {"official": ("Official lists", 4), "guess": (f"Estimated since {ui.day(OFFICIAL)}", 4)}, "text": text} if guessed else {}
    note = "From the first list in August 1973, without the freeze of 2020." if tour == "M" else "Chris Evert's weeks and most of Martina Navratilova's are missing, because these lists start in 1987."
    bars = ui.live("bars", data=moving.bars(rows, "n", slot=4, step=42, tip=tip, **parts), height=420, label="Players with the most weeks at No. 1")
    title = html.H2("Weeks at No. 1" if tour == "M" else "Weeks at No. 1 since 1987", className="dyn-head")
    # the key: the other tour starts with ten rows again
    return [title, html.P(note, className="note top")], html.Div([html.Div(bars, className="cut"), ui.show_all(len(rows), "players")], key=tour)


@callback(Output("race", "data-src"), Output("weeks-head", "children"), Output("weeks-body", "children"), Output("career-pick", "children"), Output("careers", "data-first"),
          Output("list-date", "date"), Output("list-date", "min_date_allowed"), Output("list-date", "max_date_allowed"),
          Input("dyn-tour", "value"), State("list-date", "date"), State("list-date", "max_date_allowed"), prevent_initial_call=True)
def start(tour, date=None, newest=None):
    """The other tour. A chosen week stays, and the newest list stays the newest."""
    dates, date, newest, first = queries.list_dates(tour), ui.as_date(date), ui.as_date(newest), first_players(tour)
    day = dates[-1] if not date or not newest or date >= newest else min(max(date, dates[0]), dates[-1])
    return feeds.url("race", tour=tour), *weeks_card(tour), career_picker(first), ",".join(first), day, dates[0], dates[-1]


@callback(Output("list-table", "children"), Input("dyn-tour", "value"), Input("list-date", "date"), prevent_initial_call=True)
@queries.cached(keep=40)
def ranking(tour, date):
    dates = queries.list_dates(tour)
    day = queries.nearest_list(tour, ui.as_date(date) or dates[-1])
    rows = queries.ranking(tour, day)
    guess = day > OFFICIAL
    note = [html.B("Estimated"), f" from match results, {ui.day(day)}. "] if guess else [f"Official list of {ui.day(day)}{', our newest one' if day == dates[-1] else ''}. "]
    note.append(html.Button("Show the newest", id="list-newest", type="button") if day != dates[-1] else f"The last official list is from {ui.day(OFFICIAL)}." if guess else None)
    table = ui.table({"r": "Rank", "p": "Player", "a": "Age", "pts": "Points"},
                     [{"r": ui.rank_text(r["rank"], r["kind"]), "p": [ui.flag(r["ioc"]), ui.player_link(r["player_id"], r["name"])], "a": ui.age(r["dob"], day), "pts": f"{r['points']:,}" if r["points"] else ""} for r in rows],
                     numeric=("r", "a", "pts"), first=10, what="players")
    sure = html.P(["In our tests the first ten places were always right. After that ~ means “about”, and from 51 on only a range is given. ", dcc.Link("How we estimate", href="/about#estimated")], className="note list-sure")
    return [html.P(note, className="note top"), table, sure if guess else None]


@callback(Output("slam-count", "data-src"), Input("career-slots", "data"), Input("career-view", "value"), Input("career-by", "value"), Input("career-count", "value"))
def slam_lines(slots, view, by, count):
    if view != "titles":        # the chart keeps what it shows until it is seen again
        raise dash.exceptions.PreventUpdate
    return feeds.url("lines", players=",".join(p or "" for p in slots), by=by, count=count)


@callback(Output("rank-lines", "figure"), Output("rank-key", "children"), Input("career-slots", "data"), Input("career-view", "value"))
@queries.cached(keep=40)
def rank_lines(slots, view):
    if view != "ranking":
        raise dash.exceptions.PreventUpdate
    found = queries.players(p for p in slots if p)
    colors = {p["name"]: slots.index(i) for i, p in found.items()}
    fig = compare.rank_lines({p["name"]: queries.rank_history(i) for i, p in found.items()}, {n: theme.SERIES[k] for n, k in colors.items()}) if found else theme.empty("Choose at least one player.")
    return fig.update_layout(height=None), [html.Span([html.I(style={"background": f"var(--s{colors[p['name']] + 1})"}), ui.player_link(i, p["name"])]) for i, p in found.items()]


# A player keeps the colour, which is the place in this list, while others are added or removed.
clientside_callback(
    """(ids, slots) => {
        const next = (slots || []).map(p => (ids || []).includes(p) ? p : null);
        (ids || []).slice(0, 8).filter(p => !next.includes(p)).forEach(p => { const free = next.indexOf(null); if (free < 0) next.push(p); else next[free] = p; });
        while (next.length && !next[next.length - 1]) next.pop();
        return next;
    }""", Output("career-slots", "data"), Input(ui.pick("careers"), "value"), State("career-slots", "data"), prevent_initial_call=True)

clientside_callback(        # which chart, which controls and which line about it
    "(view, show) => [view, show, " + json.dumps(NOTES) + "[view === 'ranking' ? view : show]]",
    Output("careers", "data-view"), Output("slam-count", "data-mode"), Output("career-note", "children"), Input("career-view", "value"), Input("career-show", "value"))

clientside_callback(        # the race goes to a chosen week, and beside it stands the way to the whole list. The newest list is no choice
    """(date, newest) => {
        const week = date && date.slice(0, 10) !== newest.slice(0, 10) ? date.slice(0, 10) : '';
        return [week, week ? 'Top 100 on ' + TV.date(week) : '', !week];
    }""", Output("race", "data-week"), Output("race-list", "children"), Output("race-list", "hidden"), Input("list-date", "date"), State("list-date", "max_date_allowed"))

clientside_callback("(n, newest) => n ? newest : dash_clientside.no_update", Output("list-date", "date", allow_duplicate=True), Input("list-newest", "n_clicks"), State("list-date", "max_date_allowed"), prevent_initial_call=True)

clientside_callback(        # the address keeps every choice, so a link or the back button brings it back, and the next steps carry them along
    """(tour, week, slots, view, show, count, by, first) => {
        const q = new URLSearchParams(), set = (k, v, usual) => { if (v && v !== usual) q.set(k, v); }, players = (slots || []).map(p => p || '').join(',');
        set('tour', tour, 'M'); set('week', week); set('players', players, first); set('view', view, 'titles');
        set('show', show, 'scores'); set('count', count, 'slams'); set('by', by, 'year');
        const text = String(q).replaceAll('%2C', ','), to = tour === 'M' ? '' : '?tour=' + tour, map = week && (to ? '&' : '?') + 'date=' + week;
        if (location.pathname === '/dynamics' && location.search !== (text && '?' + text)) TV.note('/dynamics' + (text && '?' + text) + location.hash);
        return ['/elo' + to, '/stats' + (players && '?players=' + players), '/geotennis' + to + (map || '')];
    }""", Output("dyn-elo", "href"), Output("dyn-stats", "href"), Output("dyn-geo", "href"),
    Input("dyn-tour", "value"), Input("race", "data-week"), Input("career-slots", "data"), Input("career-view", "value"), Input("career-show", "value"), Input("career-count", "value"), Input("career-by", "value"),
    State("careers", "data-first"))

clientside_callback(        # an address with #top100, #weeks or #careers opens there. The charts above are still growing: stay with it until the visitor takes over
    """() => {
        const at = location.hash && document.getElementById(location.hash.slice(1)), page = document.getElementById('dyn-page');
        if (!at || !page.contains(at)) return dash_clientside.no_update;
        const go = new ResizeObserver(() => at.scrollIntoView()), stop = () => go.disconnect(); go.observe(page); setTimeout(stop, 3000);
        for (const by of ['wheel', 'pointerdown', 'keydown']) addEventListener(by, stop, { once: true });
        return dash_clientside.no_update;
    }""", Output("dyn-page", "className"), Input("dyn-page", "id"))
