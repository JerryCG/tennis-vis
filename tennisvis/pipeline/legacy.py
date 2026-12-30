"""Step 2: add the matches only the old Tennis Abstract scrape has.

The archive starts in 1968 (men also have Slams and Davis Cup before that). The old scrape fills in
nearly all of women's tennis before 1968, men's other events of about 1957-67, and some events of
1968-79. Rows of 1968-79 stay out of title counts, because the archive already reproduces the
official totals without them.
"""

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ..config import ROOT
from .common import WIDE
from .names import key, slug

SNAPSHOT = ROOT / "archive" / "legacy-matches"
OPEN_ERA = "1967-12-25"         # the archive's first tour event
END = "1980-01-01"

SLAMS = {"US National Championships": "US Open", "Australian Championships": "Australian Open",
         "French Championships": "Roland Garros", "French Open": "Roland Garros"}

# Two women with one family name in a draw of Roland Garros: the old copy files the later rounds under the one who was out already.
NAMESAKES = (("1963-05-13", "Noelene Turner", "Lesley Turner", ("Christiane Mercelis", "Norma Baylon", "Jill Blackman", "Christine Truman")),
             ("1964-05-19", "Margot Schultze", "Helga Schultze", ("Irene De Lansalut", "Janine Lieffrig", "Nancy Richey", "Jan Lehane", "Margaret Court")))


def _macros(con):
    con.execute(r"""create or replace macro nm(s) as trim(regexp_replace(regexp_replace(regexp_replace(
        strip_accents(lower(s)),'[-_]',' ','g'),'[^a-z0-9 ]','','g'),' +',' ','g'))""")
    con.execute("create or replace macro surname(s) as regexp_extract(nm(s),'([^ ]+)$')")
    con.execute("create or replace macro first_word(s) as regexp_extract(nm(s),'^[^ ]+')")
    # Score without tie-break points and status words, so spellings of one result are equal.
    con.execute(r"""create or replace macro bare_score(s) as case when s is null then ''
        when is_walkover(s) then 'WO'
        else trim(regexp_replace(regexp_replace(regexp_replace(s,'\([0-9 ]*\)','','g'),'[^0-9\- ]','','g'),' +',' ','g')) end""")


def _load(con, tour):
    """One row per match (each match sits on both players' pages), before 1980 only."""
    t = tour.lower()
    pages = pq.read_table(SNAPSHOT / f"{t}_players.parquet").to_pandas()
    raw = pq.read_table(SNAPSHOT / f"{t}_matches.parquet",
                        columns=["Date", "Tournament", "Sets", "Surface", "Rd", "WP", "LP", "Score"])
    raw = raw.append_column("player", pa.array(np.repeat(pages.player.astype(str).values, pages.n_rows.values)))
    con.register("raw_legacy", raw)
    # 121 men's pages are copies of Paire's or Schwartzman's page under another name; they hold a bare surname.
    con.execute("""create or replace temp table u as
        with bad as (select distinct player from raw_legacy
            where WP in ('Paire','Schwartzman') or LP in ('Paire','Schwartzman')),
        r as (select *, regexp_replace(WP,'^DUPE ','') w, regexp_replace(LP,'^DUPE ','') l,
              coalesce(try_strptime(Date,'%-d-%b-%Y'), try_strptime(regexp_replace(Date,'^(0|31)-','1-'),'%-d-%b-%Y'))::date d
            from raw_legacy where try_cast(right(Date,4) as int)<1980 and player not in (select player from bad))
        select row_number() over(order by d,min(Tournament),Rd,nm(w),nm(l),bare_score(Score)) cid, d, upper(Rd) rd,
          nm(w) wn, nm(l) ln, bare_score(Score) sc, min(trim(w)) wp, min(trim(l)) lp, min(trim(Tournament)) tn,
          mode(nullif(Surface,'') order by Surface) surf, min(Sets) best_of, min(Score) score, count(distinct player) pages
        from r group by d,Rd,nm(w),nm(l),bare_score(Score)""")
    con.unregister("raw_legacy")


