"""Putting the steps together.

build_base()  archive + old scrape -> data/base (committed). Run it only when a source or a rule changes.
build_live()  data/base + TennisMyLife files -> data/live (never committed). Runs on every update.

Both end in finish(), so the recent seasons are always computed by the same code.
"""

import datetime as dt
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pyarrow as pa

from ..config import BASE, LIVE, OFFICIAL, RAW, RECENT_FROM
from ..countries import to_ioc
from . import archive, common, derive, legacy, ranks, tiers, tml
from .names import proper, repair

WORK = RAW / "_work"


EMPTY_TYPES = {"played": "date", "indoor": "varchar"}       # columns the archive never fills


def _write(con, query, path, group=60_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    # A column without a single value has no type of its own, and Parquet would pass that on to the site.
    untyped = [c for c, kind, *_ in con.execute(f"describe {query}").fetchall() if kind.strip('"') == "NULL"]
    if untyped:
        query = f"select * replace ({', '.join(f'{c}::{EMPTY_TYPES[c]} as {c}' for c in untyped)}) from ({query})"
    con.execute("set preserve_insertion_order=true")
    con.execute(f"copy ({query}) to '{Path(path).as_posix()}' (format parquet, compression zstd, compression_level 12, row_group_size {group})")
    con.execute("set preserve_insertion_order=false")


KEYS = {"apps": "event_id, match_num, round, won", "ranks": "player_id, date", "events": "event_id", "seasons": "player_id, season, surface, tier", "people": "player_id"}


def _steady(files, name):
    """The rows of `files` in the order of the committed file, new ones last. Git then stores only what has changed: a new base adds half as much."""
    old, keys = BASE / "sealed" / f"{name}.parquet", KEYS[name.split("_")[0]]
    new = f"read_parquet({[Path(f).as_posix() for f in files]}, file_row_number=true, filename=true)"
    if not old.exists():
        return f"select * exclude(filename, file_row_number) from {new} order by filename, file_row_number"
    nth = f"row_number() over(partition by {keys} order by {{}}) nth"         # a few keys repeat
    return f"""select b.* exclude(filename, file_row_number, nth) from (select *, {nth.format("filename, file_row_number")} from {new}) b
        left join (select {keys}, file_row_number old_row, {nth.format("file_row_number")} from read_parquet('{old.as_posix()}', file_row_number=true)) a
          on a.nth=b.nth and {" and ".join(f"a.{k} is not distinct from b.{k}" for k in keys.split(", "))}
        order by a.old_row nulls last, b.filename, b.file_row_number"""


def _pq(path):
    return f"read_parquet('{Path(path).as_posix()}')"


def _people(con, tour):
    """Biographical facts for everyone who played or was ranked."""
    con.execute(f"""create or replace table people as
        with used as (select winner_id id, winner_name nm from wide union all select loser_id, loser_name from wide
              union all select player_id, null from ranks_{tour}),
          u as (select id, mode(nm order by nm) nm from used group by 1),
          alt as (select a.tour||canonical_id id, max(height) height, mode(hand order by hand) hand, mode(ioc order by ioc) ioc
              from player_alias a join raw_players p on p.tour=a.tour and p.player_id=a.alias_id group by 1),
          prof as (select * from {common.read(common.MAPS / 'men_profiles.csv')})
        select u.id player_id, '{tour}' tour, coalesce(nullif(concat_ws(' ',p.name_first,p.name_last),''),u.nm,u.id) as name,
          coalesce(p.hand,alt.hand) hand, prof.backhand, b.dob, coalesce(p.ioc,alt.ioc) ioc,
          coalesce(case when num(prof.height) between 150 and 215 then num(prof.height) end, p.height, alt.height)::int2 height,
          nullif(prof.birthplace,'') birthplace, try_cast(prof.lat as float) lat, try_cast(prof.lon as float) lon,
          case when num(prof.turned_pro)>1960 then num(prof.turned_pro) end::int2 turned_pro
        from u left join raw_players p on p.tour='{tour}' and p.tour||p.player_id=u.id
          left join birthdate b on b.tour='{tour}' and b.tour||b.player_id=u.id
          left join alt on alt.id=u.id left join prof on '{tour}'='M' and 'M'||prof.player_id=u.id""")
    rows = con.execute("select player_id, name, ioc from people").fetchall()
    fixes = {i: (n, c) for i, n, c in con.execute("select tour||player_id, name, ioc from player_fixes").fetchall()}
    clean = [(i, fixes.get(i, ("", ""))[0] or repair(n).replace(" Ii", " II").strip(), to_ioc(fixes.get(i, ("", ""))[1] or c)) for i, n, c in rows]
    clean = [(i, proper(n, c), c) for i, n, c in clean]
    con.register("clean", pa.table({"id": [c[0] for c in clean], "name": [c[1] for c in clean], "ioc": pa.array([c[2] for c in clean], pa.string())}))
    con.execute("update people p set name=c.name, ioc=c.ioc from clean c where c.id=p.player_id")
    con.unregister("clean")


def base_tour(tour):
    """Everything of one tour up to its sealed tables and its recent match rows."""
    t0 = time.time()
    out = WORK / tour
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    con = common.connect(threads=3, memory="2500MB")
    common.load_maps(con)
    archive.players(con)
    (archive.men if tour == "M" else archive.women)(con)
    report = {"legacy": legacy.add(con, tour)}
    con.execute(f"create table wide as select * from archive_{tour} union all select * from legacy_{tour}")
    con.execute(f"drop table archive_{tour}; drop table legacy_{tour}")
    ranks.official(con, tour)
    _people(con, tour)
    _write(con, "select * from people order by player_id", out / "people.parquet")
    _write(con, f"select * from ranks_{tour} order by player_id, date", out / "ranks.parquet", 100_000)
    _write(con, f"select {', '.join(common.WIDE)} from wide where season>={RECENT_FROM} order by event_id, match_num, winner_id", out / "recent.parquet")
    con.execute(f"delete from wide where season>={RECENT_FROM}")
    con.execute("create table sealed as select * from wide")        # compact row ids again
    tiers.events(con, tour, "sealed", "events")
    report["finals added"] = derive.patch_finals(con, tour, "sealed")
    state = derive.rate(con, "sealed")
    con.register("state_arrow", derive.state_table(state))
    derive.champions(con, "sealed")
    derive.apps(con, "sealed", "apps")
    derive.seasons(con, "apps", "seasons")
    _write(con, "select * from apps order by player_id, start, round_no, match_num", out / "apps.parquet", 40_000)
    for name in ("events", "seasons"):
        _write(con, f"select * from {name} order by all", out / f"{name}.parquet")
    _write(con, "select * from state_arrow order by player_id, surface", out / "ratings.parquet")
    report["seconds"] = round(time.time() - t0, 1)
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(tour, json.dumps(report), flush=True)


def build_base():
    """Build data/base from scratch. The two tours run as separate processes, side by side."""
    jobs = [subprocess.Popen([sys.executable, "-m", "tennisvis.pipeline.build", tour]) for tour in "MW"]
    if any([job.wait() for job in jobs]):
        raise SystemExit("base build failed")
    return assemble()


def assemble():
    """Join the two tours' files into data/base and compute the recent seasons."""
    new = BASE.with_name("base.new")
    shutil.rmtree(new, ignore_errors=True)
    con = common.connect()
    both = f"read_parquet(['{(WORK / 'M').as_posix()}/{{0}}.parquet','{(WORK / 'W').as_posix()}/{{0}}.parquet'])"
    for tour in "MW":
        for name, group in (("apps", 40_000), ("ranks", 100_000)):
            _write(con, _steady([WORK / tour / f"{name}.parquet"], f"{name}_{tour.lower()}"), new / "sealed" / f"{name}_{tour.lower()}.parquet", group)
    for name in ("events", "seasons", "people"):
        _write(con, _steady([WORK / tour / f"{name}.parquet" for tour in "MW"], name), new / "sealed" / f"{name}.parquet")
    _write(con, f"select * from {both.format('ratings')}", new / "sealed" / "ratings.parquet")
    _write(con, f"select * from {both.format('ranks')} where rank<=100 order by tour, date, rank", new / "sealed" / "top.parquet")
    _write(con, f"select * from {both.format('recent')}", new / "sealed" / "recent.parquet")
    con.close()
    con = common.connect()
    common.load_maps(con)
    meta = finish(con, new, new / "recent", fresh=[], source="archive")
    replace_folder(new, BASE)
    shutil.rmtree(WORK, ignore_errors=True)
    return meta


def replace_folder(new, target, patience=20):
    """Put `new` in the place of `target`. The old folder is deleted only after the new one is in place.
    Windows refuses to move files that are open, and virus scanners hold new files for a moment, so try again."""
    old = target.with_name(target.name + ".old")
    shutil.rmtree(old, ignore_errors=True)

    def move(a, b):
        for left in range(patience, -1, -1):
            try:
                return a.rename(b)
            except PermissionError:
                if not left:
                    raise SystemExit(f"{a} is in use. Stop the running site and try again. The new data is in {new}.") from None
                time.sleep(1)
    if target.exists():
        move(target, old)
    try:
        move(new, target)
    except SystemExit:
        if old.exists():
            old.rename(target)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _load_recent(con, base):
    con.execute(f"create or replace table recent as select * from {_pq(base / 'sealed' / 'recent.parquet')}")


def finish(con, base, out, fresh, source, calibration=None):
    """Compute the recent seasons on top of the sealed ones and write the tables the site reads."""
    s = base / "sealed"
    if not con.execute("select count(*) from duckdb_tables() where table_name='recent'").fetchone()[0]:
        _load_recent(con, base)
    parts = []
    for tour in "MW":
        con.execute(f"create or replace temp table one as select * from recent where tour='{tour}'")
        tiers.events(con, tour, "one", f"events_{tour}")
        parts.append(f"select * from events_{tour}")
    con.execute(f"create or replace table events as {' union all '.join(parts)}")
    newer = [OFFICIAL] if out.parent != base and OFFICIAL.exists() else []       # the base is the archive alone
    for file in newer:
        ranks.correct(con, f"select player_id, date, rank, points from {_pq(file)} where tour='M'")
    con.execute(f"""create or replace temp table before as select * from {_pq(s / 'ratings.parquet')}
        where player_id in (select winner_id from recent union select loser_id from recent)""")
    state = derive.rate(con, "recent", derive.read_state(con, "before"))
    con.register("state_arrow", derive.state_table(state))
    con.execute(f"""create or replace table ratings as select * from state_arrow union all
        select * from {_pq(s / 'ratings.parquet')} where (surface,player_id) not in (select surface,player_id from state_arrow)""")
    con.unregister("state_arrow")
    con.execute("create or replace table raw_players as select 'M' tour,'100058'::varchar player_id,'Ilie' name_first,'Nastase' name_last limit 0")
    derive.champions(con, "recent")
    derive.apps(con, "recent", "apps")
    derive.seasons(con, "apps", "seasons")
    con.execute("drop table if exists elo_rows; drop table if exists score_parts; drop table if exists one; drop table if exists before")

    lists = [s / "ranks_m.parquet", s / "ranks_w.parquet", *newer]
    con.execute(f"create or replace view ranks as {' union all '.join(f'select tour, player_id, date, rank, points from {_pq(f)}' for f in lists)}")
    con.register("guess", ranks.fill(con))
    con.execute("create or replace table estimates as select * from guess")
    _players(con, s, fresh)

    out.mkdir(parents=True, exist_ok=True)
    for file in newer:          # a copy, so that a build always shows the lists it was made with
        shutil.copy(file, out / "ranks.parquet")
    for name, order in (("apps", "player_id, start, round_no, match_num"), ("events", "start, event_id"), ("seasons", "all"),
                        ("ratings", "player_id, surface"), ("players", "tour, weight desc, player_id"), ("estimates", "date, rank")):
        _write(con, f"select * from {name} order by {order}", out / f"{name}.parquet", 40_000)
    meta = _meta(con, s, source, calibration or _calibration(con, s))
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    return meta


def _players(con, s, fresh):
    """One row per player: who they are and their career in numbers."""
    cols = "player_id, tour, name, dob, ioc, hand, height"
    con.register("fresh", pa.table({c.strip(): pa.array([f[i] for f in fresh], t) for (i, c), t in zip(
        enumerate(cols.split(",")), (pa.string(), pa.string(), pa.string(), pa.date32(), pa.string(), pa.string(), pa.int32()), strict=True)}))
    tour_tiers = tiers.TOUR_TIERS
    con.execute(f"""create or replace table players as
        with person as (select * from {_pq(s / 'people.parquet')} union all by name select * from fresh),
        se as (select * from {_pq(s / 'seasons.parquet')} union all by name select * from seasons),
        ev as (select * from {_pq(s / 'events.parquet')} union all by name select * from events),
        c as (select player_id, sum(wins)::int all_wins, sum(losses)::int all_losses, min(season)::int2 first_season, max(season)::int2 last_season,
            coalesce(sum(wins) filter(tier in {tour_tiers}),0)::int wins, coalesce(sum(losses) filter(tier in {tour_tiers}),0)::int losses from se group by 1),
        t as (select champion_id player_id, count(*)::int2 titles, count(*) filter(tier='G')::int2 slams
            from ev where counts and champion_id is not null group by 1),
        r as (select player_id, min(rank) best_rank, min_by(date,(rank,date)) best_rank_date from ranks group by 1),
        latest as (select tour, max(date) d from ranks group by 1),
        guess as (select * from estimates where date=(select max(date) from estimates) and date>(select d from latest where tour='M')),
        now as (select player_id, rank, 'official' kind from ranks join latest l on l.tour=ranks.tour and l.d=ranks.date
              where ranks.tour='W' or not exists (select 1 from guess) or rank>100
            union all select player_id, rank, kind from guess),
        e as (select player_id, round(rating)::int2 elo, round(peak)::int2 elo_peak, peak_date elo_peak_date, played, last_date from ratings where surface='All')
        select p.*, coalesce(c.wins,0) wins, coalesce(c.losses,0) losses, coalesce(c.all_wins,0) all_wins, coalesce(c.all_losses,0) all_losses,
          c.first_season, c.last_season, coalesce(t.titles,0) titles, coalesce(t.slams,0) slams,
          r.best_rank, r.best_rank_date, n.rank rank_now, n.kind rank_kind,
          e.elo, e.elo_peak, e.elo_peak_date, e.last_date,
          -- order of search results: achievements first, then activity
          (coalesce(t.slams,0)*200+coalesce(t.titles,0)*20+coalesce(c.wins,0)+300.0/coalesce(n.rank,9999)*10+300.0/coalesce(r.best_rank,9999)*3+coalesce(c.all_wins,0)*0.05)::float weight
        from person p left join c using(player_id) left join t using(player_id) left join r using(player_id)
          left join (select player_id, min(rank) rank, arg_min(kind, rank) kind from now group by 1) n using(player_id) left join e using(player_id)""")
    con.unregister("fresh")


def _calibration(con, s):
    """How much to trust an Elo gap. A raw Elo expectation is too sure of favourites, so scale the gap
    by the factor that fits the results since 2015 best. Separate for best of three and best of five."""
    out = {}
    for tour in "MW":
        for sets in ((3, 5) if tour == "M" else (3,)):
            d = con.execute(f"""select elo-opp_elo d from (select * from {_pq(s / f'apps_{tour.lower()}.parquet')} where season>=2015 union all select * from apps)
                where won and status='' and player_id like '{tour}%' and best_of={sets} and tier in ('G','F','M','O','500','250')""").fetchnumpy()["d"]
            d = np.asarray(d, float)
            grid = np.arange(0.4, 1.31, 0.01)
            loss = [np.log1p(10 ** (-k * d / 400)).mean() for k in grid]
            out[f"{tour}{sets}"] = {"factor": round(float(grid[int(np.argmin(loss))]), 2), "matches": len(d)}
    return out


def _meta(con, s, source, calibration):
    one = lambda q: con.execute(q).fetchone()       # noqa: E731
    through = {}
    for tour in "MW":
        day = "greatest(coalesce(played,start), start)"
        through[tour] = {
            "tour": one(f"select max({day}) from apps where player_id like '{tour}%' and tier in {tiers.TOUR_TIERS}")[0],
            "challenger": one(f"select max({day}) from apps where player_id like '{tour}%' and tier='C'")[0],
            "itf": one(f"select max({day}) from apps where player_id like '{tour}%' and tier='I'")[0],
            "ranking": one(f"select max(date) from ranks where tour='{tour}'")[0],
        }
    guess = one("select max(date) from estimates")[0]         # only if it is newer than the official lists
    through["M"]["estimated ranking"] = guess if guess and guess > through["M"]["ranking"] else None
    old = sum(one(f"select count(*) from {_pq(s / f'apps_{t}.parquet')} where won")[0] for t in "mw")
    return {
        "source": source, "built": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "through": through,
        "matches": old + one("select count(*) from apps where won")[0], "players": one("select count(*) from players")[0],
        "calibration": calibration,
    }


def build_live(results=True):
    """Merge the downloaded TennisMyLife files into the recent seasons and write data/live/<stamp>. Without results only the official lists are new."""
    # The web server has 512 MB for everything, so DuckDB gets little and spills to disk if it must.
    con = common.connect(threads=1, memory="100MB")
    known = json.loads((BASE / "recent" / "meta.json").read_text(encoding="utf-8"))
    common.load_maps(con)
    _load_recent(con, BASE)
    con.execute(f"""create or replace table players as select player_id,name,tour,dob,ioc,last_date from {_pq(BASE / 'recent' / 'players.parquet')}""")
    fresh, counts, tables = [], {}, []
    for tour in "MW":
        con.execute(f"create or replace table recent_{tour} as select * from recent where tour='{tour}'")
        new, counts[tour] = tml.merge(con, tour, f"recent_{tour}") if results else ([], {})
        fresh += [(p, t, n, d, to_ioc(c), h, ht) for p, t, n, d, c, h, ht in new]
        con.execute(f"delete from recent where tour='{tour}'")
        tables.append(f"select * from recent_{tour}")
    con.execute(f"create or replace table recent as {' union all by name '.join(tables)}")
    con.execute("drop table recent_M; drop table recent_W")
    ranks.on_matches(con, " union all ".join(f"select player_id, date, rank, points from {_pq(f)} where tour='W'" for f in (BASE / "sealed" / "ranks_w.parquet", OFFICIAL) if f.exists()))
    out = LIVE / dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
    meta = finish(con, BASE, out, fresh, "archive + TennisMyLife" if results else "archive", known["calibration"])
    meta["merge"] = counts
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    return out, meta


if __name__ == "__main__":
    base_tour(sys.argv[1])
