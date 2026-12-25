"""Data for the Grand Slam network on the home page, drawn by assets/chart-network.js."""

from .. import queries
from ..feeds import feed, one_of

ERAS = {"open": True, "all": False}


def old_champions(tour):
    """The ids of those who won before the Open Era only."""
    everybody, open_era = ({r["player_id"] for r in queries.slam_titles(tour, since)} for since in (False, True))
    return everybody - open_era


@feed("network")
def network(tour="M", era="open"):
    """Every Grand Slam singles title in order of date. Players and beaten finalists are positions in a list, so names travel once."""
    rows = queries.slam_titles(one_of(tour, ("M", "W"), "tour"), ERAS[one_of(era, ERAS, "period")])
    people, rivals, wins = {}, {}, []
    for r in rows:
        who = people.setdefault(r["player_id"], (len(people), [r["player_id"], r["name"], r["ioc"]]))[0]
        beat = rivals.setdefault(r["finalist"], len(rivals)) if r["finalist"] else -1
        month = 0 if r["start"].year < r["season"] else 11 if r["start"].year > r["season"] else r["start"].month - 1
        wins.append([who, queries.SLAMS.index(r["slam"]), r["season"], month, beat, r["final_score"] or ""])
    return {"tour": tour, "era": era, "first": rows[0]["season"], "last": rows[-1]["season"], "people": [p for _, p in people.values()], "rivals": list(rivals), "wins": wins}
