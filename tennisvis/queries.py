"""Every question the pages ask of the data. Pages never write SQL themselves."""

import datetime as dt
import re
import unicodedata
from functools import lru_cache, partial, wraps
from threading import Lock

import pandas as pd

from . import db, live

TOUR = ("G", "F", "M", "O", "500", "250", "T", "D")     # tour-level matches, as counted in official records
TITLES = TOUR[:-1]                                      # of these a title counts: all but the events of national teams
PRO = (*TOUR, "Q", "C", "I")                            # all professional levels: also qualifying, Challengers and ITF, but no exhibitions and no juniors
BIG = ("G", "F", "M", "O")                              # the titles TennisVis has always counted
OPEN_ERA = dt.date(1968, 4, 22)
SLAMS = ("Australian Open", "Roland Garros", "Wimbledon", "US Open")
GROUPS = {
    "Big2": ("M104925", "M104745"), "Big3": ("M104925", "M104745", "M103819"), "Big4": ("M104925", "M104745", "M103819", "M104918"),
}
TOPS = {f"Top{n}": n for n in (10, 20, 30, 40, 50, 100)}


def frozen(x):
    """Lists, also nested ones, as tuples: only those can be cache keys."""
    return tuple(map(frozen, x)) if isinstance(x, (list, tuple)) else x


class Once:
    """One result, worked out by the first caller while others who want the same wait for it."""

    def __init__(self):
        self.lock, self.done, self.value = Lock(), False, None

    def get(self, work):
        with self.lock:
            if not self.done:
                self.value, self.done = work(), True
            return self.value


def cached(fn=None, *, keep=32):
    """Remember the last `keep` results until the data changes. Callers must not modify what they get.
    Lists are passed on as tuples. Whole answers are kept by tennisvis/answers.py, as bytes: a page as Python objects takes up to 2 MB, so callbacks remember only one or two."""
    if fn is None:
        return partial(cached, keep=keep)
    slots = lru_cache(maxsize=keep)(lambda *key: Once())
    seen = None

    @wraps(fn)
    def outer(*args, **kwargs):
        nonlocal seen
        args, version = tuple(map(frozen, args)), db.current().version
        if version != seen:         # new data: free the memory of the old results
            slots.cache_clear()
            seen = version
        return slots(version, args, tuple(sorted(kwargs.items()))).get(lambda: fn(*args, **kwargs))
    outer.cache_clear = slots.cache_clear
    return outer


def _marks(values):
    return ",".join("?" * len(values))


def _named(rows, **columns):
    """Rows with something about their players: name="opp_id.name" adds the name of the player in opp_id. The database would first build
    a table of all 94,000 players for every join, which takes 15 MB or more and longer than asking for the few that are needed."""
    columns = {new: asked.split(".") for new, asked in columns.items()}
    ids = {r[key] for r in rows for key, _ in columns.values()} - {None}
    who = {r["player_id"]: r for r in db.rows("select player_id, name, ioc from players where player_id in (select unnest(?::text[]))", list(ids))}
    return [r | {new: who[r[key]][what] if r[key] in who else None for new, (key, what) in columns.items()} for r in rows]


# ---- players ----

_TYPED = str.maketrans({"-": " ", "'": "", "’": "", "‘": "", "`": "", "´": ""})
_NAME = "' ' || strip_accents(lower(translate(name,'-''’',' '))) || ' ' n"


@cached
def _typed(text):
    """How to look for a typed text: the SQL for one word, and the words to be found anywhere, at the beginning of a name and as a whole name.
    If no man and no woman has the words in their name, a word may run over several names: "xinyu wang" is Xin Yu Wang here."""
    words, one = text[:80].translate(_TYPED).split(), "contains(n, strip_accents(lower(?)))"
    if not words or db.rows(f"select 1 from (select {_NAME} from players) where {' and '.join([one] * len(words))} limit 1", *words):
        return one, words, [f" {w}" for w in words], [f" {w} " for w in words]
    plain = ["".join(c for c in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(c)) for w in words]
    joined = [" " + " ?".join(map(re.escape, w)) for w in plain]
    return "regexp_matches(n, ?)", joined, joined, [f"{w} " for w in joined]


