"""Weekly rankings.

official()  the published lists: from the archive, plus men's weeks only the old scrape has. Later ones come from the tours, see official.py
estimate()  men's top 100 after a published list, rebuilt from match results.
fill()      these estimates for all weeks whose published list we do not hold. They are stored apart from the official lists.

How the tour counts (checked against the official lists of 2023 to 2026, not only read in its rules):
- A result counts for 52 weeks. The points of the Tour Finals end after the last regular tournament of the next season.
- 18 results count (19 before 29 December 2025), and the Tour Finals come on top. The four Slams and eight of the
  nine 1000 events (not Monte Carlo) take a place even with few points, but up to three of those 1000 events
  can be replaced by better results elsewhere.
- A player whose rank gave a place at one of these events and who did not play there gets a 0 that also takes a place.
- Whoever loses the first match gets the points of the first round, also after a bye.
- No list comes out in the second week of a Slam or of a long 1000 event. Results of the week before enter with the next
  list, and what match files print in such a week is the list before.
"""

from bisect import bisect_left, bisect_right
from operator import itemgetter

import numpy as np
import pandas as pd
import pyarrow as pa

from ..config import ARCHIVE_END, OFFICIAL, PUBLISHED, RAW_ARCHIVE, ROOT
from .archive import fix_ids
from .common import MAPS, read

LEGACY = ROOT / "archive" / "legacy-rankings.parquet"
GUESSES = pa.schema([("tour", pa.string()), ("player_id", pa.string()), ("date", pa.date32()), ("rank", pa.int16()), ("points", pa.int32()), ("kind", pa.string())])


WRONG_WEEKS = ("2021-08-09", "2024-08-12")      # the archive's lists were made before the last results counted. The old scrape has the right Top 100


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
        for week in WRONG_WEEKS:
            con.execute(f"""create or replace temp table right_list as select distinct n.player_id, num(o.rank) rank, nullif(num(replace(o.points,',','')),0) points
                from read_parquet('{LEGACY.as_posix()}') o join {read(MAPS / 'official_names.csv')} n on n.player=o.player where o.date::date='{week}' and num(o.rank)<=100""")
            # Who was wrongly in the Top 100 gets one of the places that the others leave free further down.
            con.execute(f"""create or replace temp table free as with old as (select * from rk where date='{week}'),
                  out as (select player_id, row_number() over(order by rank) n from old where rank<=100 and player_id not in (select player_id from right_list)),
                  room as (select rank, row_number() over(order by rank) n from old where rank>100 and player_id in (select player_id from right_list))
                select player_id, room.rank from out join room using(n)""")
            con.execute(f"update rk set rank=f.rank from free f where rk.date='{week}' and f.player_id=rk.player_id")
            con.execute(f"update rk set rank=r.rank, points=r.points from right_list r where rk.date='{week}' and r.player_id=rk.player_id")
    else:   # before 1987 the lists are fragments; the January 1st lists repeat the week before
        con.execute("""delete from rk where date is null or date<'1987-01-05' or (month(date)=1 and day(date)=1 and dayofweek(date)<>1)""")
    con.execute("delete from rk where date in (select date from rk group by 1 having count(*) filter(rank<=100)<50)")
    fix_ids(con, "rk", "date")
    con.execute(f"""create or replace table ranks_{tour} as select tour, player_id, date, rank::int2 rank, points::int4 points from rk
        where player_id not like '_N%' qualify row_number() over(partition by date, player_id order by rank, points desc)=1""")


