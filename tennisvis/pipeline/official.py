"""The official ranking lists after the end of the archive, from the tours themselves -> data/official/ranks.parquet (committed).

Women: every list since the last one we hold, from the WTA's site. Men: the list in the ATP's ranking PDF, which only ever holds the newest one,
so a week that nobody fetched is missing, and ranks.fill() estimates it. The rankings pages of the ATP refuse programs: do not work around that.
A person can save such a page in a browser, though, and `rankings --again` reads it: the lists of 15 June to 21 December 2026 came that way.

GitHub runs it every week (.github/workflows/rankings.yml), tests the lists and publishes them in its branch `rankings`, where every server finds them.
By hand, after an update and never on the server:  uv run --with pypdf python -m tennisvis rankings
"""

import collections
import csv
import datetime as dt
import difflib
import gzip
import html
import json
import re
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ..config import OFFICIAL, RAW
from .common import MAPS
from .fetch import download
from .names import key, norm

RAW_OFFICIAL = RAW / "official"
WTA_URL = "https://api.wtatennis.com/tennis/players/ranked?page={page}&pageSize={size}&type=rankSingles&sort=asc&metric=SINGLES&at={day}"
ATP_URL = "https://www.protennislive.com/posting/ramr/singles_entry_numerical.pdf"
PAUSE = 0.6             # seconds between two requests
WEEK = dt.timedelta(days=7)
SCHEMA = pa.schema([("tour", pa.string()), ("player_id", pa.string()), ("date", pa.date32()), ("rank", pa.int16()), ("points", pa.int32())])
# "5  Medvedev, Daniil 4220 510 ...", "2345 T Luo, Jun Hao (CHN) 1 ...": a T marks equal points, and some players have no country
LINE = re.compile(r"^\s*(\d+)\s+(?:T\s+)?(\D+?),\s*(\D*?)\s*(?:\(([A-Z]{3})\))?\s+(\d+)\s+\d+\s+\d")


# ---- reading: each list becomes rows of (rank, points, name, country, birthday) ----

def women(day):
    """The WTA's list of a Monday, or None if none came out on it."""
    rows = _women(day)
    if rows and len(set(rows)) < len(rows):         # its pages do not agree on the order of equal points: somebody is on two of them, and somebody else on none
        rows = sorted({*rows, *_women(day, 90)}, key=lambda r: r[0])
    return rows


def _women(day, size=100):
    rows, page = [], 0
    while True:
        file = RAW_OFFICIAL / "wta" / f"{day}_{page:02}{'' if size == 100 else f'_of_{size}'}.json"
        if not file.exists():
            download(WTA_URL.format(page=page, size=size, day=day), file)
            time.sleep(PAUSE)
        got = json.loads(file.read_text(encoding="utf-8"))
        if page == 0 and (not got or got[0]["rankedAt"][:10] != str(day)):
            file.unlink()           # it may still come out
            return None
        for r in got:
            who = r["player"] or {}         # once, on 27 July 2026, somebody had no name
            born = who.get("dateOfBirth")
            rows.append((r["ranking"], r["points"], " ".join((who.get("fullName") or "").split()), who.get("countryCode") or None, dt.date.fromisoformat(born[:10]) if born else None))
        if len(got) < size:
            return rows
        page += 1


def men(file):
    """(the Monday, the rows) of the ATP's PDF."""
    import pypdf  # only here: the server does not have it
    pages = [p.extract_text() for p in pypdf.PdfReader(file).pages]
    day = dt.datetime.strptime(re.search(r"^([A-Z][a-z]{2} \d{1,2}, \d{4})", pages[0], re.M)[1], "%b %d, %Y").date()
    found = [LINE.match(line) for page in pages for line in page.splitlines()]
    return day, [(int(m[1]), int(m[5]), f"{m[3]} {m[2]}".strip(), m[4], None) for m in found if m]


