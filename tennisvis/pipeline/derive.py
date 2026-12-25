"""Step 4: from match rows to the tables the site reads.

apps     one row per player per match, sorted by player, so one player's career is one quick read
events   one row per tournament edition, with champion and runner-up
ratings  Elo state per player and surface
seasons  totals per player, season, surface and tier, for the leaderboards
"""

import numpy as np
import pandas as pd
import pyarrow as pa

from .. import elo
from .common import STATS
from .scores import parse

RATED_SURFACES = ["Hard", "Clay", "Grass"]
PART = 20       # times 2,048 matches are rated at once, about a season. All together would take more memory with every year


def patch_finals(con, tour, wide):
    """Make round F the match that decided the title, for the early Slams.

    Until about 1921 the winner of the draw (the "all-comers final", AF) still had to beat the
    defending champion. The archive marks that match CR. A few deciding matches are missing from
    every source and come from finals_patch.csv.
    """
    con.execute(f"""update {wide} set round=case round when 'CR' then 'F' else 'AF' end
        where round in ('F','CR') and event_id in (select event_id from {wide} where round='CR')""")
    con.execute(f"""create or replace temp table fix as select p.*, e.event_id from finals_patch p join events e
        on e.tour=p.tour and e.season=p.season::int and e.name=p.tournament and e.tier='G' where p.tour='{tour}'""")
    con.execute(f"update {wide} set round='AF' where round='F' and event_id in (select event_id from fix where relabel_final='1')")
    con.execute(f"""insert into {wide} by name
        select distinct on (w.event_id) w.tour, w.src, w.event_id, w.raw_id, w.draw, w.season, w.raw_name, w.raw_level, w.start, w.surface,
          999 match_num, 'F' round, f.tour||f.winner_id winner_id, f.tour||f.loser_id loser_id, f.winner winner_name, f.loser loser_name,
          f.score, f.best_of::int best_of from fix f join {wide} w using(event_id)""")
    return con.execute("select count(*) from fix").fetchone()[0]


def _codes(*columns):
    values, codes = np.unique(np.concatenate([np.asarray(c, dtype=str) for c in columns]), return_inverse=True)
    n = len(columns[0])
    return values, [codes[i * n:(i + 1) * n] for i in range(len(columns))]


def rate(con, wide, state=None):
    """Run Elo over all rated matches of `wide`. Returns the new state: {surface: {player: (rating, played, peak, peak day, last day)}}."""
    state = {k: dict(v) for k, v in (state or {}).items()}
    con.execute("create or replace temp table elo_rows (rid bigint, elo_w int2, elo_l int2, new_w int2, new_l int2)")
    matches = con.cursor().execute(f"""select rowid rid, winner_id w, loser_id l, surface s, coalesce(played,start) d from {wide}
        where not is_walkover(score) and event_id not in (select event_id from events where tier in ('E','J'))
        order by start, draw<>'Q', event_id, round_no(round), played, match_num""")
    while len(part := matches.fetch_df_chunk(PART)):
        _rate(con, part, state)
    return state


def _rate(con, m, state):
    """Go on with the next matches."""
    for surface in ["All", *RATED_SURFACES]:
        g = m if surface == "All" else m[m.s == surface]
        if g.empty:
            continue
        ids, (w, lo) = _codes(g.w, g.l)
        old = state.setdefault(surface, {})
        start = ([old[i][0] if i in old else elo.START for i in ids], [old[i][1] if i in old else 0 for i in ids])
        bw, bl, (rating, played) = elo.run(w, lo, len(ids), start)
        # The rating after a match is the rating before the player's next one, or the final rating.
        who = np.concatenate([w, lo])
        order = np.lexsort((np.concatenate([np.arange(len(w))] * 2), who))
        before = np.concatenate([bw, bl])[order]
        who = who[order]
        after = np.append(before[1:], 0.0)
        last = np.append(who[1:] != who[:-1], True)
        after[last] = np.asarray(rating)[who[last]]
        days = np.concatenate([g.d.values, g.d.values])[order]
        best = pd.DataFrame({"who": who, "r": after, "d": days, "n": pd.Series(who).groupby(who).cumcount().values})
        best["n"] += np.asarray(start[1])[who]
        ripe = best[best.n >= 20]                # a peak needs at least 20 matches behind it
        top = ripe.loc[ripe.groupby("who").r.idxmax()].set_index("who")
        peaks = dict(zip(top.index, zip(top.r, top.d, strict=True), strict=True))
        for i, (pid, latest) in enumerate(zip(ids, best.groupby("who").d.max(), strict=True)):
            prev = old.get(pid)
            peak, day = peaks.get(i, (None, None))
            if prev and prev[2] is not None and (peak is None or prev[2] >= peak):
                peak, day = prev[2], prev[3]
            old[pid] = (rating[i], played[i], peak, day, max(latest, pd.Timestamp(prev[4])) if prev else latest)
        if surface == "All":
            back = np.empty_like(after)
            back[order] = after
            n = len(w)
            con.register("elo_arrow", pa.table({"rid": m.rid.values, "elo_w": np.rint(bw).astype("int16"), "elo_l": np.rint(bl).astype("int16"),
                                                "new_w": np.rint(back[:n]).astype("int16"), "new_l": np.rint(back[n:]).astype("int16")}))
            con.execute("insert into elo_rows select * from elo_arrow")
            con.unregister("elo_arrow")