# Ranking points since 2024 by the round a player lost in ("W" = won the title).
POINTS = {
    "G": {"W": 2000, "F": 1300, "SF": 800, "QF": 400, "R16": 200, "R32": 100, "R64": 50, "R128": 10},
    "M": {"W": 1000, "F": 650, "SF": 400, "QF": 200, "R16": 100, "R32": 50, "R64": 30, "R128": 10},
    "500": {"W": 500, "F": 330, "SF": 200, "QF": 100, "R16": 50, "R32": 25},
    "250": {"W": 250, "F": 165, "SF": 100, "QF": 50, "R16": 25, "R32": 13},
    "I25": {"W": 25, "F": 16, "SF": 8, "QF": 3, "R16": 1},
    "I15": {"W": 15, "F": 8, "SF": 4, "QF": 2, "R16": 1},
}
# Challengers come in five sizes ("Q" = came through qualifying). No source gives the size, see _sizes().
CHALLENGERS = {
    50: {"W": 50, "F": 25, "SF": 14, "QF": 8, "R16": 4, "Q": 3},
    75: {"W": 75, "F": 44, "SF": 22, "QF": 12, "R16": 6, "Q": 4},
    100: {"W": 100, "F": 50, "SF": 25, "QF": 14, "R16": 7, "Q": 4},
    125: {"W": 125, "F": 64, "SF": 35, "QF": 16, "R16": 8, "Q": 5},
    175: {"W": 175, "F": 90, "SF": 50, "QF": 25, "R16": 13, "Q": 6},
}
USUAL = 75
# Qualifying: points for coming through, for losing in the last round, and in the round before.
# SMALL: 1000 events with 56 players, 500 and 250 events with 48.
QUALIFYING = {"G": (30, 16, 8), "M": (20, 10, 0), "500": (25, 13, 0), "250": (13, 7, 0)}
SMALL = {"M": (30, 16, 0), "500": (16, 8, 0), "250": (8, 4, 0)}
PLACES = {"G": 104, "M": 79, "small M": 45}          # places in the draw that go by rank
ROUNDS = ["R128", "R64", "R32", "R16", "QF", "SF", "F"]
YEAR = 364
DEPTH = 600                                          # so far down the official lists we look
REPLACED = 3                                         # so many 1000 events can be replaced
DOUBT = 200                                          # a printed rank whose points differ by more from what the results explain is somebody else's: in the archive never more than 140 since June 2025, but 400 when Sinner lost those of Indian Wells 2024
NO_LIST = [pd.Timestamp("2026-08-17")]               # the ATP published none on this Monday, though matches of that week state other ranks
DAY = itemgetter(0)                                  # lists that begin with a day are kept in order of it, and searched with bisect
# The two weeks of Canada and Cincinnati 2025 were counted on these Mondays.
COUNTED = {"M2025-421": "2025-08-04", "M2025-422": "2025-08-18"}


def newer(con):
    """Create `newer`, the lists of the tours after the archive: those that are committed, and those that GitHub has published since. A committed list counts
    as it is there. A player who had two profiles gets the one that stayed: a list can be older than the row in player_alias.csv."""
    lists = " union all ".join(["select null::varchar tour, null::varchar player_id, null::date date, null::int2 rank, null::int points, 0 source where false",
                                *(f"select tour, player_id, date, rank, points, {n} from read_parquet('{f.as_posix()}')" for n, f in enumerate((OFFICIAL, PUBLISHED)) if f.exists())])
    con.execute(f"""create or replace table newer as select l.tour, coalesce(a.tour||a.canonical_id, l.player_id) player_id, date, rank, points
        from ({lists}) l left join player_alias a on l.player_id=a.tour||a.alias_id qualify source=min(source) over(partition by l.tour, date)""")


def _day(dates):
    """Dates as plain day numbers, which are quick to compare."""
    return pd.to_datetime(dates).values.astype("M8[D]").astype(int).tolist()


NEW_YEAR_2026 = _day(["2025-12-29"])[0]


def counted(day):
    """How many results count on a list."""
    return 18 if day >= NEW_YEAR_2026 else 19


def _worth(tier, won, lost, table):
    """Points of one main draw. won/lost: rounds the player won or lost."""
    if tier == "F":
        return 200 * won.count("RR") + 400 * ("SF" in won) + 500 * ("F" in won)
    if "F" in won:
        return table["W"]
    out = [r for r in ROUNDS if r in lost]
    if not out:
        return 0
    if not any(r in won for r in ROUNDS):
        return 10 if tier in ("G", "M") else 0
    return table.get(out[-1], 0)


