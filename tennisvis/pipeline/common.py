"""The shared match layout and the helpers every pipeline step uses.

"Wide" means one row per match, with the winner's and the loser's values side by side.
"""

from pathlib import Path

import duckdb

from ..config import RAW

MAPS = Path(__file__).parent / "maps"

# short name -> column name in the source files (after the w_ / l_ prefix)
STATS = {
    "ace": "ace", "df": "df", "svpt": "svpt", "first_in": "1stIn", "first_won": "1stWon",
    "second_won": "2ndWon", "sv_games": "SvGms", "bp_saved": "bpSaved", "bp_faced": "bpFaced",
}
SIDES = {"w": "winner", "l": "loser"}

WIDE = [
    "tour", "src", "event_id", "raw_id", "draw", "season", "raw_name", "raw_level", "start", "played",
    "surface", "indoor", "draw_size", "match_num", "round",
    "winner_id", "loser_id", "winner_name", "loser_name", "score", "best_of", "minutes",
    "winner_seed", "loser_seed", "winner_entry", "loser_entry", "winner_rank", "loser_rank",
    "winner_points", "loser_points",
    *[f"{s}_{k}" for s in SIDES for k in STATS],
]

ROUND_ORDER = {
    "PR": 0, "Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "Q5": 5, "ER": 6, "RR": 7, "R128": 8, "R64": 9, "R32": 10,
    "R16": 11, "QF": 12, "SF": 13, "BR": 14, "AF": 15, "F": 16,
}


def connect(threads=4, memory="3GB"):
    spill = RAW / "_spill"      # not the system's folder for temporary files: on some hosts that is memory
    RAW.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(config={"threads": threads, "memory_limit": memory, "temp_directory": spill.as_posix()})
    con.execute("set preserve_insertion_order=false")
    # Event key of a tour event: year + tournament number without leading zeros.
    con.execute("create or replace macro tnum(id) as ltrim(split_part(id,'-',2),'0')")
    # Davis Cup ties are numbered differently by each source, so key them by year, countries and stage.
    con.execute(r"""create or replace macro tie_key(id) as left(id,4)||'-DC-'
        ||array_to_string(list_sort(regexp_extract_all(regexp_extract(id,'([A-Z]{3}-[A-Z]{3})-\d+$',1),'[A-Z]{3}')),'-')
        ||'-'||regexp_replace(regexp_extract(id,'DC-\d{4}-(.*)-[A-Z]{3}-[A-Z]{3}-\d+$',1),'-(M|R1)$','')""")
    con.execute(r"""create or replace macro men_key(id) as case
        when id='2025-2871' then '2025-9475'
        when regexp_matches(id,'DC-\d{4}-.*-[A-Z]{3}-[A-Z]{3}-\d+$') then tie_key(id)
        when regexp_matches(id,'^\d{4}-\d+$') then left(id,4)||'-'||tnum(id) else id end""")
    con.execute("create or replace macro num(x) as try_cast(try_cast(x as double) as int)")
    con.execute(r"""create or replace macro ymd(x) as try_strptime(x::varchar,'%Y%m%d')::date""")
    con.execute("create or replace macro is_walkover(s) as coalesce(regexp_matches(upper(s),'W/?O|WALKOVER'),false)")
    order = " ".join(f"when '{r}' then {n}" for r, n in ROUND_ORDER.items())
    con.execute(f"create or replace macro round_no(r) as case r {order} else 6 end")
    return con


def read(files, **options):
    """SQL that reads CSV files with every column as text."""
    files = [files] if isinstance(files, (str, Path)) else files
    listing = "[" + ",".join(f"'{Path(f).as_posix()}'" for f in files) + "]"
    extra = "".join(f",{k}={v}" for k, v in options.items())
    return f"read_csv({listing},header=true,all_varchar=true,union_by_name=true,filename=true{extra})"


def source_columns():
    """Match columns shared by the archive and TennisMyLife, renamed and typed."""
    stats = [f"num({s}_{col}) {s}_{name}" for s in SIDES for name, col in STATS.items()]
    return ", ".join([
        "tourney_id raw_id", "trim(tourney_name) raw_name", "tourney_level raw_level", "ymd(tourney_date) start",
        "case when lower(surface) in ('hard','clay','grass','carpet') then upper(surface[1])||lower(surface[2:]) end surface",
        "num(draw_size) draw_size", "num(match_num) match_num", "upper(round) round",
        "nullif(nullif(nullif(nullif(trim(replace(score,chr(160),' ')),''),'&nbsp;'),'UNK'),'NA') score", "num(best_of) best_of", "nullif(num(minutes),0) as minutes",
        *[f"nullif(trim({w}_{c}),'') {w}_{c}" for w in SIDES.values() for c in ("id", "name", "seed")],
        *[f"upper(nullif(trim({w}_entry),'')) {w}_entry" for w in SIDES.values()],
        *[f"num({w}_rank) {w}_rank, num({w}_rank_points) {w}_points" for w in SIDES.values()],
        *stats,
    ])


def load_maps(con):
    for name in ("player_alias", "player_moves", "player_fixes", "tml_players", "men_series", "event_names", "finals_patch"):
        con.execute(f"create or replace table {name} as select * from {read(MAPS / (name + '.csv'))}")
        if name != "men_series":
            wrong = con.execute(f"select distinct tour from {name} where tour is null or tour not in ('M','W')").fetchall()
            if wrong:
                raise ValueError(f"{name}.csv: tour must be M or W, found {wrong}")


