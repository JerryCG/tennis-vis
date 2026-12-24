"""Weekly rankings.

official()  the published lists: from the archive, plus men's weeks only the old scrape has
estimate()  men's top 100 after the last published list we hold, rebuilt from match results.
            These are estimates and are stored apart from the official lists.
"""

import numpy as np
import pandas as pd
import pyarrow as pa

from ..config import RAW_ARCHIVE, ROOT
from .archive import fix_ids
from .common import MAPS, read

LEGACY = ROOT / "archive" / "legacy-rankings.parquet"


def official(con, tour):
    """Create ranks_{tour}: tour, player_id, date, rank, points (null when not published)."""
    d = RAW_ARCHIVE / ("atp" if tour == "M" else "wta")
    files = sorted(d.glob("*_rankings_*.csv"))
    con.execute(f"""create or replace temp table rk as select distinct '{tour}' tour, player player_id, ymd(ranking_date) date,
        num(rank) rank, nullif(num(points),0) points from {read(files)} where num(rank)>0 and player is not null""")
    if tour == "M":
        con.execute("delete from rk where date is null or date='1984-11-12'")       # a copy of the week before
        # 42 weeks exist only in the old scrape (22 of them in 1976).
        con.execute(f"""insert into rk select 'M', n.player_id, o.date::date, num(o.rank), nullif(num(replace(o.points,',','')),0)
            from read_parquet('{LEGACY.as_posix()}') o join {read(MAPS / 'official_names.csv')} n on n.player=o.player
            where not exists (select 1 from (select distinct date from rk) x where abs(x.date-o.date::date)<=6)""")
    else:   # before 1987 the lists are fragments; the January 1st lists repeat the week before
        con.execute("""delete from rk where date is null or date<'1987-01-05' or (month(date)=1 and day(date)=1 and dayofweek(date)<>1)""")
    con.execute("delete from rk where date in (select date from rk group by 1 having count(*) filter(rank<=100)<50)")
    fix_ids(con, "rk", "date")
    con.execute(f"""create or replace table ranks_{tour} as select tour, player_id, date, rank::int2 rank, points::int4 points from rk
        where player_id not like '_N%' qualify row_number() over(partition by date, player_id order by rank, points desc)=1""")


# Ranking points by the round a player lost in ("W" = won the title).
POINTS = {
    "G": {"W": 2000, "F": 1300, "SF": 800, "QF": 400, "R16": 200, "R32": 100, "R64": 50, "R128": 10},
    "M": {"W": 1000, "F": 650, "SF": 400, "QF": 200, "R16": 100, "R32": 50, "R64": 30, "R128": 10},
    "500": {"W": 500, "F": 330, "SF": 200, "QF": 100, "R16": 50},
    "250": {"W": 250, "F": 165, "SF": 100, "QF": 50, "R16": 25},
    "C": {"W": 100, "F": 50, "SF": 25, "QF": 14, "R16": 7},
}
QUALIFIED = {"G": 30, "M": 20, "500": 25, "250": 13}
ROUNDS = ["R128", "R64", "R32", "R16", "QF", "SF", "F"]
YEAR = pd.Timedelta(days=364)
# The two weeks of Canada and Cincinnati 2025 were counted on these Mondays.
COUNTED = {"M2025-421": "2025-08-04", "M2025-422": "2025-08-18"}


def _earned(tier, players, won, lost):
    """Points one player earned at one event. won/lost: rounds they won or lost."""
    if tier == "F":
        return 200 * won.count("RR") + 400 * ("SF" in won) + 500 * ("F" in won)
    if tier not in POINTS:
        return 0
    if "F" in won:
        return POINTS[tier]["W"]
    out = [r for r in ROUNDS if r in lost]
    if not out:
        return 0
    if tier == "M" and players <= 64 and out[-1] == "R64":      # first round of the smaller draws
        return 10
    return POINTS[tier].get(out[-1], 0)


