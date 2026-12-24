import dash
from dash import dcc, html

from tennisvis import live, ui

dash.register_page(__name__, path="/about", name="About the data", title="About the data | TennisVis")


def layout(**_):
    meta = live.meta()
    t = meta["through"]
    rows = [{"w": "Tour matches", "m": ui.day(t["M"]["tour"]), "f": ui.day(t["W"]["tour"])}, {"w": "Challenger and WTA 125 matches", "m": ui.day(t["M"]["challenger"]), "f": ui.day(t["W"]["challenger"])},
            {"w": "ITF matches", "m": ui.day(t["M"]["itf"]), "f": ui.day(t["W"]["itf"])}, {"w": "Official ranking lists", "m": ui.day(t["M"]["ranking"]), "f": ui.day(t["W"]["ranking"])},
            {"w": "Estimated ranking lists", "m": ui.day(t["M"].get("estimated ranking")), "f": "none"}]
    return html.Div([
        ui.heading("About the data"),
        ui.card(html.H2("How recent it is"), ui.table({"w": "", "m": "Men, through", "f": "Women, through"}, rows), html.P(f"This data was built on {ui.day(meta['built'])}. The site looks for new results twice a day.", className="note")),
        ui.card(html.H2("What it covers"), html.Ul([
            html.Li("Totals are what this database holds. They can differ slightly from official records, above all before 1990."),
            html.Li("Men from 1877 to 1956: Grand Slams and Davis Cup only. From 1957 to 1967: most tournaments."),
            html.Li("Women before 1930: only part of the matches."),
            html.Li("Serve and return statistics start in 1991 for men and 2003 for women."),
            html.Li("The 500 and 250 levels exist since 2009. Earlier events are shown as other tour events."),
            html.Li("A few early Grand Slam finals were added by hand from Wikipedia."),
        ])),
        ui.card(html.H2("Estimated rankings"), html.P("The open archive of official rankings ends on 8 June 2026. After that, men's lists are rebuilt from points won in the past 52 weeks, and corrected whenever a match record states a player's ranking. "
                                                     "Tested on official lists from January to May 2026, the Top 10 was right every time and 93 of 100 places in the Top 100 were exact. That is why places 11 to 50 carry a ~ and later places are shown as a range. "
                                                     "Women's lists are not estimated, so they stop on 8 June 2026.")),
        ui.card(html.H2("Sources and licence"), html.Ul([
            html.Li(["Matches, players and rankings to June 2026: ", html.A("Jeff Sackmann / Tennis Abstract", href="https://github.com/JeffSackmann", target="_blank"), ", licensed ", html.A("CC BY-NC-SA 4.0", href="https://creativecommons.org/licenses/by-nc-sa/4.0/", target="_blank"), ". Changes: merged, cleaned and extended with ratings."]),
            html.Li(["Results after that: ", html.A("TennisMyLife", href="https://stats.tennismylife.org", target="_blank"), "."]),
            html.Li("Results before 1980 that the archive lacks, and players' birthplaces: earlier versions of this site, from Tennis Abstract and the ATP Tour."),
        ]), html.P(["For non-commercial use only. Found a mistake? ", html.A("Tell me on GitHub", href="https://github.com/JerryCG/tennis-vis/issues", target="_blank"), "."])),
        html.P(dcc.Link("Back to the home page", href="/")),
    ], className="stack narrow")
