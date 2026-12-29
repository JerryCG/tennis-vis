"""Data for the ranking race: every weekly list with points, small enough to play in the browser."""

import datetime as dt
from collections import Counter, defaultdict
from itertools import groupby

from .. import queries
from ..countries import country_name
from ..feeds import feed, one_of
from . import theme

OWN = {"USA": 1, "ESP": 2, "GER": 3, "FRA": 4, "SUI": 5, "RUS": 7}      # the same colour for men and women, close to the original chart
THAW = {"M": "24 August", "W": "10 August"}


def slots(lands):
    """{country: colour slot}. `lands` holds the countries of each Top 10, best player first.
    The eight countries with the most places get a colour each. The others share those eight, away from their usual neighbours."""
    places, near = Counter(), defaultdict(Counter)
    for row in lands:
        places.update(row)
        for gap, weight in ((1, 3), (2, 1)):
            for a, b in zip(row, row[gap:], strict=False):
                if a != b:
                    near[a][b] += weight
                    near[b][a] += weight
    order = [c for c, _ in sorted(places.items(), key=lambda x: (-x[1], x[0]))]
    own, rest, every = order[:theme.MAX_PLAYERS], order[theme.MAX_PLAYERS:], range(1, theme.MAX_PLAYERS + 1)
    out = {c: OWN[c] for c in own if c in OWN}
    free = iter([s for s in every if s not in out.values()])
    out |= {c: next(free) for c in own if c not in out}
    for _ in range(4):          # the later rounds improve the first choice
        for c in rest:
            clash, used = Counter(), Counter(s for k, s in out.items() if k != c)
            for other, n in near[c].items():
                clash[out.get(other)] += n
            out[c] = min(every, key=lambda s: (clash[s], used[s], s))
    return out


def notes(tour, lists):
    """What the visitor should know about the points, with the weeks in which the chart says it: [from, until, text]."""
    out = [["2020-03-16", f"2020-08-{'23' if tour == 'M' else '09'}", f"Rankings frozen until {THAW[tour]} 2020"],
           ["2009-01-05", "2009-08-31", "Points were about doubled in January 2009"]]
    if tour == "W":
        out += [["1987-01-01", "1996-12-22", "Points were an average per tournament until 1996"],
                ["1996-12-23", "1997-08-31", "Points are a total, no longer an average"],
                ["2006-01-09", "2006-08-31", "Points were cut by a third in January 2006"]]
    for estimated, group in groupby(lists, key=lambda r: r["kind"] != "official"):
        if estimated:
            days = [r["date"] for r in group]
            out.append([days[0], days[-1], "Estimated from match results"])
    return out


@feed("race")
def race(tour="M"):
    """Players once, then each list as [days since the start, [player, points, player, points, ...]]."""
    lists, who = queries.race_weeks(one_of(tour, ("M", "W"), "tour"))
    place = {p: i for i, p in enumerate(who)}
    start = lists[0]["date"]
    lands = [[who[p]["ioc"] for p in r["ids"][:10] if who[p]["ioc"]] for r in lists]
    slot = slots(lands)
    names = {c: country_name(c) for c in {r["ioc"] for r in who.values()} if c}
    return {
        "tour": tour, "start": start, "from": next(((r["date"] - start).days for r in lists if r["date"] >= dt.date(2000, 1, 1)), 0),
        "players": [[r["name"], r["ioc"], p] for p, r in who.items()],
        "lands": {c: [slot.get(c, 1 + sum(map(ord, c)) % theme.MAX_PLAYERS), n] for c, n in sorted(names.items())},
        "lists": [[(r["date"] - start).days, [x for p, n in zip(r["ids"], r["points"], strict=True) for x in (place[p], n)]] for r in lists],
        "notes": notes(tour, lists),
    }
