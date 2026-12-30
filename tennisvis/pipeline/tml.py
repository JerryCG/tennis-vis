"""Step 5: bring the recent seasons up to date with TennisMyLife files.

The archive keeps priority: TennisMyLife adds events the archive does not have (everything after
early June 2026) and fills missing serve statistics. Its player ids are its own, so each one is
mapped to an archive player first.
"""

import datetime as dt

import pyarrow as pa

from ..config import RAW_TML, RECENT_FROM
from .common import SIDES, STATS, WIDE, read, source_columns
from .names import key, repair

COPY_LIMIT = 0.5        # a "new" event sharing more than half its results with a known one is a copy

WOMEN_KEY = r"""case
    when regexp_matches(raw_id,'^W-FC-\d{4}-QLS') then regexp_replace(raw_id,'^W-FC-(\d{4})-QLS.*$','\1-W-FC-\1-QUA')
    when regexp_matches(raw_id,'^W-FC-\d{4}-[A-Z]+') then regexp_replace(raw_id,'^W-FC-(\d{4})-([A-Z]+).*$','\1-W-FC-\1-\2')
    when raw_id='2024-650' then '2024-0096' when raw_id='2025-1055' then '2025-1096'
    when split_part(raw_id,'-',2) in ('901','903','904','905','2084') and regexp_matches(raw_id,'^\d{4}-\d+$')
      then left(raw_id,4)||'-'||case split_part(raw_id,'-',2) when '901' then '580' when '903' then '520'
        when '904' then '540' when '905' then '560' else '9900' end
    else raw_id end"""


def _files(tour):
    """[(kind, path)] of the downloaded files that exist."""
    years = range(RECENT_FROM, dt.date.today().year + 1)
    if tour == "M":
        want = [("main", f"{y}.csv") for y in years] + [("chall", f"{y}_challenger.csv") for y in years]
        want += [("qual", f"atp_quali/{y}_atp_quali.csv") for y in years]
        want += [("ongoing", "ongoing_tourneys.csv"), ("ongoing", "challenger_ongoing_tourneys.csv")]
    else:
        want = [("main", f"{y}_wta.csv") for y in years] + [("ongoing", "wta_ongoing_tourneys.csv")]
    return [(kind, RAW_TML / name) for kind, name in want if (RAW_TML / name).exists()]


def _load(con, tour):
    files = _files(tour)
    if not files:
        return False
    person = ", ".join(f"nullif({w}_{c},'') {w}_{c}" for w in SIDES.values() for c in ("age", "ioc", "hand", "ht"))
    body = " union all ".join(
        f"select '{kind}' kind, nullif(indoor,'') indoor, {person}, {source_columns()} from {read(path)}" for kind, path in files)
    event = "men_key(raw_id)||case when kind='qual' then 'Q' else '' end" if tour == "M" else WOMEN_KEY
    con.execute(f"""create or replace temp table b as
        select row_number() over() bid, '{tour}' tour, *, case when kind='qual' then 'Q' else 'M' end draw,
          '{tour}'||{event} event_id, coalesce(try_cast(left(raw_id,4) as int), try_cast(regexp_extract(raw_id,'(\\d{{4}})',1) as int)) season
        from ({body}) where start is not null""")
    # The qualifying files also hold a few main-draw matches.
    con.execute("delete from b where kind='qual' and round not in ('Q1','Q2','Q3','Q4')")
    # A finished event moves from the "ongoing" file to the season file.
    con.execute("delete from b where kind='ongoing' and event_id in (select event_id from b where kind<>'ongoing')")
    if tour == "M":     # a match with the number of another event: Munich 2026 has one with that of Rome
        con.execute("""delete from b where bid in (select bid from b where raw_level is distinct from 'D'
            qualify count(*) over(partition by event_id,raw_name) * 4 < count(*) over(partition by event_id))""")
    con.execute("update b set round='RR' where round is null and raw_level='D'")
    con.execute("""delete from b where bid not in (select bid from b
        qualify row_number() over(partition by event_id,round,winner_id,loser_id order by score is null, bid)=1)""")
    return True