def state_table(state):
    rows = [(s, p, *v) for s, players in state.items() for p, v in players.items()]
    cols = list(zip(*rows, strict=True))
    day = [None if v is None or pd.isna(v) else pd.Timestamp(v).date() for v in cols[5]]
    return pa.table({"surface": cols[0], "player_id": cols[1], "rating": pa.array(cols[2], pa.float64()), "played": pa.array(cols[3], pa.int32()),
                     "peak": pa.array(cols[4], pa.float64()), "peak_date": pa.array(day, pa.date32()),
                     "last_date": pa.array([pd.Timestamp(v).date() for v in cols[6]], pa.date32())})


def read_state(con, table):
    state = {}
    for s, p, r, n, peak, day, last in con.execute(f"select surface,player_id,rating,played,peak,peak_date,last_date from {table}").fetchall():
        state.setdefault(s, {})[p] = (r, n, peak, day, last)
    return state


def apps(con, wide, out):
    """Create the one-row-per-player-per-match table."""
    scores = [r[0] for r in con.execute(f"select distinct score from {wide} where score is not null").fetchall()]
    parsed = list(zip(*[parse(s) for s in scores], strict=True)) if scores else [()] * 7
    con.register("score_arrow", pa.table({"score": pa.array(scores, pa.string()), "status": pa.array(parsed[0], pa.string()),
                                          **{k: pa.array(v, pa.int16()) for k, v in zip(("sw", "sl", "gw", "gl", "tw", "tl"), parsed[1:], strict=True)}}))
    con.execute("create or replace temp table score_parts as select * from score_arrow")
    con.unregister("score_arrow")

    def side(me, you, won):
        a, b = ("w", "l") if won else ("l", "w")
        own = ", ".join(f"m.{me[0]}_{k}::int2 as {k}" for k in STATS)
        theirs = ", ".join(f"m.{you[0]}_{k}::int2 as opp_{k}" for k in STATS)
        return f"""select m.{me}_id player_id, m.{you}_id opp_id, {str(won).lower()} won, m.event_id, m.season::int2 season, m.start, m.played,
            m.round, round_no(m.round)::int1 round_no, coalesce(m.surface,e.surface) surface, e.tier, m.score, coalesce(p.status,'?') status,
            m.best_of::int1 best_of, m.minutes::int2 as minutes, m.match_num, m.{me}_seed seed, m.{you}_seed opp_seed, m.{me}_entry entry, m.{you}_entry opp_entry,
            m.{me}_rank rank, m.{you}_rank opp_rank, r.elo_{a} elo, r.elo_{b} opp_elo, r.new_{a} elo_after,
            p.s{a} sets, p.s{b} opp_sets, p.g{a} games, p.g{b} opp_games, p.t{a} breakers, p.t{b} opp_breakers, {own}, {theirs}
          from {wide} m join events e using(event_id) left join elo_rows r on r.rid=m.rowid left join score_parts p on p.score=m.score"""
    con.execute(f"create or replace table {out} as {side('winner', 'loser', True)}")
    con.execute(f"insert into {out} {side('loser', 'winner', False)}")


def champions(con, wide):
    """Attach champion and runner-up to `events`. Team events have no single champion."""
    con.execute(f"""create or replace table events as
        select e.* exclude(src), f.winner_id champion_id, f.loser_id finalist_id, f.score final_score, e.src
        from events e left join (select event_id, winner_id, loser_id, score from {wide} where round='F'
          qualify row_number() over(partition by event_id order by match_num desc)=1) f
          on f.event_id=e.event_id and e.tier not in ('D','Q')""")
    # The 1971 Masters was a round robin without a final.
    con.execute("""update events set champion_id=(select 'M'||player_id from raw_players where tour='M' and name_first='Ilie' and name_last='Nastase')
        where event_id='M1971-605'""")


def seasons(con, apps_table, out):
    """Totals behind the leaderboards. Walkovers count neither as wins nor as losses."""
    sums = ", ".join(f"sum({k})::int {k}, sum(opp_{k})::int opp_{k}" for k in STATS)
    begin = f"create or replace table {out} as"
    for year, in con.execute(f"select distinct season from {apps_table} order by 1").fetchall():        # all at once would take more memory every year
        con.execute(f"""{begin}
        with e as (select * from events where counts and season={year}),
        t as (select champion_id player_id, season, surface, tier, count(*) titles from e where champion_id is not null group by all),
        f as (select p player_id, season, surface, tier, count(*) finals from
          (select champion_id p,* from e where final_score is not null union all select finalist_id,* from e where final_score is not null) group by all),
        a as (select player_id, season, coalesce(surface,'?') surface, tier, sum((won and status<>'W/O')::int)::int wins, sum((not won and status<>'W/O')::int)::int losses,
            sum((won and status<>'W/O' and opp_rank<=10)::int)::int top10_wins, sum((not won and status<>'W/O' and opp_rank<=10)::int)::int top10_losses,
            sum((sets>opp_sets and opp_sets=0 and status='' and won)::int)::int straight,
            sum((status='' and best_of=3 and sets+opp_sets=3 or status='' and best_of=5 and sets+opp_sets=5)::int)::int deciders,
            sum((won and (status='' and best_of=3 and sets+opp_sets=3 or status='' and best_of=5 and sets+opp_sets=5))::int)::int deciders_won,
            sum(breakers)::int breakers, sum(opp_breakers)::int opp_breakers, sum(minutes)::int as minutes,
            sum((svpt>0)::int)::int served, {sums}
          from {apps_table} where season={year} group by player_id, season, surface, tier)
        select a.*, coalesce(t.titles,0)::int titles, coalesce(f.finals,0)::int finals from a
          left join t on t.player_id=a.player_id and t.season=a.season and coalesce(t.surface,'?')=a.surface and t.tier=a.tier
          left join f on f.player_id=a.player_id and f.season=a.season and coalesce(f.surface,'?')=a.surface and f.tier=a.tier""")
        begin = f"insert into {out}"