def webpage(file):
    """(the Monday, the rows) of a rankings page of the ATP ("All Rankings") that was saved in a browser as <Monday>.html."""
    raw = file.read_bytes()
    text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
    day, shown = dt.date.fromisoformat(file.name[:10]), re.search(r"<option[^>]*\bselected[^>]*>\s*(\d{4}\.\d\d\.\d\d)", text)
    if not shown or shown[1] != f"{day:%Y.%m.%d}":
        raise ValueError(f"{file.name} shows the list of {shown[1] if shown else 'an unknown week'}")
    rows = {}           # everybody is on the page twice, for wide and for narrow screens
    for row in re.findall(r"<tr\b.*?</tr>", text, re.S):
        rank, name, land, points = (re.search(p, row) for p in (r'class="rank bold[^>]*>\s*(\d+)', r"/players/([^/\"]+)/\w{4}/overview", r"#flag-([a-z]{3})", r"rankings-breakdown[^>]*>\s*([\d,]+)\s*<"))
        if rank and name and points:
            rows[int(rank[1]), int(points[1].replace(",", "")), html.unescape(name[1]).replace("-", " ").title(), land and land[1].upper(), None] = True
    return day, list(rows)


# ---- who is who ----

def _letters(name):
    """The letters in the order of the alphabet, without the e of an umlaut: "Joel Schwärzler" and "Joel Schwaerzler" are equal, and "Soonwoo Kwon" and "Kwon Soon Woo" too."""
    return "".join(sorted(re.sub(r"(?<=[aou])e", "", norm(name).replace(" ", ""))))


def _alike(a, b):
    """The same family name in two spellings: "Sobolieva" and "Soboleva"."""
    return difflib.SequenceMatcher(None, norm(a).split()[-1], norm(b).split()[-1]).ratio() > 0.8


class Link:
    """From a name on an official list to a player id, or None. `people`: rows of player_id, name, dob, ioc, last_date, ranked (on a list lately) of one tour."""

    def __init__(self, people, by_hand=()):
        self.by_hand = {key(name): pid for name, pid in dict(by_hand).items()}
        self.name, self.letters, self.born, self.land = (collections.defaultdict(list) for _ in range(4))
        for p in people:
            p = p | {"key": key(p["name"]), "now": bool(p["ranked"] or p["last_date"] and p["last_date"].year >= 2023)}
            self.name[p["key"]].append(p)
            self.letters[_letters(p["name"])].append(p)
            self.land[p["ioc"]].append(p)
            if p["dob"]:
                self.born[p["dob"]].append(p)

    def __call__(self, name, ioc, dob):
        own = key(name)
        if own in self.by_hand or not own:
            return self.by_hand.get(own)
        words = set(own.split())

        def one(found, strict=True):
            """The only one who fits: with the same birthday, or without one to compare, who played lately. Of namesakes, the one with the same country."""
            same = [p for p in found if dob and p["dob"] and abs((p["dob"] - dob).days) <= 2]
            found = same or [p for p in found if p["now"] and not (strict and dob and p["dob"])]
            if len(found) > 1:
                found = [p for p in found if p["ioc"] == ioc]
            return found[0]["player_id"] if len(found) == 1 else None

        def longer(p):
            """One name has all words of the other: "Daniel Merida" and "Daniel Merida Aguilar"."""
            theirs = set(p["key"].split())
            return len(words & theirs) >= 2 and (words <= theirs or theirs <= words)
        home, born = self.land[ioc], self.born[dob] if dob else []
        return one(self.name[own]) or one([p for p in self.letters[_letters(name)] if p["ioc"] == ioc]) or one([p for p in home if longer(p)]) \
            or one([p for p in born if words & set(p["key"].split()) or p["ioc"] == ioc and _alike(name, p["name"])]) \
            or one([p for p in home if p["key"] == own], strict=False)          # a birthday can be wrong in one of the sources


def link(tour, day, rows, who):
    """The rows with player ids, for the table. Raises if a list does not look like one, or if somebody of its Top 100 is unknown."""
    ranks, points = [r[0] for r in rows], [r[1] for r in rows]
    if day.weekday() or len(rows) < 1000 or ranks[0] != 1 or ranks != sorted(ranks) or points != sorted(points, reverse=True) or any(r > n for n, r in enumerate(ranks, 1)):
        raise ValueError(f"The list of {day} ({tour}) is not a whole ranking list: {len(rows)} rows. Has the source changed?")
    out, seen, lost = [], set(), []
    for rank, pts, *person in rows:
        pid = who(*person)
        if pid is None or pid in seen:
            lost.append((rank, person[0], person[1], pid and f"already used: {pid}"))
            continue
        seen.add(pid)
        out.append((tour, pid, day, rank, pts))
    if any(rank <= 100 for rank, *_ in lost):
        raise ValueError(f"Nobody known for {[x for x in lost if x[0] <= 100]} on the list of {day}. Add them to {MAPS / 'official_links.csv'}.")
    return out, lost