def _results(con, since, quiet=()):
    """One row per player and event since a year before `since`: the points, how they count, and the Mondays when they came and went.
    quiet: Mondays without a new list.

    kind: G Slam, M 1000 event that takes a place, F Tour Finals, O any other result. `got` is the round reached at a Challenger.
    """
    rows = con.execute(f"""with e as (select event_id, tier, name, draw_size, left(full_name,3) grade, date_trunc('week',start+3)::date ref from events
              where tour='M' and (tier in ('G','M','500','250','C','I','F') or name='United Cup')),
            known as (select player_id from ranks where tour='M' and date>=date '{since}'-400 and rank<={DEPTH}
              union select winner_id from recent where winner_points>0 union select loser_id from recent where loser_points>0),
            x as (select a.player_id, case when q.tier='Q' then left(a.event_id,length(a.event_id)-1) else a.event_id end event_id, a.round, a.won, a.entry
              from apps a join events q using(event_id) where q.tour='M' and a.start>=date '{since}'-400 and a.player_id in (select player_id from known)),
            o as (select event_id, max(played) last_day from apps group by 1 having bool_or(round='F'))
        select x.player_id, x.event_id, any_value(e.tier) tier, any_value(e.name) as name, any_value(e.grade) grade, any_value(e.draw_size) draw,
          any_value(e.ref) ref, any_value(o.last_day) last_day, coalesce(string_agg(x.round,',') filter(x.won),'') won,
          coalesce(string_agg(x.round,',') filter(not x.won),'') lost, coalesce(bool_or(x.entry='Q'),false) qualifier
        from x join e using(event_id) left join o using(event_id) group by 1,2 order by 1,2""").df()        # in order of time, because _sizes() fills in one United Cup after the other
    rows["ref"], rows["last_day"] = pd.to_datetime(rows.ref), pd.to_datetime(rows.last_day)
    kind, points, got = [], [], []
    for r in rows.itertuples():
        won, lost = r.won.split(","), r.lost.split(",")
        main = any(x in ROUNDS or x == "RR" for x in won + lost)
        kind.append(r.tier if main and r.tier in ("G", "M", "F") and r.name != "Monte Carlo Masters" else "O")
        table = CHALLENGERS[USUAL] if r.tier == "C" else POINTS.get(f"I{r.grade[1:]}" if r.tier == "I" else r.tier, {})
        p = _worth(r.tier, won, lost, table) if main and r.tier != "D" else 0
        if r.tier in QUALIFYING:
            small = r.tier != "G" and r.draw in (56 if r.tier == "M" else 48, 64)
            through, last, before = (SMALL if small else QUALIFYING)[r.tier]
            final = "Q3" if r.tier == "G" else "Q2"
            p += through if r.qualifier or final in won else last if final in lost else before if r.tier == "G" and "Q2" in lost else 0
        points.append(p)
        got.append("W" if "F" in won else next((x for x in reversed(ROUNDS) if x in lost and any(y in won for y in ROUNDS)), ""))
    rows["kind"], rows["p"], rows["got"] = kind, points, got
    # Points count from the Monday after the event. ITF points come a week later.
    long = rows.tier.isin(["G", "I"]) | rows.tier.eq("M") & (rows.draw.fillna(96) > 64)
    rows["add"] = rows.ref + pd.to_timedelta(np.where(long, 14, 7), unit="D")
    # With real match days, they count from the Monday of the final's week, or the Monday after a weekend final.
    dated = rows.last_day.notna() & (rows.last_day > rows.ref)
    monday = rows.last_day - pd.to_timedelta(rows.last_day.dt.day_of_week, unit="D")
    rows.loc[dated, "add"] = np.where(rows.last_day[dated].dt.day_of_week < 5, monday[dated], monday[dated] + pd.Timedelta(days=7))
    for event, day in COUNTED.items():
        rows.loc[rows.event_id == event, "add"] = pd.Timestamp(day)
    while (wait := rows["add"].isin(quiet)).any():
        rows.loc[wait, "add"] += pd.Timedelta(days=7)
    rows["exp"] = rows["add"] + pd.Timedelta(days=YEAR)
    # The Tour Finals: until the Monday after the last regular tournament of the next season, when the new Finals begin.
    regular = rows[rows.tier.isin(["G", "M", "500", "250"])]["add"]
    finals = rows[rows.tier == "F"].drop_duplicates("event_id").sort_values("ref")
    for event, came, following in zip(finals.event_id, finals["add"], [*finals.ref[1:], pd.Timestamp.max], strict=True):
        last = regular[regular.between(came + pd.Timedelta(days=YEAR - 14), min(following, came + pd.Timedelta(days=YEAR + 14)))]
        if len(last):
            rows.loc[rows.event_id == event, "exp"] = last.max()
    return rows