def _ledger(con, since):
    """Every points gain and the day it expires, plus each sighting of a player's official rank."""
    con.execute("""create or replace temp table ref as
        select event_id, tier, date_trunc('week', start + case when tier='D' or name='Laver Cup' then 0 else 3 end)::date ref, start from events where tier<>'Q' and tour='M'
        union all select q.event_id, 'Q'||coalesce(m.tier,''), coalesce(date_trunc('week', m.start+3), date_trunc('week', q.start+2))::date, q.start
          from events q left join events m on m.event_id=left(q.event_id,length(q.event_id)-1) where q.tier='Q' and q.tour='M'""")
    rows = con.execute(f"""select a.player_id, a.event_id, r.tier, r.ref, count(*) n, coalesce(string_agg(a.round,',') filter(a.won),'') won, coalesce(string_agg(a.round,',') filter(not a.won),'') lost,
            any_value(e.players) players, any_value(e.last) last_day
        from apps a join ref r using(event_id) join (select event_id, count(distinct player_id) players, max(played) last from apps group by 1) e using(event_id)
        where a.start>=date '{since}'-400 and r.tier in ('G','M','500','250','C','F','QG','QM','Q500','Q250') and a.status<>'W/O' or a.won and r.tier='F' and a.start>=date '{since}'-400
        group by 1,2,3,4""").df()
    rows["ref"] = pd.to_datetime(rows.ref)
    rows["last_day"] = pd.to_datetime(rows.last_day)
    won, lost = [x.split(",") for x in rows.won], [x.split(",") for x in rows.lost]
    final_q = {"QG": "Q3"}
    rows["p"] = [QUALIFIED[t[1:]] * (final_q.get(t, "Q2") in w) if t[0] == "Q" else _earned(t, n, w, x)
                 for t, n, w, x in zip(rows.tier, rows.players, won, lost, strict=True)]
    long = rows.tier.eq("G") | (rows.tier.eq("M") & (rows.players > 64))
    rows["add"] = rows.ref + pd.to_timedelta(np.where(long, 14, 7), unit="D")
    rows.loc[rows.tier.eq("QG"), "add"] += pd.Timedelta(days=7)
    # With real match days, points count from the Monday of the final's week, or the Monday after a weekend final.
    dated = rows.last_day.notna() & (rows.last_day > rows.ref) & ~rows.tier.str.startswith("Q")
    monday = rows.last_day - pd.to_timedelta(rows.last_day.dt.dayofweek, unit="D")
    rows.loc[dated, "add"] = np.where(rows.last_day[dated].dt.dayofweek < 5, monday[dated], monday[dated] + pd.Timedelta(days=7))
    for event, day in COUNTED.items():
        rows.loc[rows.event_id == event, "add"] = pd.Timestamp(day)
    finals = sorted(rows[rows.tier == "F"].ref.unique())
    ends = {f: n for f, n in zip(finals, finals[1:], strict=False)}
    rows["exp"] = [ends.get(r, a + YEAR) if t == "F" else a + YEAR for a, r, t in zip(rows["add"], rows.ref, rows.tier, strict=True)]
    # A player's rank and points as printed on their matches. At the tour finals only the first
    # match counts, because later rows carry points won during the event.
    seen = con.execute(f"""with w as (
            select event_id, match_num, winner_id player_id, winner_rank rank, winner_points points from recent where tour='M'
            union all select event_id, match_num, loser_id, loser_rank, loser_points from recent where tour='M'),
          n as (select r.ref date, w.player_id, w.rank, w.points, count(*) n from w join ref r using(event_id)
            where r.start>date '{since}' and r.ref>date '{since}' and w.rank is not null and w.points is not null
              and (r.tier<>'F' or (w.player_id,w.event_id,w.match_num) in (select player_id,event_id,min(match_num) from w group by 1,2))
            group by all)
        select date, player_id, rank, points from n qualify row_number() over(partition by date,player_id order by n desc, rank)=1""").df()
    seen["date"] = pd.to_datetime(seen.date)
    return rows[rows.p > 0], seen