@cached
def search(text="", tour=None, limit=40):
    """Players whose name contains every typed word. Accents do not matter. First those with a name that begins with each word, the best known on top,
    where a whole name counts ten times: "wu" finds Yibing Wu before Bart Wuyts, and "will" still finds Serena Williams before a Will nobody knows."""
    one, inside, begins, whole = _typed(text)
    has = [one] * len(inside)
    return db.rows(f"""select player_id, tour, name, ioc, first_season, last_season from (select *, {_NAME} from players)
        where {" and ".join([*has, "(?::text is null or tour=?)"])}
        order by {" and ".join(has) + " desc, " if has else ""}weight * 10 ** ({" + ".join(f"{h}::int" for h in has) or 0}) desc nulls last, name, player_id limit ?""",
                   *inside, tour, tour, *begins, *whole, limit)


OTHER_NAMES = {"french open": "roland garros", "montreal": "canad", "toronto": "canad", "tour finals": "finals", "masters cup": "atp finals"}


def find_events(text, limit=4):
    """Tournaments whose name has a word beginning with each typed word: [{tour, name, first, last}]. The biggest first, men and women in turn."""
    def words(s):
        return s.lower().replace("'", "").replace("’", "").replace("-", " ").split()
    typed = " ".join(words(text))
    wanted = words(next((v for k, v in OTHER_NAMES.items() if len(typed) > 3 and k.startswith(typed)), typed))
    if len(typed) < 3:
        return []
    found = [(i, tour, r) for tour in "MW" for i, r in enumerate(tournaments(tour)) if all(any(w.startswith(x) for w in words(r["name"])) for x in wanted)]
    return [{"tour": tour, "name": r["name"], "first": r["first"], "last": r["last"]} for _, tour, r in sorted(found, key=lambda f: f[:2])[:limit]]


@cached(keep=8)       # up to 150 KB each, and every typed text is one
def people(tour, country=None, active=True, order="rank", text="", limit=25):
    """The list of all players, or of those with a match in the year before the newest result or a place on the newest ranking list. Typed words work as in search().
    order: rank, elo, titles or slams. Those who play now are ordered by today's ranking and Elo, everyone by their best. In each row `found` counts all who fit."""
    (one, inside, begins, _), rank, elo = _typed(text), *(("rank_now", "elo") if active else ("best_rank", "elo_peak"))
    by = {"rank": f"{rank} nulls last", "elo": f"{elo} desc nulls last", "titles": "titles desc, slams desc", "slams": "slams desc, titles desc"}[order]
    has = [one] * len(inside)
    return db.rows(f"""with newest as (select player_id, kind from estimates where date=(select max(date) from estimates) and date>(select max(date) from top where tour='M')),
          named as (select *, {_NAME} from players where tour=? and (?::text is null or ioc=?) and (not ? or last_date>=? or rank_now is not null))
        select player_id, name, tour, ioc, first_season, last_season, slams, titles, {rank} rank, case when {active} then coalesce(kind, rank_kind) end kind, {elo} elo, count(*) over() found
        from named left join newest using(player_id) where {" and ".join(["true", *has])}
        order by {"".join(f"{h} desc, " for h in has)}{by}, weight desc nulls last, name, player_id limit ?""",
                   tour, country, country, active, year_before(tour), *inside, *begins, limit)


def year_before(tour):
    """One year before the newest result."""
    return dt.date.fromisoformat(live.newest(tour)) - dt.timedelta(days=365)


def recent(p):
    """Had a match in the year before the newest result, so their Elo rating is of today."""
    return bool(p["last_date"]) and p["last_date"] >= year_before(p["tour"])


def playing(p):
    """Plays now, as in the list of all players: had a match in that year, or stands on the newest ranking list."""
    return recent(p) or p["rank_now"] is not None


@cached
def countries():
    """The codes of all countries that players come from."""
    return [r["ioc"] for r in db.rows("select distinct ioc from players where ioc is not null")]


@cached(keep=128)
def player(pid):
    found = db.rows("select * from players where player_id=?", pid)
    return found[0] if found else None


def players(ids):
    """{id: row} in the order given, skipping unknown ids."""
    got = {i: player(i) for i in dict.fromkeys(ids or [])}
    return {i: r for i, r in got.items() if r}


