"""The pages of the site in their three groups. The menu, the line above every title and the finder all follow this list."""

GROUPS = [
    ("Rankings", [
        ("Latest", "/latest", "The Top 10, new champions and upsets"),
        ("Dynamics", "/dynamics", "The ranking race and career lines"),
        ("GeoTennis", "/geotennis", "Where the Top 100 come from"),
        ("Elo", "/elo", "A rating after every match"),
    ]),
    ("Players", [
        ("Players", "/players", "Find anyone since 1877"),
        ("Head to Head", "/h2h", "Every meeting of two players"),
        ("Stats Visualization", "/stats", "Compare up to eight players"),
        ("DSTennis", "/ds", "What goes with winning"),
    ]),
    ("Records", [
        ("Leaderboard", "/leaderboard", "The leaders for any years and surface"),
        ("Tournaments", "/tournaments", "Every draw and its champion"),
        ("Records Search", "/records", "Every match of a player, filtered"),
    ]),
]
ABOUT = ("About the data", "/about", "Sources, dates and limits")


def siblings(path):
    """The group of a page and the pages in it. Nothing for a page outside the three groups."""
    return next(((name, pages) for name, pages in GROUPS if any(href == path for _, href, _ in pages)), (None, []))