def _published(seen):
    """Mondays with a new list. If nearly everyone seen keeps rank and points exactly, no list came out."""
    days = sorted(seen.date.unique())
    out = days[:1]
    for a, b in zip(days, days[1:], strict=False):
        m = seen[seen.date == a].merge(seen[seen.date == b], on="player_id")
        if len(m) < 5 or ((m.rank_x == m.rank_y) & (m.points_x == m.points_y)).mean() < 0.95:
            out.append(b)
    return out


def estimate(con, top=100, since=None):
    """Rebuild men's lists after the last official one. Returns an Arrow table or None.

    `since` pretends an earlier list was the last one, which is how the tests measure accuracy.

    A player's points are the last official figure seen, plus points earned since, minus points that
    expired. A player who appeared in a tournament that week has the exact rank printed in the match
    file ("observed"); everyone else fills the gaps in order of points ("estimated").
    """
    last = since or con.execute("select max(date) from ranks where tour='M'").fetchone()[0]
    gains, seen = _ledger(con, last)
    if seen.empty:
        return None
    seed = con.execute("select date, player_id, rank, points from ranks where tour='M' and date=? and rank<=400", [last]).df()
    seed["date"] = pd.to_datetime(seed.date)
    strong = pd.concat([seed, seen]).groupby("player_id").points.max()
    strong = set(strong[strong >= 300].index)
    seen, seed = seen[seen.player_id.isin(strong)], seed[seed.player_id.isin(strong)]
    book = {k: (g["add"].values.astype("M8[ns]"), g.p.values, g["exp"].values.astype("M8[ns]")) for k, g in gains.groupby("player_id")}

    def change(player, start, end):
        if player not in book:
            return 0
        add, p, exp = book[player]
        s, e = np.datetime64(start, "ns"), np.datetime64(end, "ns")
        return p[(add > s) & (add <= e)].sum() - p[(exp > s) & (exp <= e)].sum()

    sights = pd.concat([seed, seen]).sort_values("date")
    out = []
    for day in _published(seen):
        before = sights[sights.date <= day].groupby("player_id").tail(1).set_index("player_id")
        after = sights[sights.date > day].groupby("player_id").head(1).set_index("player_id")
        fixed, loose = {}, []
        for pid in before.index.union(after.index):
            b = before.loc[pid] if pid in before.index else None
            a = after.loc[pid] if pid in after.index else None
            if b is not None and b.date == day:
                if b["rank"] not in fixed:
                    fixed[int(b["rank"])] = (pid, float(b.points))
                    continue
                loose.append((float(b.points), int(b["rank"]), pid))
                continue
            closer = a is None or (b is not None and (day - b.date) <= (a.date - day))
            pts = b.points + change(pid, b.date, day) if closer else a.points - change(pid, day, a.date)
            loose.append((max(float(pts), 0.0), int((b if b is not None else a)["rank"]), pid))
        loose = iter(sorted(loose, key=lambda x: (-x[0], x[1])))
        ceiling = float("inf")
        for rank in range(1, top + 1):
            if rank in fixed:
                pid, pts = fixed[rank]
                kind = "observed"
            else:
                pts, _, pid = next(loose, (None, None, None))
                kind = "estimated"
                if pid is None:
                    continue
                pts = min(pts, ceiling)         # estimated points never exceed the player above
            ceiling = pts
            out.append(("M", pid, pd.Timestamp(day).date(), rank, round(pts), kind))
    cols = list(zip(*out, strict=True))
    return pa.table({"tour": cols[0], "player_id": cols[1], "date": pa.array(cols[2], pa.date32()), "rank": pa.array(cols[3], pa.int16()),
                     "points": pa.array(cols[4], pa.int32()), "kind": cols[5]})