@cached
def ratings(pid):
    """{surface: row}; 'All' is the overall rating."""
    return {r["surface"]: r for r in db.rows("select surface, rating, played, last_date from ratings where player_id=?", pid)}


@cached
def rank_history(pid):
    """Weekly ranks as a frame with date, rank, kind. Estimated men's lists stand where there is no official one."""
    return db.frame("""select date, rank, 'official' kind from ranks where player_id=?
        union all select date, rank, kind from estimates where player_id=? order by date""", pid, pid)


# The score of two players, wherever the site shows it: does this meeting count? Walkovers, exhibitions and juniors never do. For women every professional match counts,
# as with the WTA. For men only matches at tour level count, as with the ATP. If two men never met there, all their professional matches do.
_SCORED = f"""(a.status<>'W/O' and a.tier in {PRO} and (a.tier in {TOUR} or a.player_id like 'W%'
    or not bool_or(a.status<>'W/O' and a.tier in {TOUR}) over(partition by a.player_id, a.opp_id)))"""


@cached(keep=12)       # up to 1 MB each
def career(pid):
    """Every match of one player with opponent and event, oldest first. `scored`: it counts in the score against this opponent, as in _SCORED.
    `title`: it won a title, as counted on every page. A round called F can have several matches, and some events do not count. Without a final
    (the Tour Finals of 1971) it is the champion's last match there."""
    data = db.current()
    f = data.frame("select * from apps where player_id=? order by start, round_no, match_num, event_id, opp_id", [pid])
    # Three small questions: as one with joins it takes 60 MB, and two visitors can ask at the same time.
    e = data.frame("""select event_id, name event, label, counts, champion_id, finalist_id from events
        where event_id in (select unnest(?::text[]))""", [f.event_id.unique().tolist()]).set_index("event_id").reindex(f.event_id).reset_index(drop=True)
    o = data.frame("select player_id, name opp_name, ioc opp_ioc from players where player_id in (select unnest(?::text[]))",
                 [f.opp_id.unique().tolist()]).set_index("player_id").reindex(f.opp_id).reset_index(drop=True)
    final = ((e.champion_id == pid) | (e.finalist_id == pid)) & ((e.champion_id == f.opp_id) | (e.finalist_id == f.opp_id))
    e["counts"] = e.counts & ((f["round"] != "F") | final)
    last = (e.champion_id == pid) & e.finalist_id.isna() & ~f.event_id.duplicated(keep="last")
    f["title"] = e.counts & f.tier.isin(TITLES) & (f.won & (f["round"] == "F") | last)
    f = pd.concat([f, e.drop(columns=["champion_id", "finalist_id"]), o], axis=1)
    played = f.status != "W/O"
    tour = played & f.tier.isin(TOUR)
    f["scored"] = played & f.tier.isin(PRO) & (tour | pid.startswith("W") | ~f.opp_id.isin(f.opp_id[tour]))
    f["day"] = f.played.fillna(f.start)
    return f


@cached
def titles_of(pid):
    """Titles won, oldest first."""
    return db.rows("""select e.event_id, e.season, e.name, e.tier, e.label, e.surface, e.start, e.final_score, p.name finalist, e.finalist_id
        from events e left join players p on p.player_id=e.finalist_id where e.champion_id=? and e.counts order by e.start, e.event_id""", pid)


# ---- rankings ----

@cached
def list_dates(tour):
    return [r["date"] for r in db.rows("select date from top where tour=? union select date from estimates where tour=? order by 1", tour, tour)]


@cached
def official_end(tour):
    """The day of the newest official list."""
    return db.rows("select max(date) d from top where tour=?", tour)[0]["d"]


@cached
def guessed_weeks():
    """The first and the last day of each row of estimated men's lists between two official ones, or after them."""
    return [(r["first"], r["last"]) for r in db.rows("""with o as (select distinct date from top where tour='M')
        select min(date) as first, max(date) as last from (select date, (select count(*) from o where o.date<e.date) n from (select distinct date from estimates) e) group by n order by 1""")]


def nearest_list(tour, day):
    """The last ranking list on or before a date."""
    dates = list_dates(tour)
    return max((d for d in dates if d <= day), default=dates[0])


