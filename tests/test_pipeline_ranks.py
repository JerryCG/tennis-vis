"""The estimated men's rankings: the rules of the tour, and late 2025 foretold from the list of June 2025."""


import duckdb
import pandas as pd
import pytest

from tennisvis import live
from tennisvis.config import BASE
from tennisvis.pipeline import ranks

JUNE = "2025-06-09"
DAY = ranks._day(["2025-10-20"])[0]
LATER = ranks._day(["2026-01-05"])[0]


def book(*results):
    """A book of one player. results: (kind, points), all of them valid from 2025 into 2026."""
    return ranks.Book(pd.DataFrame([{"player_id": "M1", "event_id": f"M2025-{i}", "kind": k, "p": p, "add": "2025-10-06", "exp": "2026-10-05"}
                                    for i, (k, p) in enumerate(results)]))


def test_only_the_best_results_count():
    small = [("O", 10)] * 30
    assert book(*small).total("M1", DAY) == 190 and book(*small).total("M1", LATER) == 180          # 19 until 2025, 18 since
    assert book(*small, ("F", 700)).total("M1", LATER) == 880                                       # the Tour Finals on top


def test_big_events_take_a_place():
    slams, masters, small = [("G", 10)] * 4, [("M", 10)] * 8, [("O", 100)] * 20
    assert book(*slams, *masters, *small).total("M1", LATER) == 40 + 50 + 900                       # three of the 1000 events are replaced
    assert book(*slams[:3], ("Z", 0), *masters, *small).total("M1", LATER) == 30 + 50 + 900         # a missed Slam cannot be replaced


@pytest.mark.parametrize("tier, won, lost, points", [
    ("G", ["R128", "R64"], ["R32"], 100), ("M", [""], ["R64"], 10), ("250", [""], ["R16"], 0), ("500", ["R32"], ["R16"], 50),
    ("500", ["R32", "R16", "QF", "SF", "F"], [""], 500), ("F", ["RR", "RR", "SF"], ["RR", "F"], 800)])
def test_points_of_a_result(tier, won, lost, points):
    """Whoever loses the first match, also after a bye, gets the points of the first round."""
    assert ranks._worth(tier, won, lost, ranks.POINTS.get(tier, {})) == points


def test_the_size_of_a_challenger_shows_in_the_points_of_its_players():
    place = ["W", "F", "SF", "QF"]
    rows = pd.DataFrame([{"player_id": f"M{i}", "event_id": "M2025-1", "tier": "C", "kind": "O", "got": got, "qualifier": False, "won": "", "p": 0,
                          "add": pd.Timestamp("2025-10-06"), "exp": pd.Timestamp("2026-10-05")} for i, got in enumerate(place)])
    known = pd.DataFrame([{"player_id": f"M{i}", "date": pd.Timestamp(d), "rank": 90, "points": 500 + p}
                          for i, got in enumerate(place) for d, p in (("2025-09-29", 0), ("2025-10-13", ranks.CHALLENGERS[125][got]))])
    b = ranks.Book(rows)
    assert ranks._sizes(b, rows, known) == {"M2025-1": 125} and b.total("M0", DAY) == 125
    assert ranks._sizes(ranks.Book(rows), rows, known[:0]) == {"M2025-1": ranks.USUAL}


def test_a_week_without_a_new_list_belongs_to_the_list_before():
    first, quiet, new = pd.to_datetime(["2025-08-25", "2025-09-01", "2025-09-08"])
    seen = pd.DataFrame([{"player_id": f"M{i}", "date": d, "rank": i + 1 + 5 * (d == new), "points": 900 - i} for i in range(8) for d in (first, quiet, new) if i or d != first])
    mondays = ranks._published(seen)
    moved, without = ranks._on_lists(seen, mondays, pd.Series(pd.to_datetime(["2025-06-02", "2025-06-16"])))
    assert mondays == [first, new] and without == [pd.Timestamp("2025-06-09"), quiet]
    assert set(moved.date) == {first, new} and (moved[moved.date == first].player_id == "M0").sum() == 1