# ---- the table ----

def held():
    """The lists that we have."""
    return pq.read_table(OFFICIAL, schema=SCHEMA) if OFFICIAL.exists() else SCHEMA.empty_table()


def add(rows):
    """Put lists into the file. A list that is there already is replaced."""
    new = pa.table(dict(zip(SCHEMA.names, map(list, zip(*rows, strict=True)), strict=True)), schema=SCHEMA)
    lists, old = {(r[0], r[2]) for r in rows}, held()
    for tour, day in lists:
        old = old.filter(pc.invert(pc.and_(pc.equal(old["tour"], tour), pc.equal(old["date"], pa.scalar(day, pa.date32())))))
    OFFICIAL.parent.mkdir(parents=True, exist_ok=True)
    table = pa.concat_tables([old, new]).sort_by([("tour", "ascending"), ("player_id", "ascending"), ("date", "ascending")])
    part = OFFICIAL.with_suffix(".part")
    pq.write_table(table, part, compression="zstd", compression_level=19)
    for wait in (0.2, 1, 3, 0):
        try:
            part.replace(OFFICIAL)
            break
        except PermissionError:         # on Windows, while a virus scanner looks at the file
            if not wait:
                raise
            time.sleep(wait)


def take(file, say=print):
    """Add the lists of another such file that we do not hold. Returns how many."""
    have = held()
    mine = set(zip(have["tour"].to_pylist(), have["date"].to_pylist(), strict=True))
    rows = [tuple(r.values()) for r in pq.read_table(file, schema=SCHEMA).to_pylist() if (r["tour"], r["date"]) not in mine]
    if rows:
        add(rows)
    lists = collections.Counter((r[0], r[2]) for r in rows)
    for (tour, day), n in sorted(lists.items()):
        say(f"{'ATP' if tour == 'M' else 'WTA'} {day}: {n:,} players, read before.")
    return len(lists)


def update(store, since, again=False, say=print):
    """Fetch the lists that came out after those we hold, or with `again` link all files in data/raw/official once more: after a change of official_links.csv,
    or when somebody has put a saved rankings page of the ATP there (atp/<Monday>.html).
    store: the data being served, for the names. since: the last lists of the archive.
    A tour that fails does not stop the other, and the lists read before the failure are saved. Returns (number of lists saved, [what failed])."""
    with open(MAPS / "official_links.csv", encoding="utf-8") as f:
        by_hand = list(csv.DictReader(f))
    linker = {tour: Link(store.rows("select player_id, name, dob, ioc, last_date, player_id in (select player_id from ranks where date>=?) ranked from players where tour=?", [since, tour]),
                         {r["name"]: tour + r["player_id"] for r in by_hand if r["tour"] == tour}) for tour in "MW"}
    have = held()
    days = {tour: set(have.filter(pc.equal(have["tour"], tour))["date"].to_pylist()) for tour in "MW"}
    saved, failed = [], []

    def keep(tour, day, rows):
        got, lost = link(tour, day, rows, linker[tour])
        new.extend(got)
        saved.append((tour, day))
        say(f"{'ATP' if tour == 'M' else 'WTA'} {day}: {len(got):,} of {len(rows):,} players. Best one unknown: {lost[0][:3] if lost else 'none'}")

    def atp():
        if again:
            lists = dict(read(file) for read, kind in ((webpage, "html"), (men, "pdf")) for file in (RAW_OFFICIAL / "atp").glob(f"20*.{kind}"))
            for day in sorted(d for d in lists if d > since):
                keep("M", day, lists[day])
            return
        file = RAW_OFFICIAL / "atp" / "newest.pdf"
        download(ATP_URL, file)
        day, rows = men(file)
        if day not in days["M"]:
            file.replace(file.with_name(f"{day}.pdf"))      # first of all: next week the ATP no longer has it
            keep("M", day, rows)

    def wta():
        day = (since if again else max(days["W"], default=since)) + WEEK
        while day <= dt.date.today():
            if (not again or (RAW_OFFICIAL / "wta" / f"{day}_00.json").exists()) and (rows := women(day)):
                keep("W", day, rows)
            day += WEEK

    for name, fetch in (("ATP", atp), ("WTA", wta)):
        new = []
        try:
            fetch()
        except Exception as e:
            failed.append(f"{name}: {type(e).__name__}: {e}")
        if new:         # what came before the failure is good
            add(new)
    return len(saved), failed