@cached
def ranking(tour, day, top=100):
    """One list with player details."""
    return db.rows("""select t.rank, t.points, t.kind, p.player_id, p.name, p.ioc, p.dob, p.elo from
        (select player_id, rank, points, 'official' kind from top where tour=? and date=? union all
         select player_id, rank, points, kind from estimates where tour=? and date=?) t
        join players p using(player_id) where t.rank<=? order by t.rank, p.name""", tour, day, tour, day, top)


@cached
def weeks_at_top(tour, first=1900, last=2100):
    """Weeks at No. 1 in these years, from 1973 (men) or 1987 (women): `official` ones, and those `guess`ed from estimated lists. Early lists were not weekly,
    so a list counts until the next one. The rankings were frozen from 23 March to 9 August (women) or 23 August (men) 2020."""
    thaw = dt.date(2020, 8, 24) if tour == "M" else dt.date(2020, 8, 10)
    return db.rows("""with lists as (select date, false est from top where tour=? group by 1 union all select date, true from estimates where tour=? group by 1),
            every as (select date, est, coalesce(lead(date) over(order by date), date+7) until from lists),
            spans as (select date as listed, greatest(date, make_date(?, 1, 1)) date, est, least(until, make_date(?, 1, 1)) until from every),
            leaders as (select player_id, date as listed from top where tour=? and rank=1 union all select player_id, date from estimates where tour=? and rank=1),
            led as (select player_id, date, est, (until-date)/7.0
              - case when date<=date '2020-03-23' and until>date '2020-03-23' then (least(until, ?)-date '2020-03-23')/7.0
                     when date>date '2020-03-23' and date<? then (least(until, ?)-date)/7.0 else 0 end n from leaders join spans using(listed) where until>date)
        select player_id, p.name, p.ioc, coalesce(round(sum(n) filter(not est)), 0)::int official, coalesce(round(sum(n) filter(est)), 0)::int guess,
          official + guess n, min(date) since, max(date) until from led join players p using(player_id) group by 1,2,3 having round(sum(led.n))>0 order by sum(led.n) desc""",
                   tour, tour, first, last + 1, tour, tour, thaw, thaw, thaw)


# ---- titles and leaderboards ----

@cached
def slam_titles(tour, open_era=True):
    return _named(db.rows("""select champion_id player_id, name slam, season, start, final_score, finalist_id from events
        where tour=? and tier='G' and counts and champion_id is not null and start>=? order by start, name""", tour, OPEN_ERA if open_era else dt.date(1800, 1, 1)),
                  name="player_id.name", ioc="player_id.ioc", finalist="finalist_id.name")


BOARDS = {
    "wins": ("Match wins", "sum(wins)", "{:,.0f}", None),
    "win_pct": ("Win percentage", "100.0*sum(wins)/sum(wins+losses)", "{:.1f}%", "sum(wins+losses)"),
    "top10": ("Wins over Top 10 players", "sum(top10_wins)", "{:,.0f}", None),
    "titles": ("Titles", "sum(titles)", "{:,.0f}", None),
    "finals": ("Finals played", "sum(finals)", "{:,.0f}", None),
    "deciders": ("Deciding sets won", "100.0*sum(deciders_won)/sum(deciders)", "{:.1f}%", "sum(deciders)"),
    "breakers": ("Tie-breaks won", "100.0*sum(breakers)/sum(breakers+opp_breakers)", "{:.1f}%", "sum(breakers+opp_breakers)"),
    "aces": ("Aces", "sum(ace)", "{:,.0f}", None),
    "ace_pct": ("Ace rate", "100.0*sum(ace)/sum(svpt)", "{:.1f}%", "sum(served)"),
    "hold": ("Service games held", "100.0*(1-sum(bp_faced-bp_saved)/sum(sv_games))", "{:.1f}%", "sum(served)"),
    "break": ("Return games won", "100.0*sum(opp_bp_faced-opp_bp_saved)/sum(opp_sv_games)", "{:.1f}%", "sum(served)"),
    "hours": ("Hours on court", "sum(minutes)/60.0", "{:,.0f}", None),
}


# ---- Elo ----