@pytest.fixture(scope="module")
def season():
    """What the archive knows of 2024 to 2026, with the official lists apart."""
    con, s = duckdb.connect(), BASE / "sealed"
    pq = lambda p: f"read_parquet('{p.as_posix()}')"         # noqa: E731
    con.execute(f"create table all_events as select * from {pq(s / 'events.parquet')} where season>=2024 and tour='M' union all by name select * from {pq(BASE / 'recent' / 'events.parquet')} where tour='M'")
    con.execute(f"create table all_apps as select * from {pq(s / 'apps_m.parquet')} where season>=2024 union all by name select * from {pq(BASE / 'recent' / 'apps.parquet')} where player_id like 'M%'")
    con.execute(f"create table all_recent as select * from {pq(s / 'recent.parquet')} where tour='M'")
    con.execute(f"create table lists as select * from {pq(s / 'ranks_m.parquet')} where date>='2024-01-01'")
    con.execute(f"create view ranks as select * from lists where date<='{JUNE}'")
    yield con
    con.close()


def foretell(con, until):
    """Estimate from the list of June 2025 and the results up to a day, then lay the official lists beside it."""
    con.execute(f"create or replace table events as select * from all_events where start<=date '{until}'+6")
    con.execute("create or replace table apps as select * from all_apps semi join events using(event_id)")
    con.execute("create or replace table recent as select * from all_recent semi join events using(event_id)")
    con.register("guess", ranks.estimate(con, since=JUNE))
    got = con.execute("""select g.date::varchar date, g.rank, abs(o.rank-g.rank) off, abs(o.points-g.points) miss from guess g
        left join lists o on o.date=g.date and o.player_id=g.player_id order by 1,2""").df()
    con.unregister("guess")
    return got.fillna(99)


@pytest.mark.parametrize("until", ["2025-12-15", "2026-06-08"])       # as December 2026 looks today, and with later matches known
def test_the_end_of_2025_is_foretold(season, until):
    got = foretell(season, until)
    for day, exact in (("2025-10-13", 95), ("2025-11-10", 88), ("2025-12-15", 88)):
        one = got[got.date == day]
        assert len(one) == 100 and (one.off[:10] == 0).all(), day
        assert (one.off == 0).sum() >= exact and (one.off <= 3).sum() >= 98 and one.miss.mean() < 2, day


def test_without_anything_new_there_is_no_estimate(season):
    season.execute("create or replace table events as select * from all_events where start<='2025-06-01'")
    season.execute("create or replace table apps as select * from all_apps semi join events using(event_id)")
    season.execute("create or replace table recent as select * from all_recent semi join events using(event_id)")
    assert ranks.estimate(season, since=JUNE) is None


def test_the_second_week_of_a_slam_has_no_list_of_its_own(season):
    """The official list of 19 January 2026 was good for two weeks."""
    con = season.cursor()
    for table in ("recent", "events", "apps"):
        con.execute(f"create or replace temp view {table} as select * from all_{table} where start<='2026-01-27'")
    con.execute("create or replace temp view ranks as select * from lists where date<='2026-01-19'")
    assert ranks.estimate(con, since="2026-01-19") is None


def test_a_rank_of_somebody_else_is_ignored(season):
    """The match file gives the No. 3 of the US Open 1,680 points, as it did with the No. 4 at Wimbledon in 2026."""
    con = season.cursor()
    con.execute(f"""create or replace temp view events as select * from all_events where start<='2025-10-27'; create or replace temp view apps as select * from all_apps semi join events using(event_id);
        create or replace temp table recent as from all_recent semi join events using(event_id); create or replace temp view ranks as select * from lists where date<='{JUNE}'""")
    pid = con.execute("select player_id from lists where date='2025-08-25' and rank=3").fetchone()[0]
    for w in ("winner", "loser"):
        con.execute(f"update recent set {w}_rank=29, {w}_points=1680 where {w}_id=? and event_id=(select event_id from events where name='US Open' and tier='G' and start>'2025-08-01')", [pid])
    got = {(str(d), r) for d, r in con.execute("select date, rank from g where player_id=?", [pid]).fetchall()} if con.register("g", ranks.estimate(con, since=JUNE)) else set()
    assert ("2025-08-25", 3) in got and not any(r > 10 for _, r in got)


def test_estimated_places_are_marked():
    """In the data that is served, no man of the estimated Top 100 is called official."""
    store = live.open_store()
    guess = {r["player_id"]: r for r in store.rows("select * from estimates where date=(select max(date) from estimates) and date>(select max(date) from top where tour='M')")}
    top = store.rows("select player_id, rank_now, rank_kind from players where tour='M' and rank_now<=100")
    assert all((r["rank_kind"], r["rank_now"]) == ((guess[r["player_id"]]["kind"], guess[r["player_id"]]["rank"]) if guess else ("official", r["rank_now"])) for r in top)
    assert not guess or len(top) == len(guess) == 100
    assert not store.rows("select date from estimates where date<=date '2026-06-08' or date in (select date from top where tour='M')")      # an official list always wins