def _missed(rows, known):
    """The Slams and 1000 events that players missed although their rank a month before gave them a place: 0 points that count (kind Z)."""
    big = rows[rows.tier.isin(["G", "M"]) & (rows.name != "Monte Carlo Masters")].drop_duplicates("event_id")
    here = rows[rows.kind.isin(["G", "M"])]
    played = set(zip(here.player_id, here.event_id, strict=True))
    known, out = known.sort_values("date"), []
    for e in big.itertuples():
        rank = known[known.date <= e.ref - pd.Timedelta(days=28)].groupby("player_id")["rank"].last()
        places = PLACES["small M" if e.tier == "M" and (e.draw or 96) <= 64 else e.tier]
        out += [(p, e.event_id, "Z", 0, e.add, e.exp) for p in rank[rank <= places].index if (p, e.event_id) not in played]
    return pd.DataFrame(out, columns=["player_id", "event_id", "kind", "p", "add", "exp"])


class Book:
    """What every player earned, and what it adds up to on a given Monday."""

    def __init__(self, rows):
        self.of = {}
        for player, *line in zip(rows.player_id, _day(rows["add"]), _day(rows["exp"]), rows.kind, rows.p, rows.event_id, strict=True):
            self.of.setdefault(player, []).append(line)
        for own in self.of.values():
            own.sort(key=DAY)
        self.longest = max((exp - add for own in self.of.values() for add, exp, *_ in own), default=0)

    def now(self, player, day):
        out, own = {k: [] for k in "GMFOZ"}, self.of.get(player, [])
        for _, exp, kind, p, _ in own[bisect_right(own, day - self.longest, key=DAY):bisect_right(own, day, key=DAY)]:
            if day < exp:
                out[kind].append(p)
        return out

    def total(self, player, day):
        """The sum of the results that count, see the top of this file."""
        r = self.now(player, day)
        big, rest = sorted(r["M"], reverse=True), sorted(r["O"], reverse=True)
        room = counted(day) - len(r["G"]) - len(r["Z"])
        return sum(r["G"]) + sum(r["F"]) + max(sum(big[:n]) + sum(rest[:max(room - n, 0)]) for n in range(max(len(big) - REPLACED, 0), len(big) + 1))

    def tie(self, player, day):
        """Between equal points, the one with more from Slams, 1000 events and the Tour Finals stands higher."""
        r = self.now(player, day)
        return sum(r["G"]) + sum(r["M"]) + sum(r["F"])


def _sizes(book, rows, known):
    """Fill in the points that no source gives, from the points that players had before and after.

    A Challenger gets the size that explains most of its players exactly. The United Cup, which pays by
    round and by the opponent's rank, gets what is left over after everything else.
    """
    track = {}
    for player, day, points in zip(known.player_id, _day(known.date), known.points, strict=True):
        track.setdefault(player, {})[day] = points
    track = {player: sorted(t.items()) for player, t in track.items()}

    def around(player, day):
        """The last known points before a day and the first since: (day before, day after, change). None if they are far apart."""
        t = track.get(player, [])
        i = bisect_left(t, day, key=DAY)
        return (t[i - 1][0], t[i][0], t[i][1] - t[i - 1][1]) if 0 < i < len(t) and t[i][0] - t[i - 1][0] <= 70 else None

    def fill(crowd, size):
        for _, got, qualifier, line in crowd:
            line[3] = CHALLENGERS[size].get(got, 0) + CHALLENGERS[size]["Q"] * qualifier

    lines = {(player, line[4]): line for player, own in book.of.items() for line in own}
    events = {}
    for r in rows[(rows.tier == "C") & ((rows.got != "") | rows.qualifier)].itertuples():
        line = lines[r.player_id, r.event_id]
        events.setdefault((line[0], r.event_id), []).append((r.player_id, r.got, r.qualifier, line))
    size = {}
    for _ in range(2):          # twice, because a player's other Challengers matter too
        for (day, event), crowd in sorted(events.items(), key=lambda x: x[0]):
            year, _, number = event[1:].partition("-")
            guess = size.get(event) or size.get(f"M{int(year) - 1}-{number}") or USUAL
            deep = [(player, around(player, day)) for player, got, *_ in crowd if got not in ("", "R16")]
            deep = [(player, a[1], a[2] + book.total(player, a[0])) for player, a in deep if a]
            score = {}
            for s in CHALLENGERS if deep else ():
                fill(crowd, s)
                off = [abs(book.total(player, after) - points) for player, after, points in deep]
                score[s] = sum(o == 0 for o in off), -sum(min(o, 50) for o in off), s == guess
            size[event] = max(score, key=score.get) if score else guess
            fill(crowd, size[event])
    for r in rows[(rows.tier == "D") & (rows.won != "")].itertuples():
        line = lines[r.player_id, r.event_id]
        if a := around(r.player_id, line[0]):
            line[3] = min(max(a[2] - book.total(r.player_id, a[1]) + book.total(r.player_id, a[0]), 0), 500)
    return size