@cached
def elo_now(tour, surface="All", limit=100, days=365):
    """Current ratings of players with 20 rated matches, at least five of them in the last `days` days."""
    return db.rows("""with active as (select player_id from apps where season>=2025 and status<>'W/O' and player_id like ?
              and start >= (select max(last_date) from ratings) - ?::int group by 1 having count(*)>=5),
            r as materialized (select player_id, rating, peak, last_date from ratings
              where surface=? and played>=20 and player_id like ? and player_id in (select player_id from active) order by rating desc limit ?)
        select r.player_id, p.name, p.ioc, p.dob, r.rating, r.peak, r.last_date, p.rank_now, p.rank_kind
        from r join (select * from players where player_id in (select player_id from r)) p using(player_id) order by r.rating desc""", tour + "%", days, surface, tour + "%", limit)


@cached
def elo_peaks(tour, surface="All", limit=25):
    return db.rows("""select r.player_id, p.name, p.ioc, p.dob, r.peak, r.peak_date from ratings r join players p using(player_id)
        where p.tour=? and r.surface=? and r.peak is not null order by r.peak desc limit ?""", tour, surface, limit)


@cached
def favourites(tour, since):
    """How often the higher rated and the higher ranked player won, over the same tour matches: those where both players were ranked."""
    return db.rows(f"""select count(*) n, 100 * avg((elo>opp_elo)::int) filter(elo<>opp_elo) elo, 100 * avg((rank<opp_rank)::int) filter(rank<>opp_rank) rank
        from apps where won and player_id like ? and season>=? and tier in {TOUR} and status<>'W/O' and elo is not null and opp_elo is not null and rank is not null and opp_rank is not null""", tour + "%", since)[0]


def elo_chance(mine, theirs, tour, best_of=3):
    """Chance of winning from two ratings."""
    factor = live.meta()["calibration"].get(f"{tour}{best_of or 3}", live.meta()["calibration"][f"{tour}3"])["factor"]
    return 1 / (1 + 10 ** (-factor * (mine - theirs) / 400))


def win_chance(a, b, surface=None, best_of=3):
    """Chance that a beats b, from their Elo ratings scaled to fit results since 2015."""
    ra, rb = ratings(a), ratings(b)
    if "All" not in ra or "All" not in rb:
        return None
    gap = ra["All"]["rating"] - rb["All"]["rating"]
    if surface in ra and surface in rb:         # half overall, half this surface
        gap = (gap + ra[surface]["rating"] - rb[surface]["rating"]) / 2
    return elo_chance(gap, 0, a[0], best_of)


@cached
def rivalries(pairs):
    """{(a, b): (matches a won, matches b won)} for pairs of players with a meeting that counts."""
    ids = list(dict.fromkeys(p for two in pairs for p in two))
    found = {(r["player_id"], r["opp_id"]): (r["won"], r["lost"]) for r in db.rows(f"""select player_id, opp_id, sum(won::int)::int won, sum((not won)::int)::int lost from
        (select player_id, opp_id, won, {_SCORED} scored from apps a where player_id in ({_marks(ids)}) and opp_id in ({_marks(ids)})) where scored group by 1,2""", *ids, *ids)}
    return {two: found[two] for two in pairs if two in found}


# ---- tournaments ----

@cached
def tournaments(tour):
    """Tournaments with at least five editions, and those of the last two seasons. The biggest first."""
    return db.rows("""select name, count(*) n, min(season) first, max(season) last from events
        where tour=? and counts and champion_id is not null group by name having count(*)>=5 or max(season)>=(select max(season)-1 from events)
        order by case arg_max(tier,start) when 'G' then 1 when 'F' then 2 when 'M' then 3 when 'O' then 4 when '500' then 5 when '250' then 6 else 7 end, n desc, last desc, name""", tour)


@cached
def editions(tour, name):
    return _named(db.rows("""select event_id, season, start, surface, label, final_score, champion_id, finalist_id from events
        where tour=? and name=? and counts order by start desc, season desc""", tour, name), champion="champion_id.name", ioc="champion_id.ioc", finalist="finalist_id.name")


@cached
def newest_slam(tour):
    """The Grand Slam that ended last: {name, season}."""
    return db.rows("select name, season from events where tour=? and tier='G' and counts and champion_id is not null order by start desc limit 1", tour)[0]


