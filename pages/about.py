import dash
from dash import html

from tennisvis import live, queries, ui
from tennisvis.config import ARCHIVE_END, ESTIMATES

dash.register_page(__name__, path="/about", name="About the data", title="About the data | 果子狸のTennisVis")
SECTIONS = {"new": "How new it is", "coverage": "What it covers", "estimated": "What is estimated", "sources": "Sources and licences", "made": "Who made it"}


def out(text, href):
    return html.A(text, href=href, target="_blank", rel="noopener")


def section(key, *body):
    return html.Section([html.H2(SECTIONS[key]), *body], id=key)


def terms(**said):
    """Short paragraphs, each with its subject beside it."""
    return html.Dl([html.Div([html.Dt(k.replace("_", " ")), html.Dd(v)]) for k, v in said.items()], className="about-terms")


def layout(**_):
    meta = live.meta()
    men, women = meta["through"]["M"], meta["through"]["W"]
    dates = [{"w": name, "m": ui.day(men.get(k)) or "none", "f": ui.day(women.get(k)) or "none"} for k, name in (
        ("tour", "Tour matches"), ("challenger", "Challengers and WTA 125"), ("itf", "ITF events"), ("ranking", "Official rankings"))]
    if weeks := queries.guessed_weeks():
        dates.append({"w": "Estimated rankings", "m": ui.day(weeks[-1][1]), "f": "none"})
    last, guessed = max(live.newest("M"), live.newest("W")), ui.guessed_weeks()
    text = [
        html.P(f"{meta['matches']:,} matches from the first Wimbledon in 1877 to {ui.day(last)}, and the names of {meta['players']:,} men and women.", className="about-lead"),
        section("new", html.P("The newest result or list of each kind:"), ui.table({"w": "", "m": "Men", "f": "Women"}, dates),
                html.P(" ".join(f"{ui.TOUR_NAMES[t]}: {gap[1][0].lower()}{gap[1][1:]}" for t in "WM" if (gap := ui.missing(t))) + " We know no source for them that we may use.") if any(map(ui.missing, "MW")) else None,
                html.P("Where the day of a match is not known, the first day of its tournament counts."),
                html.P("Twice a day the site looks for new results of the two tours and of the men's Challengers. It adds them to the archive and works out the Elo ratings again, and the men's Top 100 of weeks without an official list. "
                       f"New data is shown only if every check passes. Otherwise the site keeps the data it has. What you see now was built on {ui.day(meta['built'])}.")),
        section("coverage", terms(
            Men="Matches start in 1877. Until 1956 there are only Grand Slams and the Davis Cup. From 1957 to 1967 most tournaments are here.",
            Women="Matches start in 1915. Before 1930 only part of them are here.",
            Totals="They are what this database holds, and can differ slightly from official records, above all before 1990.",
            Serve_and_return="Statistics start in 1991 for men. For women they cover part of the matches from 2003, and most from 2007.",
            Days="The day of a match is known only for some matches since 2026. All others carry the first day of their tournament.",
            Levels="The 500 and 250 levels exist since 2009. Earlier events are shown as other tour events. The 1000 events are counted from 1990.",
            Countries="In GeoTennis each player counts for the last country they played for, in all years.",
            Elo=["Every match but walkovers, exhibitions and juniors moves the ratings. The chance of winning a match comes from the gap between two ratings, scaled to fit results since 2015. ", ui.mine("How Elo works", "/elo#how"), "."])),
        section("estimated",
                html.P(f"{'Only some of the men’s lists: those ' + ('' if guessed.startswith('since') else 'of ') + guessed + '. We could not get the official ones. ' if guessed else 'At the moment every ranking list here is official. '}"
                       "Where a week has no official list, the men's Top 100 is rebuilt from match results: each player's last known points, plus the points won since, minus those that are older than 52 weeks. As on the tour, the best 18 results count, and the Slams and most 1000 events are always among them. "
                       "Whenever a match record states a player's ranking, that place is corrected."),
                html.P(f"We estimated the lists of June 2025 to May 2026 too and compared them with the official ones. {ui.how_sure()} Places 1 to {ESTIMATES['sure']} were right on every list. That is why a ~, which means about, stands before places {ESTIMATES['sure'] + 1} to 50, and later places are shown as a range."),
                html.P(f"On average {ESTIMATES['exact']} of 100 places in the Top 100 were exact, and nearly all others were at most three places off."),
                html.P(f"A second test came when we got the official lists of June to December 2026. The Top 10 was right on all {ESTIMATES['later']} lists, and {ESTIMATES['found']} of 100 places were exact on average. The end of a season is harder, because few matches state a ranking then: in December {ESTIMATES['few']} of 100 were exact."),
                html.P("Women's rankings are never estimated.")),
        section("sources",
                html.P(["Matches, players and rankings to June 2026 come from ", out("Jeff Sackmann / Tennis Abstract", "https://github.com/JeffSackmann"), ", licensed ", out("CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
                        ". They were merged, cleaned and extended with ratings. Results after that come from ", out("TennisMyLife", "https://stats.tennismylife.org"), "."]),
                html.P("Results before 1980 that the archive lacks, 42 weeks of men's rankings, nearly all from 1975 to 1979, the right Top 100 of 9 August 2021 and 12 August 2024, and the birthplaces of players come from earlier versions of this site, which had them from Tennis Abstract and the ATP Tour. A few early Grand Slam finals were added by hand from Wikipedia."),
                html.P(["The official rankings after ", ui.day(ARCHIVE_END), " come from the tours: the men's from the ", out("ATP’s ranking document", "https://www.protennislive.com/posting/ramr/singles_entry_numerical.pdf"), " and its ", out("rankings pages", "https://www.atptour.com/en/rankings/singles"), ", the women's from the ", out("WTA’s site", "https://www.wtatennis.com/rankings/singles"),
                        ". They belong to ATP Tour, Inc. and WTA Tour, Inc. No open licence covers them. This site is not connected with either tour or endorsed by them."]) if max(queries.official_end(t) for t in "MW") > ARCHIVE_END else None,
                html.P(["Nothing here is sold and there are no ads. The site only draws tennis numbers for people who love tennis, and its data is for non-commercial use only. The code is free to use under the ", out("MIT licence", "https://github.com/JerryCG/tennis-vis/blob/main/LICENSE"), "."]),
                html.Details([html.Summary("Open-source parts, fonts and logos"), html.Ul([html.Li(x) for x in (
                    [out("D3", "https://d3js.org"), " (ISC) draws the moving charts, ", out("Plotly", "https://plotly.com/python/"), " (MIT) the others, and ", out("Dash", "https://dash.plotly.com"), " (MIT) runs the pages."],
                    ["The map shapes are from ", out("Natural Earth", "https://www.naturalearthdata.com"), " (public domain), through ", out("world-atlas", "https://github.com/topojson/world-atlas"), " (ISC)."],
                    ["The flags are ", out("circle-flags", "https://github.com/HatScripts/circle-flags"), " (MIT)."],
                    ["The fonts are ", out("Cormorant Garamond", "https://github.com/CatharsisFonts/Cormorant"), ", ", out("Source Sans 3", "https://github.com/adobe-fonts/source-sans"), ", ", out("Archivo", "https://github.com/Omnibus-Type/Archivo"), " and, for the four characters of the name, ", out("Noto Serif SC", "https://github.com/notofonts/noto-cjk"), " (all SIL Open Font License)."],
                    ["The logos of the four Grand Slam tournaments are trademarks of the tournaments. They only show which tournament is meant: this site is not connected with the tournaments or endorsed by them."],
                    [out("The full licence texts", "/assets/LICENCES.txt"), "."])])])),
        section("made",
                html.P("TennisVis is made with heart for tennis lovers by Jerry Cheng. Its moving charts follow those he made with Flourish for the first version, and are now drawn by the site itself."),
                html.P("Special thanks to my best friend Jerry Zhang for suggestions."),
                html.P(["Found a mistake, or have an idea? Write to ", html.A("chengguojerry@gmail.com", href="mailto:chengguojerry@gmail.com"), ", or tell me on ", out("GitHub", "https://github.com/JerryCG/tennis-vis"), ", where the code is too."])),
    ]
    return html.Div([
        ui.heading("About the data", "Where the numbers come from, and how far you can trust them."),
        html.Div([html.Nav([html.A(name, href=f"#{key}") for key, name in SECTIONS.items()], className="about-list", **{"aria-label": "Contents"}), html.Article(text, className="about-text")], className="about"),
    ], className="stack")