# The Monday whose list an event of the men goes by. Qualifying goes with the main draw.
MONDAYS = """r as (select event_id, tier, start,
              date_trunc('week', start + case when tier='D' and name<>'United Cup' then 0 when tier='Q' then 2 else 3 end)::date monday from events where tour='M'),
            main as (select r.event_id, r.tier, r.start, coalesce(m.monday,r.monday) monday from r left join r m on r.tier='Q' and m.event_id=left(r.event_id,length(r.event_id)-1))"""


def _seen(con, since):
    """A player's rank and points as printed on their matches. At the tour finals only the first match counts,
    because later rows carry points won during the event. So do those of the Davis Cup right after it, for the players of the finals."""
    seen = con.execute(f"""with {MONDAYS},
            w as (select event_id, match_num, winner_id player_id, winner_rank rank, winner_points points from recent where tour='M'
              union all select event_id, match_num, loser_id, loser_rank, loser_points from recent where tour='M'),
            finals as (select distinct w.player_id, main.start from w join main using(event_id) where main.tier='F'),
            n as (select main.monday date, w.player_id, w.rank, w.points, count(*) n from w join main using(event_id)
              where main.start>date '{since}' and main.monday>date '{since}' and w.rank is not null and w.points is not null
                and (main.tier<>'F' or (w.player_id,w.event_id,w.match_num) in (select player_id,event_id,min(match_num) from w group by 1,2))
                and not (main.tier='D' and exists (select 1 from finals f where f.player_id=w.player_id and main.start between f.start and f.start+14))
              group by all)
        select date, player_id, rank, points from n qualify row_number() over(partition by date,player_id order by n desc, rank)=1""").df()
    seen["date"] = pd.to_datetime(seen.date)
    return seen


def _published(seen):
    """Mondays with a new list. If nearly everyone seen keeps rank and points exactly, no list came out."""
    on = dict(list(seen.groupby("date")))
    days = sorted(on)
    out = days[:1]
    for a, b in zip(days, days[1:], strict=False):
        m = on[a].merge(on[b], on="player_id")
        if len(m) < 5 or ((m.rank_x == m.rank_y) & (m.points_x == m.points_y)).mean() < 0.95:
            out.append(b)
    return out


def _on_lists(seen, mondays, official):
    """Put what was printed in a week without a new list on the list before. Returns the sights and the Mondays without a list."""
    at = np.searchsorted(mondays, seen.date.values, side="right") - 1
    early = at < 0                                    # before the first Monday that counts as a new list
    moved = seen.assign(date=np.where(early, seen.date.values, np.array(mondays, dtype="M8[ns]")[np.maximum(at, 0)]), late=seen.date.values)
    moved = moved.sort_values("late").drop_duplicates(["player_id", "date"]).drop(columns="late")
    before, new = pd.date_range(official.min(), official.max(), freq="7D"), set(mondays)
    return moved, [*before.difference(official), *(d for d in seen.date.unique() if d not in new)]


def on_matches(con, lists):
    """Women's ranks and points on matches that have none, from the official list of the week. lists: SQL of (player_id, date, rank, points).
    An event that starts on a Sunday has the list of the next day. Team weekends that start on a Friday have the one before, as in the archive."""
    con.execute(f"create or replace temp table wl as select * from ({lists}) where date>=(select min(start)-30 from recent where tour='W' and winner_rank is null and loser_rank is null)")
    con.execute("""create or replace temp table wd as select start, max(date) date from (select distinct start from recent where tour='W') s
        join (select distinct date from wl) l on l.date between s.start-18 and date_trunc('week',s.start+1)::date group by 1""")
    for w in ("winner", "loser"):
        con.execute(f"""update recent r set {w}_rank=l.rank, {w}_points=l.points from wd join wl l using(date)
            where r.tour='W' and r.start=wd.start and l.player_id=r.{w}_id and r.{w}_rank is null and r.start>='{ARCHIVE_END}'::date-15""")
    con.execute("drop table wl; drop table wd")