@cached
def events_near(tour, day, surface, limit=4):
    """The tournaments within six weeks of a day, the closest first. Another surface counts like one week more."""
    return db.rows("""select e.name, e.season, e.start, e.surface, e.label, e.champion_id, p.name champion, p.ioc from events e join players p on p.player_id=e.champion_id
        where e.tour=? and e.counts and abs(e.start-?::date)<=42 order by abs(e.start-?::date) + case when e.surface=? then 0 else 7 end, e.draw_size desc, e.name limit ?""", tour, day, day, surface, limit)


@cached
def latest_champions(limit=8):
    return _named(db.rows("""select tour, name, label, season, start, final_score, champion_id, finalist_id from events
        where counts and season>=2025 and champion_id is not null
        order by start desc, case tier when 'G' then 1 when 'F' then 2 when 'M' then 3 else 4 end, name, tour limit ?""", limit),
                  champion="champion_id.name", ioc="champion_id.ioc", finalist="finalist_id.name")


@cached
def biggest_upsets(limit=8, days=120):
    """Recent tour wins that the Elo ratings thought least likely."""
    return _named(db.rows(f"""with a as materialized (select player_id, opp_id, elo, opp_elo, score, round, start, event_id, best_of from apps
            where won and season>=2025 and status='' and tier in ('G','F','M','O','500','250') and elo is not null and opp_elo is not null
              and start >= (select max(start) from events where tier in {TOUR}) - ?::int order by opp_elo-elo desc limit ?)
        select a.*, e.name event, e.label, e.season, left(a.player_id,1) tour from a join events e using(event_id) order by a.opp_elo-a.elo desc""", days, limit),
                  name="player_id.name", opp_name="opp_id.name")


# ---- match search ----

EVENT_GROUPS = {"GS": "Grand Slams", "1000": "1000 events", "Finals": "Tour Finals", "Olympics": "Olympics", "500": "500 events", "250": "250 events", "Team": "Team events"}
LEVELS = {"tour": TOUR, "pro": PRO}      # any other level: everything, also exhibitions and juniors
_GROUP_TIER = {"GS": "G", "1000": "M", "Finals": "F", "Olympics": "O", "500": "500", "250": "250", "Team": "D"}


def records(pid, opponent=None, surface=None, event=None, round_=None, result=None, streak=None, start=None, end=None, level="tour"):
    """Matches of a player that meet every condition, newest first. Works on the cached career, so it answers in milliseconds.
    A streak is a run among all matches, so with one the result does not matter."""
    f = career(pid)
    f = f[f.status != "W/O"] if streak else f
    if level in LEVELS:
        f = f[f.tier.isin(LEVELS[level])]
    if start:
        f = f[f.day >= start]
    if end:
        f = f[f.day <= end]
    if opponent in GROUPS:
        f = f[f.opp_id.isin(GROUPS[opponent])]
    elif opponent in TOPS:
        f = f[f.opp_rank <= TOPS[opponent]]
    elif opponent:
        f = f[f.opp_id == opponent]
    if surface:
        f = f[f.surface == surface]
    if event in _GROUP_TIER:
        f = f[f.tier == _GROUP_TIER[event]]
    elif event:
        f = f[f.event == event]
    if round_:
        f = f[finals(f) if round_ == "F" and not event else f["round"] == round_]
    if result and not streak:
        f = f[f.won == result.lower().endswith("win")]
        if result.startswith("Tie-break"):       # decided in a tie-break
            f = f[f.score.fillna("").str.contains(r"7-6\S*$|\[\d+-\d+\]$")]
    if streak and len(f):
        hit = f.won if streak == "Longest Wins" else ~f.won
        run = (~hit).cumsum()[hit]
        if run.empty:
            return f.iloc[0:0]
        sizes = run.value_counts()
        best = max(sizes[sizes == sizes.max()].index)       # the most recent of the longest runs
        f = f.loc[run.index[run == best]]
    return f.iloc[::-1]


def deciders(f):
    """Which rows of a career went to a deciding set and were finished, as the leaderboard counts them."""
    return ((f.sets + f.opp_sets == f.best_of) & (f.best_of > 1) & (f.status == "")).fillna(False)