def _select(con, tour):
    adult = "wn<>ln and tn !~* '(Jrs|Junior|Girls)'"
    # The archive already has the men's Slams and Davis Cup before 1968.
    scope = ("tn not in ('Wimbledon','US Open','Roland Garros','Australian Open') and tn not like 'Davis Cup%' and tn !~* 'national chps'"
             if tour == "M" else "true")
    con.execute(f"create or replace temp table pre as select * from u where d<'{OPEN_ERA}' and {adult} and {scope}")
    con.execute(f"create or replace temp table gap as select * from u where d>='{OPEN_ERA}' and d<'{END}' and {adult} and {scope if tour == 'M' else 'true'}")
    con.execute(f"""create or replace temp table a as select start d, raw_name tn, nm(winner_name) wn, nm(loser_name) ln,
        bare_score(score) sc, round rd, surname(winner_name) ws, surname(loser_name) ls
        from archive_{tour} where start between date '1966-12-01' and date '1980-03-01'""")
    real = "g.sc not in ('','WO')"
    for test in (
        "a.wn=g.wn and a.ln=g.ln and a.sc=g.sc and abs(a.d-g.d)<=45",
        "a.ws=surname(g.wp) and a.ls=surname(g.lp) and a.sc=g.sc and abs(a.d-g.d)<=45",             # Bob / Robert
        "a.wn=g.wn and a.ln=g.ln and abs(a.d-g.d)<=21 and first_word(a.tn)=first_word(g.tn)",
        f"a.rd=g.rd and a.sc=g.sc and a.ws=surname(g.wp) and {real} and abs(a.d-g.d)<=45",           # one name spelled differently
        f"a.rd=g.rd and a.sc=g.sc and a.ls=surname(g.lp) and {real} and abs(a.d-g.d)<=45",
        *[f"a.rd=g.rd and g.rd<>'RR' and first_word(a.tn)=first_word(g.tn) and a.{x}=g.{y} and abs(a.d-g.d)<=10"
          for x in ("wn", "ln") for y in ("wn", "ln")],                                              # that draw slot is taken
    ):
        con.execute(f"delete from gap where cid in (select g.cid from gap g join a on {test})")
    con.execute("create or replace temp table k as select *, 'legacy' src from pre union all select *, 'legacy-gap' from gap")


def _dedupe(con):
    def drop(query):
        con.execute(f"delete from k where cid in ({query})")
    drop("""select cid from (select cid, row_number() over(partition by d,tn,rd,wn,ln
        order by pages desc,length(score) desc,cid) n from k) where n>1""")
    drop("""select b.cid from k a join k b on a.tn=b.tn and a.wn=b.wn and a.ln=b.ln and a.sc=b.sc and a.rd=b.rd
        and a.cid<b.cid and b.d-a.d between 0 and 21 where a.sc not in ('','WO')""")
    # One slot of a draw listed under two spellings (often maiden and married name): keep the commoner name.
    con.execute("create or replace temp table seen as select n,count(*) k from (select wn n from u union all select ln from u) group by 1")
    drop("""with p as (select a.cid c1,b.cid c2, case when a.wn=b.wn then a.ln else a.wn end n1,
            case when a.wn=b.wn then b.ln else b.wn end n2
          from k a join k b on a.d=b.d and a.tn=b.tn and a.rd=b.rd and a.sc=b.sc and a.cid<b.cid
            and ((a.wn=b.wn and a.ln<>b.ln) or (a.ln=b.ln and a.wn<>b.wn))
          where a.rd not in ('RR','BR') and a.sc not in ('','WO'))
        select case when x.k>=y.k then c2 else c1 end from p join seen x on x.n=n1 join seen y on y.n=n2""")
    # One event stored under two names, or the same result within a week.
    drop("""with s as (select tn,d,count(*) n from k group by 1,2),
        t as (select a.cid c1,b.cid c2,a.d d1,b.d d2,x.n n1,y.n n2,count(*) over(partition by a.tn,a.d,b.tn,b.d) same
          from k a join k b on a.wn=b.wn and a.ln=b.ln and a.sc=b.sc and a.rd=b.rd and a.cid<b.cid
            and b.d-a.d between 0 and 45 and a.sc not in ('','WO')
          join s x on x.tn=a.tn and x.d=a.d join s y on y.tn=b.tn and y.d=b.d)
        select case when n1>=n2 then c2 else c1 end from t where (same>=4 and same>=0.5*least(n1,n2)) or d2-d1<=7""")


