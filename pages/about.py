import dash
from dash import dcc, html

from tennisvis import live, ui
from tennisvis.config import ATTRIBUTION

dash.register_page(__name__, path="/about", name="About the data", title="About the data | TennisVis")


def out(text, href):
    return html.A(text, href=href, target="_blank", rel="noopener")


def points(*items):
    return html.Ul([html.Li(i) for i in items])


def layout(**_):
    meta = live.meta()
    men, women = meta["through"]["M"], meta["through"]["W"]
    rows = [{"w": "Tour matches", "m": ui.day(men["tour"]), "f": ui.day(women["tour"])}, {"w": "Challenger and WTA 125 matches", "m": ui.day(men["challenger"]), "f": ui.day(women["challenger"])},
            {"w": "ITF matches", "m": ui.day(men["itf"]), "f": ui.day(women["itf"])}, {"w": "Official ranking lists", "m": ui.day(men["ranking"]), "f": ui.day(women["ranking"])},
            {"w": "Estimated ranking lists", "m": ui.day(men.get("estimated ranking")) or "none", "f": "none"}]
    return html.Div([
        ui.heading("About the data", f"{meta['matches']:,} matches and {meta['players']:,} players, from the first Wimbledon in 1877 to this season."),
        html.Div([
            ui.card(html.H2("Where the data ends"), html.Div(ui.table({"w": "", "m": "Men", "f": "Women"}, rows), className="wrap")),
            ui.card(html.H2("How it updates itself"), points(
                "Twice a day the site looks for new results. It adds them to the archive, then works out the Elo ratings and the men's rankings again.",
                "New data is shown only if every check passes. Otherwise the site keeps the data it has.",
                f"The data you see now was built on {ui.day(meta['built'])}.")),
            ui.card(html.H2("What it covers"), points(
                "Totals are what this database holds. They can differ slightly from official records, above all before 1990.",
                "Men from 1877 to 1956: Grand Slams and Davis Cup only. From 1957 to 1967: most tournaments.",
                "Women before 1930: only part of the matches.",
                "Serve and return statistics start in 1991 for men. For women they cover part of the matches from 2003, and most from 2007.",
                "The day of a match is known only for some matches of 2026. All others carry the first day of their tournament.",
                "In GeoTennis each player counts for the last country they played for, in all years.",
                "The 500 and 250 levels exist since 2009. Earlier events are shown as other tour events.",
                "A few early Grand Slam finals were added by hand from Wikipedia.")),
            ui.card(html.H2("Estimated rankings"), points(
                "The open archive of official rankings ends on 8 June 2026.",
                "After that, men's lists are rebuilt from the points won in the past 52 weeks, and corrected whenever a match record states a player's ranking.",
                "Tested on official lists from January to May 2026, the Top 10 was right every time and 93 of 100 places in the Top 100 were exact. That is why places 11 to 50 carry a ~ and later places are shown as a range.",
                "Women's lists are not estimated, so they stop on 8 June 2026.")),
            ui.card(html.H2("Elo ratings"), points(
                "Every player starts at 1500. After each match the winner takes points from the loser, and more for beating a stronger player.",
                "New players move faster than veterans, because less is known about them.",
                "There is one rating for all matches and one for each surface. Walkovers do not count.",
                "The chance of winning a match comes from the gap between two ratings, scaled to fit results since 2015.")),
            ui.card(html.H2("Sources and licence"), html.P(ATTRIBUTION), points(
                ["Matches, players and rankings to June 2026: ", out("Jeff Sackmann / Tennis Abstract", "https://github.com/JeffSackmann"), ", licensed ", out("CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/"), ". Changes: merged, cleaned and extended with ratings."],
                ["Results after that: ", out("TennisMyLife", "https://stats.tennismylife.org"), "."],
                "Results before 1980 that the archive lacks, and players' birthplaces: earlier versions of this site, from Tennis Abstract and the ATP Tour.")),
            ui.card(html.H2("Charts and open-source parts"), html.P("The moving charts follow the Flourish charts that Jerry Cheng made for the first version of this site. They are now drawn by the site itself, and no chart uses Flourish any more."), points(
                [out("D3", "https://d3js.org"), " (ISC) draws the moving charts. ", out("Plotly", "https://plotly.com/python/"), " (MIT) draws the others, and ", out("Dash", "https://dash.plotly.com"), " (MIT) runs the pages."],
                ["Map shapes: ", out("Natural Earth", "https://www.naturalearthdata.com"), " (public domain), through ", out("world-atlas", "https://github.com/topojson/world-atlas"), " (ISC)."],
                ["Flags: ", out("circle-flags", "https://github.com/HatScripts/circle-flags"), " (MIT)."],
                ["Fonts: ", out("Cormorant Garamond", "https://github.com/CatharsisFonts/Cormorant"), ", ", out("Archivo", "https://github.com/Omnibus-Type/Archivo"), " and ", out("Source Sans 3", "https://github.com/adobe-fonts/source-sans"), " (SIL Open Font License)."],
                [out("Full licence texts", "/assets/LICENCES.txt"), "."])),
            ui.card(html.H2("Questions and mistakes"), html.P(["Found a mistake, or miss something? ", out("Tell me on GitHub", "https://github.com/JerryCG/tennis-vis/issues"), ", or write to ", html.A("chengguo@uchicago.edu", href="mailto:chengguo@uchicago.edu"), "."]),
                    html.P(["The code is open too: ", out("JerryCG/tennis-vis", "https://github.com/JerryCG/tennis-vis"), "."]), html.P(dcc.Link("Back to the home page", href="/"))),
        ], className="grid about"),
    ], className="stack")