def finals(f):
    """Which rows of a career are finals with a title at stake. The last round of a team event has several matches, and none is a final of its own."""
    return (f["round"] == "F") & (f.counts | ~f.tier.isin(TOUR))


# ---- regressions ----

@cached
def features(tour, minimum=100):
    """One row per player: rates at tour level since 1991, titles, best ranking and Elo of the whole career, and body data.
    `minimum`: matches with statistics. Serve and return come only from those, matches won, tie-breaks and deciding sets from all tour matches."""
    return db.frame(f"""select p.name, p.height, p.best_rank, p.slams, p.titles, p.elo_peak, s.* exclude(player_id), s.player_id from (
          select player_id, sum(wins+losses)::int matches, 100.0*sum(wins)/sum(wins+losses) win_pct, 100.0*sum(ace)/sum(svpt) ace, 100.0*sum(df)/sum(svpt) df,
            100.0*sum(first_in)/sum(svpt) first_in, 100.0*sum(first_won)/sum(first_in) first_won, 100.0*sum(second_won)/sum(svpt-first_in) second_won,
            100.0*(sum(opp_svpt)-sum(opp_first_won+opp_second_won))/sum(opp_svpt) return_won,
            100.0*(sum(first_won+second_won)+sum(opp_svpt)-sum(opp_first_won+opp_second_won))/sum(svpt+opp_svpt) points_won,
            (sum(opp_svpt)-sum(opp_first_won+opp_second_won))/sum(opp_svpt)/((sum(svpt)-sum(first_won+second_won))/sum(svpt)) dominance,
            100.0*sum(bp_saved)/nullif(sum(bp_faced),0) bp_saved, 100.0*sum(opp_bp_faced-opp_bp_saved)/nullif(sum(opp_bp_faced),0) bp_won,
            100.0*sum(breakers)/nullif(sum(breakers+opp_breakers),0) breakers, 100.0*sum(deciders_won)/nullif(sum(deciders),0) deciders
          from seasons where tier in {TOUR} and season>=1991 group by 1 having sum(served)>=?) s join players p using(player_id) where p.tour=?""", minimum, tour)


# ---- the ranking race ----

def race_weeks(tour, top=13):
    """Every list with points, oldest first, one row each: the leading players and their points in order. And who they are, by id.
    Not cached here, because the feed keeps its finished answer."""
    lists = db.rows("""with a as (select player_id, date, rank, points, 'official' kind from top where tour=? and rank<=?
              union all select player_id, date, rank, points, kind from estimates where tour=? and rank<=?)
        select date, min(kind) kind, list(player_id order by points desc, rank, player_id) ids, list(points order by points desc, rank, player_id) points
        from a where points is not null group by date order by date""", tour, top, tour, top)
    ids = list(dict.fromkeys(p for r in lists for p in r["ids"]))
    who = {r["player_id"]: r for r in db.rows("select player_id, name, ioc from players where player_id in (select unnest(?::text[]))", ids)}
    return lists, {p: who[p] for p in ids}


@cached(keep=1)
def quarter_lists(tour):
    """The Top 100 once a quarter, plus the newest list: (lists, players). From each quarter the first list with
    points, or simply the first where none has points. A list holds its players, ranks, points and guesses in order of rank."""
    lists = db.rows("""with a as (select player_id, date, rank, points, false guess from top where tour=? and rank<=100
              union all select player_id, date, rank, points, kind='estimated' from estimates where tour=? and rank<=100),
            d as (select coalesce(min(date) filter(points is not null), min(date)) date from a group by date_trunc('quarter', date) union select max(date) from a)
        select date, list(player_id order by rank, player_id) ids, list(rank order by rank, player_id) ranks, list(points order by rank, player_id) points,
          list(guess order by rank, player_id) guesses from a join d using(date) group by date order by date""", tour, tour)
    ids = list(dict.fromkeys(i for r in lists for i in r["ids"]))
    found = {r["player_id"]: r for r in db.rows(f"select player_id, name, ioc, birthplace, lat, lon from players where player_id in ({_marks(ids)})", *ids)}
    return lists, [found[i] for i in ids]


# ---- brackets ----