def _years(first, last, day):
    """Years between a day and a time of activity, 0 inside it."""
    return max((first - day).days, (day - last).days, 0) / 365.25


def _assign(pool, days):
    """Give each day of one name to a person: {day: id, or None for somebody new}.

    pool: {id: (birth date or None, first and last match in the archive, number of matches there)}
    days: {day: tournaments and opponents of that day}

    A name can be two people a generation apart, so a person must have a possible age (11-70) at that
    date, or, without a birth date, be active in the archive within 15 years of it. If several fit, the
    one with the best support gets the match.

    The archive starts in 1968, so 15 years before it a career would be cut in 1953. The days that are left
    therefore go to the person whose matches, with the ones just given, are at most 5 years away. After a longer
    break, such as the war, they must also have played the same tournaments or opponents.
    """
    near = {pid: [first, last] for pid, (_, first, last, _) in pool.items() if first}      # activity without a long break
    out, left = {}, []
    for day in sorted(days, key=lambda d: (min((_years(*x[1:3], d) for x in pool.values() if x[1]), default=0), d)):
        best = None
        for pid, (dob, first, last, n) in pool.items():
            age = (day - dob).days / 365.25 if dob else None
            if (age is not None and not 11 <= age <= 70) or (age is None and first and _years(first, last, day) > 15):
                continue
            close = pid in near and _years(*near[pid], day) <= 5
            score = (close, age is not None and 14 <= age <= 45, age is not None, n, pid)
            if best is None or score > best[0]:
                best = (score, pid)
        out[day] = best and best[1]
        if not best:
            left.append(day)
        elif best[0][0]:
            span = near[best[1]]
            span[:] = min(span[0], day), max(span[1], day)

    theirs = {pid: [d for d in (first, last, *(d for d in days if out[d] == pid)) if d] for pid, (dob, first, last, _) in pool.items() if not dob}
    spells = []
    for day in sorted(left, reverse=True):
        if spells and _years(day, day, spells[-1][-1]) <= 5:
            spells[-1].append(day)
        else:
            spells.append([day])
    for spell in spells:
        traces = set().union(*(days[d] for d in spell))
        fits = []
        for pid, dates in theirs.items():
            gap = min((_years(min(dates), max(dates), d) for d in spell), default=99) if dates else 99
            shared = len(traces & set().union(*(days.get(d, ()) for d in dates)))
            if gap <= 5 or gap <= 15 and shared:
                fits.append((shared, -gap, pid))
        if fits:
            pid = max(fits)[2]
            theirs[pid] += spell
            out.update(dict.fromkeys(spell, pid))
    return out


