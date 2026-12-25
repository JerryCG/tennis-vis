"""Data for the line race: titles of chosen players over the years or by age.

Positions on the time axis are years as decimals: calendar years (2009.51) or years since birth (27.92)."""

import datetime as dt

from .. import queries
from ..feeds import feed, one_of
from . import theme

COUNTED = {"slams": ("G",), "big": queries.BIG, "all": None}
LENGTH = {"G": 13, "M": 8, "F": 7, "O": 7}      # days from the first round to the final; other events last a week
ACTIVE = 400                                    # days without a match after which a career counts as over
SURNAMES = ("Sanchez Vicario", "Bautista Agut", "Carreno Busta", "Garcia Lopez", "Ramos Vinolas", "Davidovich Fokina", "O'Hara Wood", "O Hara Wood")


def short_names(names):
    """Last names for narrow screens. An initial is added where two players share one."""
    out = []
    for name in names:
        words = name.split()
        particle = next((i for i, w in enumerate(words[1:], 1) if w.lower() in ("de", "del", "van", "von", "di", "da")), None)
        out.append(next((s for s in SURNAMES if name.endswith(" " + s)), None) or " ".join(words[particle:] if particle else words[-1:]))
    return [f"{n[0]}. {s}" if out.count(s) > 1 and n != s else s for n, s in zip(names, out, strict=True)]


def full_name(name, short):
    """First and last name when the whole name would not fit beside a line."""
    return name if len(name) <= 22 else f"{name.split()[0]} {short}"


@feed("lines")
def lines(tour="", players="", by="year", count="slams"):
    """Men and women together, or only one tour. The place in `players` is the colour, so a place may be empty."""
    one_of(tour, ("", "M", "W")), one_of(by, ("year", "age")), one_of(count, COUNTED)
    chosen = players.split(",")[:theme.MAX_PLAYERS]
    found = queries.players(p for p in chosen if p.startswith(tour))
    today, events, rows, no_birthday, early = dt.date.today(), {}, [], [], []

    def at(day, dob):
        if by == "age":
            return round((day - dob).days / 365.25, 3)
        return round(day.year + (day - dt.date(day.year, 1, 1)).days / 365.25, 3)

    names = [p["name"] for p in found.values()]
    for (pid, p), short in zip(found.items(), short_names(names), strict=True):
        if by == "age" and not p["dob"]:
            no_birthday.append(p["name"])
            continue
        won = [t for t in queries.titles_of(pid) if COUNTED[count] is None or t["tier"] in COUNTED[count]]
        days = [min(today, t["start"] + dt.timedelta(LENGTH.get(t["tier"], 6))) for t in won]
        last = max([p["last_date"] or today, *days[-1:]])
        active = (today - last).days <= ACTIVE
        if count == "big" and p["first_season"] and p["first_season"] < 1990:
            early.append(p["name"])
        rows.append({"id": pid, "name": full_name(p["name"], short), "short": short, "ioc": p["ioc"], "slot": chosen.index(pid) + 1, "active": active,
                     "end": at(today if active else last, p["dob"]), "t": [at(d, p["dob"]) for d in days],
                     "e": [events.setdefault(t["name"], len(events)) for t in won], "y": [t["season"] for t in won]})
    notes = []
    if no_birthday:
        notes.append(f"Not shown, because the date of birth is unknown: {', '.join(no_birthday)}.")
    if none := [r["name"] for r in rows if not r["t"]]:
        notes.append(f"No title yet: {', '.join(none)}.")
    if early:
        notes.append("1000 events are counted from 1990.")
    return {"by": by, "count": count, "events": list(events), "players": rows, "note": " ".join(notes)}