@cached(keep=8)
def bracket(event_id):
    """Matches of one event, winner first, in round order, with how they ended and the ratings before them."""
    return _named(db.rows("""select round, match_num, score, status, best_of, minutes, sets, opp_sets, player_id, opp_id, seed, opp_seed, entry, opp_entry, elo, opp_elo
        from apps where event_id=? and won order by round_no, match_num""", event_id), name="player_id.name", opp_name="opp_id.name", ioc="player_id.ioc", opp_ioc="opp_id.ioc")


# ---- leaderboards: only what is known, and the Open Era from its first day ----

# Break points are known for women from 2003 and service games from 2015. Only matches with both can say how often a serve was held or broken.
_SERVES = """(select player_id, season, coalesce(surface,'?') surface, tier, won::int wins, (not won)::int losses, 1 served, sv_games, bp_faced, bp_saved, opp_sv_games, opp_bp_faced, opp_bp_saved
    from apps where sv_games>0 and opp_sv_games>0 and bp_faced is not null and opp_bp_faced is not null and status<>'W/O')"""
# The totals by season, with 1968 counted again from 22 April. There were no ranking lists and no statistics yet.
_OPEN = f"""(select * from seasons where season<>1968 union all by name
    select player_id, a.season, coalesce(a.surface,'?') surface, a.tier, (won and a.status<>'W/O')::int wins, (not won and a.status<>'W/O')::int losses, (round='F' and counts and player_id in (champion_id, finalist_id))::int finals, (round='F' and counts and player_id=champion_id)::int titles,
      (a.status='' and best_of>1 and sets+opp_sets=best_of)::int deciders, (won and a.status='' and best_of>1 and sets+opp_sets=best_of)::int deciders_won, breakers, opp_breakers
    from apps a join events e using(event_id) where a.season=1968 and a.start>=date '{OPEN_ERA}')"""


@cached
def leaders(kind, tour, first, last, surface=None, minimum=100, limit=10, open_era=False, level=None):
    """Leaders in one statistic at tour level, or at one level of EVENT_GROUPS, with their countries. Rates need `minimum` matches (or sets, for the set statistics)."""
    _, value, _, base = BOARDS[kind]
    tiers = (_GROUP_TIER[level],) if level else TOUR
    source = _SERVES if kind in ("hold", "break") else _OPEN if open_era else "seasons"
    return db.rows(f"""with s as (select player_id, {value} as value, sum(wins)::int as wins, sum(losses)::int as losses from {source}
            where player_id like ? and tier in ({_marks(tiers)}) and season between ? and ? and (?::text is null or surface=?) group by 1 having {base or 0}>=?)
        select s.*, p.name, p.ioc from s join players p using(player_id) where value is not null order by value desc, s.wins desc, s.losses, p.name, player_id limit ?""",
                   tour + "%", *tiers, first, last, surface, surface, minimum if base else 0, limit)


@cached
def title_board(tour, first, last, surface=None, open_era=False):
    """Titles by player, by level and by Grand Slam."""
    slams = ", ".join(f"count(*) filter(tier='G' and e.name=?) {k}" for k in ("ao", "rg", "wc", "us"))
    return db.rows(f"""select champion_id player_id, p.name, p.ioc, count(*) filter(tier='G') slams, count(*) filter(tier='M') masters, count(*) filter(tier='F') finals, count(*) filter(tier='O') olympics, {slams}
        from events e join players p on p.player_id=champion_id
        where e.tour=? and counts and tier in {BIG} and season between ? and ? and start>=? and (?::text is null or surface=?) group by 1,2,3""",
                   *SLAMS, tour, first, last, OPEN_ERA if open_era else dt.date(1800, 1, 1), surface, surface)


@cached
def played_seasons(tour):
    """The seasons with tour matches."""
    return [r["season"] for r in db.rows(f"select distinct season from seasons where player_id like ? and tier in {TOUR} and wins>0 order by 1", tour + "%")]


# ---- names ----

@cached(keep=1)
def first_names():
    """Words that more players have as their first name than as their last: they tell where a family name of two words begins."""
    return frozenset(r["word"] for r in db.rows("""with names as (select string_split(name, ' ') words from players where name like '% %')
        select word from (select words[1] word, 1 n from names union all select words[-1], -1 from names) where length(word)>2 group by word having sum(n)>=2"""))