def _identify(con, tour):
    """Map TennisMyLife ids to player ids; unseen players get tour letter + T + their id."""
    people = con.execute(f"""select id, mode(nm order by nm), mode(ioc order by ioc), mode(hand order by hand), max(num(ht)), max(start),
          mode(case when age is not null then start - (round(age::double*365.25))::int end order by start)
        from ({' union all '.join(f"select coalesce({w}_id,'name:'||{w}_name) id, {w}_name nm, {w}_ioc ioc, {w}_hand hand, {w}_ht ht, {w}_age age, start from b" for w in SIDES.values())})
        where nm is not null group by 1""").fetchall()
    known = dict(con.execute("select tml_id, tour||player_id from tml_players where tour=? and tml_id is not null", [tour]).fetchall())
    births = {}
    if tour == "M" and (RAW_TML / "ATP_Database.csv").exists():
        births = {i: d for i, d in con.execute(f"select id, ymd(birthdate) from {read(RAW_TML / 'ATP_Database.csv')}").fetchall() if d}
    by_name, profiled = {}, set()
    for pid, name, dob, ioc, last in con.execute("select player_id,name,dob,ioc,last_date from players where tour=?", [tour]).fetchall():
        by_name.setdefault(key(name), []).append((pid, dob, ioc, last))
        profiled.add(pid)
    ids, fresh = {}, []
    for tid, name, ioc, hand, height, _, dob in people:
        dob = births.get(tid, dob)
        pid = known.get(tid)
        if not pid:
            near = [p for p in by_name.get(key(name), []) if p[3] and p[3].year >= 2021]
            same = [p for p in near if dob and p[1] and abs((p[1] - dob).days) <= 2]
            # Without a birthdate to compare, the name must be unique and the country equal.
            loose = [p for p in near if (not p[1] or not dob) and p[2] == ioc]
            pick = same or (loose if len(near) == 1 else [])
            pid = pick[0][0] if len(pick) == 1 else f"{tour}T{tid.removeprefix('name:').replace(' ', '-')}"
        if pid not in profiled:     # new on tour, or known by id only
            fresh.append((pid, tour, repair(name), dob, ioc, hand if hand in ("R", "L") else None, height))
            profiled.add(pid)
        ids[tid] = pid
    con.register("ids_arrow", pa.table({"tml_id": list(ids), "pid": list(ids.values())}))
    con.execute("create or replace temp table ids as select * from ids_arrow")
    con.unregister("ids_arrow")
    for w in SIDES.values():
        con.execute(f"update b set {w}_id=ids.pid from ids where ids.tml_id=coalesce(b.{w}_id,'name:'||b.{w}_name)")
    con.execute("delete from b where winner_id is null or loser_id is null or winner_id=loser_id")
    return fresh


def _link(con, tour):
    """Pair rows of the two sources that are the same match."""
    team = "a.raw_level='D' or tnum(a.raw_id) in ('8888','9900','9210')" if tour == "M" else "a.raw_level='D' or a.raw_name='United Cup'"
    con.execute(f"""create or replace temp table link as
        select a.rid, b.bid, a.winner_id<>b.winner_id flip from a join b on a.event_id=b.event_id
          and least(a.winner_id,a.loser_id)=least(b.winner_id,b.loser_id) and greatest(a.winner_id,a.loser_id)=greatest(b.winner_id,b.loser_id)
          and (a.round=b.round or {team})
        qualify row_number() over(partition by rid order by (a.round=b.round) desc, bid)=1
          and row_number() over(partition by bid order by (a.round=b.round) desc, rid)=1""")
    # A player with an unmerged second id: same knockout slot and one player equal.
    con.execute("""insert into link select rid, bid, false from a join b on a.event_id=b.event_id and a.round=b.round
        and a.round not in ('RR','BR') and (a.winner_id=b.winner_id or a.loser_id=b.loser_id) and a.score is not null
        where rid not in (select rid from link) and bid not in (select bid from link)
        qualify row_number() over(partition by rid order by bid)=1 and row_number() over(partition by bid order by rid)=1""")


