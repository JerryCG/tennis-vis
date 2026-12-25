"""Who is who: names in the old scrape, and matches filed under somebody else."""

import csv
import datetime as dt

from tennisvis.pipeline import common
from tennisvis.pipeline.legacy import _assign


def days(*texts, seen=()):
    return {dt.date.fromisoformat(t): set(seen) for t in texts}


def ids(pool, matches):
    return {str(d): pid for d, pid in _assign(pool, matches).items()}


def test_a_career_is_not_cut_15_years_before_the_archive():
    """Anita Kanter played from 1949. The archive has one match of hers, in May 1968."""
    pool = {"W225712": (None, dt.date(1968, 5, 6), dt.date(1968, 5, 6), 1)}
    assert set(ids(pool, days("1949-07-11", "1951-06-01", "1953-03-09", "1953-05-11", "1955-08-01")).values()) == {"W225712"}


def test_a_long_break_needs_a_trace():
    """Totta Zehden played in Hamburg before and after the war. The Joan Johnson of 1924 is somebody else."""
    pool = {"W1": (None, dt.date(1968, 1, 8), dt.date(1970, 1, 7), 20)}
    after = days("1948-08-03", "1953-06-29", "1957-08-03", seen=["Hamburg"])
    assert set(ids(pool, after | days("1934-03-07", "1938-09-08", seen=["Hamburg"])).values()) == {"W1"}
    got = ids(pool, after | days("1938-09-08", seen=["Little Rock"]) | days("1924-07-06", seen=["Hamburg"]))
    assert got["1938-09-08"] is None and got["1924-07-06"] is None and got["1948-08-03"] == "W1"


def test_a_birth_date_still_decides():
    pool = {"W1": (dt.date(1945, 1, 1), dt.date(1968, 1, 8), dt.date(1970, 1, 7), 20)}
    got = ids(pool, days("1953-06-01", "1957-06-01"))
    assert got == {"1953-06-01": None, "1957-06-01": "W1"}


def test_of_two_namesakes_the_one_who_was_playing_gets_the_match():
    """The British Jean Wilson of 1968 played on from 1958. The other was born in 1912."""
    pool = {"W224060": (None, dt.date(1968, 4, 1), dt.date(1968, 10, 14), 3), "W240406": (dt.date(1912, 1, 11), None, None, 0)}
    got = ids(pool, days("1935-06-01", "1958-03-31", "1961-06-01", "1963-04-01", "1964-04-15"))
    assert got == {"1935-06-01": "W240406", "1958-03-31": "W224060", "1961-06-01": "W224060", "1963-04-01": "W224060", "1964-04-15": "W224060"}


def test_steffi_graf_is_one_person():
    """Matches before the 13th birthday go to an unknown namesake, unless the map says that they are the player's own."""
    with open(common.MAPS / "player_moves.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    own = {r["player_id"]: r["before_date"] for r in rows if r["tour"] == "W" and r["player_id"] == r["new_id"]}
    assert own["200414"] == "1982-06-14" and len(own) == 10
    assert all(r["why"] and r["new_id"] and None not in r for r in rows)
