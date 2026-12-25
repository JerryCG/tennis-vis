"""The pages of the site in their three groups. The menu, the line above every title and the finder all follow this list.
The last text of a page holds words that also find it."""

GROUPS = [
    ("Rankings", [
        ("Latest", "/latest", "The Top 10, new champions and upsets", "news now today this week champions upsets surprises"),
        ("Dynamics", "/dynamics", "The ranking race and career lines", "ranking race top 100 weeks at no. 1 number one history careers"),
        ("GeoTennis", "/geotennis", "Where the Top 100 come from", "map country countries birthplace world"),
        ("Elo", "/elo", "A rating after every match", "rating strength peak surface best ever"),
    ]),
    ("Players", [
        ("All Players", "/players", "Find anyone since 1877", "search list country active profile"),
        ("Head to Head", "/h2h", "Every meeting of two players", "h2h rivalry versus who would win today"),
        ("Stats Visualization", "/stats", "Compare up to eight players", "compare aces serve return points percentage"),
        ("DSTennis", "/ds", "What goes with winning", "data science regression factors height serve"),
    ]),
    ("Records", [
        ("Leaderboard", "/leaderboard", "The leaders for any years and surface", "most titles grand slams aces wins leaders goat"),
        ("Tournaments", "/tournaments", "Every draw and its champion", "draw champions grand slam masters olympics finals results"),
        ("Records Search", "/records", "Every match of a player, filtered", "streak streaks matches longest winning filter"),
    ]),
]
ABOUT = ("About the data", "/about", "Sources, dates and limits", "sources licence github new updated contact")


def siblings(path):
    """The group of a page and the pages in it. Nothing for a page outside the three groups."""
    return next(((name, pages) for name, pages in GROUPS if any(page[1] == path for page in pages)), (None, []))
