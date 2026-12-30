"""Step 1: read the archive (Sackmann) match files and clean them.

The rules come from an audit of the files. Each one names the problem it fixes.
"""

from ..config import RAW_ARCHIVE
from .common import SIDES, WIDE, read, source_columns

# Whole events that are copies of another event, or copied qualifying rounds.
MEN_COPIES = ["1970-717", "1973-305"]
WOMEN_COPIES = [
    "2018-W-WITF-EGY-20A-2018", "2010-W-C10-POR-01A-2010b", "1998-W-C10-ITA-10A-1998", "2000-W-C50-KOR-03A-2000",
    "1995-0722", "1995-W-C50-ARG-01A-1995", "1995-W-C25-AUS-01A-1995",
]
WOMEN_COPIED_QUALIFYING = [
    "2019-W-ITF-SGP-01A-2019", "2019-W-ITF-USA-01A-2019", "2019-W-ITF-TUR-30A-2019", "1984-W-WT-USA-22A-1984",
    "1993-W-WT-USA-05A-1993",
]
WOMEN_TOUR_LEVELS = ["G", "W", "I", "P", "PM", "F", "O", "D", "T1", "T2", "T3", "T4", "T5"]


def sql_list(items):
    return "(" + ",".join(f"'{i}'" for i in items) + ")"


def players(con):
    """Archive players, plus the best birthdate known across a player's duplicate ids."""
    parts = [f"select '{t}' tour, * exclude filename from {read(RAW_ARCHIVE / f / f'{f}_players.csv')}"
             for t, f in (("M", "atp"), ("W", "wta"))]
    con.execute(f"""create or replace table raw_players as
        select tour, player_id, nullif(trim(name_first),'') name_first, nullif(trim(name_last),'') name_last,
          nullif(hand,'U') hand, ymd(dob) dob, nullif(nullif(ioc,''),'UNK') ioc, num(height) height
        from ({' union all by name '.join(parts)})""")
    con.execute("""create or replace table birthdate as
        select p.tour, coalesce(a.canonical_id,p.player_id) player_id,
          coalesce(max(dob) filter(a.alias_id is null), mode(dob)) dob
        from raw_players p left join player_alias a on a.tour=p.tour and a.alias_id=p.player_id group by all""")
    con.execute("update birthdate b set dob=ymd(f.dob) from player_fixes f where f.dob<>'' and f.tour=b.tour and f.player_id=b.player_id")


def fix_ids(con, table, day="start"):
    """Give each player one id.

    1. Rows filed under a namesake move to the right person (player_moves).
    2. Duplicate ids become the main id (player_alias).
    3. Anything dated before the player turned 13 belongs to an unknown older namesake: prefix N.
    The tour letter comes first, because the two tours reuse the same numbers.
    """
    for w in [w for w in SIDES.values() if _has(con, table, f"{w}_id")] or [None]:
        col = f"{w}_id" if w else "player_id"
        con.execute(f"""create or replace temp table id_fix as
            with u as (select distinct tour, {col} id, {day} d from {table} where {col} is not null),
            m as (select u.*, v.new_id from u left join player_moves v on v.tour=u.tour and v.player_id=u.id
                and u.d>=coalesce(try_cast(v.from_date as date),date '1800-01-01')
                and u.d<coalesce(try_cast(v.before_date as date),date '2999-01-01')),
            c as (select m.*, coalesce(a.canonical_id,m.new_id,m.id) cid
                from m left join player_alias a on a.tour=m.tour and a.alias_id=coalesce(m.new_id,m.id))
            select c.tour, c.id, c.d, c.tour||case when c.new_id is null and c.d<b.dob+interval 13 year then 'N' else '' end||c.cid fixed
            from c left join birthdate b on b.tour=c.tour and b.player_id=c.cid""")
        con.execute(f"update {table} t set {col}=f.fixed from id_fix f where t.tour=f.tour and t.{col}=f.id and t.{day}=f.d")


def _has(con, table, column):
    return column in {r[0] for r in con.execute(f"describe {table}").fetchall()}


def _finish(con, tour, dedupe):
    """Add the missing layout columns, repair ids, then drop repeats (keeping the row with a score)."""
    fix_ids(con, "part")
    have = {r[0] for r in con.execute("describe part").fetchall()}
    cols = ", ".join(c if c in have else f"null {c}" for c in WIDE)
    con.execute(f"""create or replace table archive_{tour} as select {cols} from part where coalesce(score,'') not ilike 'bye'
        qualify row_number() over(partition by {dedupe} order by score is null, length(score) desc, match_num)=1""")
    con.execute("drop table part")


def men(con):
    d = RAW_ARCHIVE / "atp"
    groups = {
        "main": read(sorted(d.glob("atp_matches_[0-9]*.csv"))),
        "amateur": read(d / "atp_matches_amateur.csv", delim="','", null_padding="true"),
        "chall": read(sorted(d.glob("atp_matches_qual_chall_*.csv"))),
        "itf": read(sorted(d.glob("atp_matches_futures_*.csv"))),
    }
    body = " union all ".join(f"select '{src}' src, {source_columns()} from {files}" for src, files in groups.items())
    con.execute(f"""create or replace table part as
        select 'M' tour, *, case when src='chall' and raw_level<>'C' then 'Q' else 'M' end draw,
          'M'||men_key(raw_id)||case when src='chall' and raw_level<>'C' then 'Q' else '' end event_id,
          left(raw_id,4)::int season
        from ({body}) where raw_id not in {sql_list(MEN_COPIES)} and winner_id is not null and loser_id is not null""")
    # Ties of one Davis Cup week can carry dates a day apart.
    con.execute("update part p set start=m.d from (select event_id, min(start) d from part group by 1) m where m.event_id=p.event_id")
    # Round robins repeat pairs, and "Unknown" stands for several people.
    _finish(con, "M", """event_id, round, winner_id, loser_id,
        case when round='RR' or raw_id='1971-389' or winner_name ilike '%unknown%' or loser_name ilike '%unknown%'
          then coalesce(score,'')||match_num else '' end""")


def women(con):
    d = RAW_ARCHIVE / "wta"
    groups = {
        "main": read(sorted(d.glob("wta_matches_[0-9]*.csv"))),
        "itf": read(sorted(d.glob("wta_matches_qual_itf_*.csv"))),
    }
    # The season is the file's year: Brisbane starts in December of the year before.
    body = " union all ".join(
        f"select '{src}' src, regexp_extract(filename,'(\\d{{4}})\\.csv$',1)::int season, {source_columns()} from {files}"
        for src, files in groups.items())
    con.execute(f"""create or replace table part as
        select 'W' tour, *, case when q then 'Q' else 'M' end draw, 'W'||raw_id||case when q then 'Q' else '' end event_id
        from (select *, src='itf' and raw_level in {sql_list(WOMEN_TOUR_LEVELS)} q from ({body}))
        where winner_id is not null and loser_id is not null and raw_id not in {sql_list(WOMEN_COPIES)}
          and not (raw_id in {sql_list(WOMEN_COPIED_QUALIFYING)} and round like 'Q_' and round<>'QF')
          and not (raw_id='1994-0583' and round not in ('Q1','Q2','Q3'))
          and not (raw_id='1990-W-WT-ITA-01A-1990' and loser_name='Heidi Sprung' and round='R32')""")
    _finish(con, "W", "event_id, round, winner_id, loser_id, case when round='RR' then coalesce(score,'') else '' end")