def _identify(con, tour):
    """Find the archive id behind each legacy name and date. If none fits, the name becomes a new id: tour letter + L + name."""
    pool = {}
    for pid, name, dob, first, last, n in con.execute(f"""
            with act as (select id, any_value(name) name, min(start) f, max(start) l, count(*) n from
              (select winner_id id,winner_name name,start from archive_{tour}
               union all select loser_id,loser_name,start from archive_{tour}) group by 1),
            p as (select distinct p.tour||coalesce(a.canonical_id,p.player_id) id, coalesce(a.canonical_id,p.player_id) cid,
                concat_ws(' ',name_first,name_last) name
              from raw_players p left join player_alias a on a.tour=p.tour and a.alias_id=p.player_id where p.tour='{tour}')
            select p.id, p.name, b.dob, act.f, act.l, act.n from p
              left join birthdate b on b.tour='{tour}' and b.player_id=p.cid left join act on act.id=p.id
            union all select id, name, null, f, l, n from act where id like '{tour}N%'""").fetchall():
        pool.setdefault(key(name), {})[pid] = (dob, first, last, n or 0)

    # Slams and team events say nothing about who somebody is: everybody plays there.
    rows = con.execute(f"""select n, d, count(*), list(distinct o)||list(distinct tn) filter(tn not in ({', '.join(f"'{x}'" for x in [*SLAMS, *SLAMS.values(), 'Wimbledon'])}) and tn not like '%Cup%')
        from (select wp n, d, lp o, tn from k union all select lp, d, wp, tn from k) group by 1,2""").fetchall()
    days = {}
    for name, day, _, traces in rows:
        days.setdefault(key(name), {}).setdefault(day, set()).update(traces or ())
    ids = {name: _assign(pool.get(name, {}), when) for name, when in days.items()}
    out, how = [], {"archive": 0, "new": 0}
    for name, day, n, _ in rows:
        found = ids[key(name)][day]
        out.append((name, day, found or f"{tour}L-{slug(name) or 'unknown'}"))
        how["archive" if found else "new"] += n
    con.register("who_arrow", pa.table({"n": [o[0] for o in out], "d": pa.array([o[1] for o in out], pa.date32()),
                                        "id": [o[2] for o in out]}))
    con.execute("create or replace temp table who as select * from who_arrow")
    con.unregister("who_arrow")
    return how


def add(con, tour):
    """Create legacy_{tour} in the wide layout. Returns counts for the build report."""
    _macros(con)
    _load(con, tour)
    _select(con, tour)
    _dedupe(con)
    for day, wrong, right, opponents in NAMESAKES if tour == "W" else ():
        for me, you in (("wp", "lp"), ("lp", "wp")):
            con.execute(f"update k set {me}='{right}' where d='{day}' and tn='Roland Garros' and {me}='{wrong}' and {you} in {opponents}")
    how = _identify(con, tour)
    slams = " ".join(f"when '{a}' then '{b}'" for a, b in SLAMS.items())
    have = {
        "tour": f"'{tour}'", "src": "k.src", "event_id": "ev.event_id", "raw_id": "ev.event_id", "draw": "'M'",
        "season": "year(k.d+interval 7 day)", "raw_name": f"case k.tn {slams} else k.tn end",
        "raw_level": f"""case when k.d>='1971-01-01' and ev.n<16 then 'E' when k.tn ~* 'Olympic' then 'O'
            when k.tn ~* '^(Fed Cup|Wightman Cup)' then 'D' when k.tn ~* '(Exho|Test Match)' then 'E'
            when {'true' if tour == 'W' else 'false'} and (k.tn in ('Wimbledon','US National Championships','Roland Garros','Australian Championships')
              or k.tn='French Championships' and k.d>='1925-01-01') then 'G' else 'A' end""",
        "start": "k.d", "surface": "k.surf", "draw_size": "null::int", "match_num": "k.cid::int", "round": "k.rd",
        "best_of": "num(k.best_of)", "score": "nullif(k.score,'')",
        "winner_id": "w.id", "loser_id": "l.id", "winner_name": "k.wp", "loser_name": "k.lp",
    }
    cols = ", ".join(f"{have.get(c, 'null')} as {c}" for c in WIDE)
    con.execute(f"""create or replace table legacy_{tour} as
        with ev as (select tn, d, count(*) n, '{tour}'||year(d)||'-L-'||strftime(d,'%m%d')||'-'
            ||replace(nm(tn),' ','-') event_id from k group by 1,2)
        select {cols} from k join ev using(tn,d) join who w on w.n=k.wp and w.d=k.d
        join who l on l.n=k.lp and l.d=k.d where w.id<>l.id""")
    # Slam rows of 1968-79 are matches missing inside an event the archive already has.
    con.execute(f"""update legacy_{tour} g set event_id=a.event_id, raw_id=a.raw_id from
        (select distinct season, raw_name, event_id, raw_id from archive_{tour} where raw_level='G' and draw='M') a
        where g.src='legacy-gap' and g.raw_level='G' and a.season=g.season and a.raw_name=g.raw_name""")
    n = dict(con.execute(f"select src,count(*) from legacy_{tour} group by 1").fetchall())
    return {"rows": n, "player slots by id source": how}