def merge(con, tour, table):
    """Update the wide table `table` (recent seasons of one tour). Returns (new players, counts)."""
    if not _load(con, tour):
        return [], {}
    fresh = _identify(con, tour)
    con.execute(f"create or replace temp table a as select row_number() over() rid, * from {table}")
    if tour == "M":     # in score-less archive rows of these years the winner is often wrong
        con.execute("create or replace temp table dropped as select * from a where score is null and event_id in (select event_id from b)")
        con.execute("delete from a where rid in (select rid from dropped)")
    else:
        con.execute("create or replace temp table dropped as select * from a limit 0")
    _link(con, tour)

    con.execute("create or replace temp table have as select event_id, count(*) filter(raw_level<>'C' or round not in ('Q1','Q2','Q3')) n from a group by 1")
    con.execute("create or replace temp table offered as select event_id, count(*) n, min(start) start, count(distinct start) n_days from b group by 1")
    con.execute(f"""create or replace temp table copies as select distinct event_id from (
        select b.event_id, a.event_id other, count(*) same, any_value(o.n) n from b join a on a.winner_id=b.winner_id and a.loser_id=b.loser_id
          and a.round=b.round and abs(a.start-b.start)<=40 join offered o on o.event_id=b.event_id
        where b.event_id not in (select event_id from have) group by 1,2) where same>{COPY_LIMIT}*n""")
    # Whole events the archive lacks; inside a shared men's event, single matches it lacks.
    single = """or (b.event_id in (select o.event_id from offered o join have h using(event_id) where o.n>h.n)
        or (b.event_id,b.round) in (select event_id,round from dropped))""" if tour == "M" else ""
    con.execute(f"""create or replace temp table extra as select b.* from b
        where bid not in (select bid from link) and event_id not in (select event_id from copies)
          and (event_id not in (select event_id from have) {single})""")

    stats = [f"{s}_{k}" for s in SIDES for k in STATS]
    fields = []
    for c in WIDE:
        if c in stats or c == "minutes":
            empty = f"coalesce(a.{c[0]}_svpt,0)=0" if c in stats else "a.minutes is null"
            fields.append(f"case when l.flip or {empty} then coalesce(b.{c},a.{c}) else a.{c} end as {c}")
        elif c in ("score", *[f"{w}_{x}" for w in SIDES.values() for x in ("id", "name", "seed", "entry", "rank", "points")]):
            fields.append(f"case when l.flip then b.{c} else a.{c} end as {c}")
        elif c == "indoor":
            fields.append("coalesce(b.indoor,a.indoor) indoor")
        elif c == "played":     # only 2026 and later files carry real match days, and only when the days differ
            fields.append("case when b.season>=2026 and o.n_days>1 and b.kind<>'chall' then b.start end played")
        else:
            fields.append(f"a.{c}")
    added = {
        "src": "case kind when 'ongoing' then 'main' when 'qual' then 'chall' else kind end",
        "start": """coalesce((select min(a.start) from a where a.event_id=x.event_id),
            case when x.raw_level in ('250','500') and dayofweek(o.start)=2 then o.start-1 else o.start end)""",
        "played": "case when x.season>=2026 and o.n_days>1 and kind<>'chall' then x.start end",
        "indoor": "x.indoor",
    }
    cols = ", ".join(f"{added.get(c, 'x.' + c)} as {c}" for c in WIDE)
    con.execute(f"""create or replace table {table} as
        select {', '.join(fields)} from a left join link l using(rid) left join b on b.bid=l.bid left join offered o on o.event_id=b.event_id""")
    con.execute(f"insert into {table} select {cols} from extra x join offered o on o.event_id=x.event_id")
    # TennisMyLife's women's ranks are one frozen snapshot from late May 2026 on. ranks.on_matches() puts the official ones in their place.
    if tour == "W":
        con.execute(f"""update {table} set winner_rank=null, loser_rank=null, winner_points=null, loser_points=null
            where event_id in (select event_id from extra) and start>='2026-05-24'""")
    count = con.execute("""select (select count(*) from link), (select count(*) from extra), (select count(distinct event_id) from extra),
        (select count(*) from link where flip), (select count(*) from dropped), (select count(*) from copies)""").fetchone()
    for t in ("a", "b", "extra", "link", "ids", "dropped", "have", "offered", "copies"):
        con.execute(f"drop table if exists {t}")
    return fresh, dict(zip(("linked", "added", "new events", "winner corrected", "dropped without score", "copied events skipped"), count, strict=True))