def correct(con, lists):
    """The official places on the men's matches of the weeks whose official list we hold after the archive. TennisMyLife now and then has those of somebody else:
    in 2026 for a whole draw of the Canada Masters, and No. 29 for the No. 4 at Wimbledon. lists: SQL of (player_id, date, rank, points).
    On a Monday of NO_LIST the list of the week before still counts. A week whose list we lack keeps what is printed: fill() builds on it."""
    none = ", ".join(f"date '{d:%Y-%m-%d}'" for d in NO_LIST)
    for w in ("winner", "loser"):
        con.execute(f"""with {MONDAYS} update recent r set {w}_rank=l.rank, {w}_points=l.points from main join ({lists}) l on l.date=main.monday-case when main.monday in ({none}) then 7 else 0 end
            where r.tour='M' and r.event_id=main.event_id and l.player_id=r.{w}_id and r.start>'{ARCHIVE_END}'""")


def fill(con):
    """Estimated men's lists for the weeks after the archive whose official list we do not hold, as an Arrow table: after the newest one, and between two."""
    held = [d for d, in con.execute("select distinct date from ranks where tour='M' and date>=? order by 1", [ARCHIVE_END]).fetchall()]
    parts = [GUESSES.empty_table()]
    for day, after in zip(held, [*held[1:], None], strict=True):
        if not (after and (after - day).days <= 7) and (guess := estimate(con, since=day, until=after)) is not None:
            parts.append(guess)
    return pa.concat_tables(parts)


def estimate(con, since, until=None, top=100):
    """Rebuild men's lists after the official one of the day `since`, and before the day `until`. Returns an Arrow table or None.
    No list comes out in the second week of a big event: the matches show it, because everybody keeps rank and points.

    A player who appeared in a tournament that week has the exact rank printed in the match file
    ("observed"). Everyone else fills the gaps in order of points ("estimated"): the last points
    seen, and what the player's results add up to now compared with then.
    """
    seen = _seen(con, since)
    seen = seen[~seen.date.isin(NO_LIST)]
    if seen.empty:
        return None
    lists = con.execute("select date, player_id, rank, points from ranks where tour='M' and date between ?::date-400 and ? and rank<=? and points is not null",
                        [since, since, DEPTH]).df()
    lists["date"] = pd.to_datetime(lists.date)
    first = lists[lists.date == pd.Timestamp(since)]
    strong = pd.concat([lists, seen]).groupby("player_id").points.max()
    strong = strong[strong >= 300].index
    mondays = pd.concat([first, seen])
    mondays = _published(mondays[mondays.player_id.isin(strong)])[1:]           # without `since` itself
    wanted = [m for m in mondays if until is None or m < pd.Timestamp(until)]
    if not wanted:
        return None
    seen, quiet = _on_lists(seen, mondays, lists.date)
    quiet += NO_LIST
    known = pd.concat([lists, seen])
    rows = _results(con, since, quiet)
    book = Book(pd.concat([rows, _missed(rows, known)]))
    _sizes(book, rows, known)

    sights = pd.concat([first, seen]).sort_values("date")
    sights, of = sights[sights.player_id.isin(strong)], {}
    for pid, *sight in zip(sights.player_id, _day(sights.date), sights["rank"].tolist(), sights.points.tolist(), strict=True):
        own = of.setdefault(pid, [])
        if not own or abs(sight[2] - own[-1][2] - book.total(pid, sight[0]) + book.total(pid, own[-1][0])) <= DOUBT:
            own.append(sight)
    out = []
    for monday, day in zip(wanted, _day(wanted), strict=True):
        fixed, loose = {}, []
        for pid, own in sorted(of.items()):
            # Counting on from the last match goes wrong less often than counting back from the next.
            at, rank, points = own[max(bisect_right(own, day, key=DAY) - 1, 0)]
            if at == day and rank not in fixed:
                fixed[rank] = (pid, float(points))
                continue
            points += book.total(pid, day) - book.total(pid, at)
            loose.append((-max(float(points), 0.0), -book.tie(pid, day), rank, pid))
        loose = iter(sorted(loose))
        ceiling = float("inf")
        for rank in range(1, top + 1):
            if rank in fixed:
                pid, points = fixed[rank]
                kind = "observed"
            else:
                points, _, _, pid = next(loose, (None, None, None, None))
                kind = "estimated"
                if pid is None:
                    continue
                points = min(-points, ceiling)         # estimated points never exceed the player above
            ceiling = points
            out.append(("M", pid, monday.date(), rank, round(points), kind))
    cols = list(zip(*out, strict=True))
    return pa.table(dict(zip(GUESSES.names, map(list, cols), strict=True)), schema=GUESSES)
