"""The official lists that come from the tours: reading them, knowing who is who, and what the site makes of them."""

import argparse
import datetime as dt
import gzip

import duckdb
import pandas as pd
import pytest

from tennisvis import __main__ as cli
from tennisvis import config, live, metrics
from tennisvis.charts import career, compare
from tennisvis.config import OFFICIAL
from tennisvis.pipeline import official, ranks

MONDAY = dt.date(2026, 12, 28)


def person(pid, name, ioc=None, dob=None, last=dt.date(2026, 11, 1), rank=None):
    return {"player_id": pid, "name": name, "ioc": ioc, "dob": dob, "last_date": last, "ranked": rank is not None}


def test_lines_of_the_atp():
    """As pypdf reads them: with a mark for equal points, without a country, with one name of three words."""
    said = {"5 Medvedev, Daniil 4220 510 0 0251660 2050": ("5", "Medvedev", "Daniil", None, "4220"),
            "16  Davidovich Fokina, Alejandro (ESP) 2500 350 0 0231200 950": ("16", "Davidovich Fokina", "Alejandro", "ESP", "2500"),
            "2345 T Luo, Jun Hao (CHN) 1 0 0 090 1": ("2345", "Luo", "Jun Hao", "CHN", "1")}
    assert all(official.LINE.match(line).groups() == parts for line, parts in said.items())
    assert not any(official.LINE.match(x) for x in ("1000 Points", "Page 47 of 47 Rankings/ Numerical Order/ Complete/ Singles Report as of Dec 27, 2026", "Dec 28, 2026 Grand Slam"))


PAGE = """<option value="Current Week">2026.09.14</option><option value="2026-08-31" {}>2026.08.31</option>
<tr class="lower-row"><td class="rank bold heavy tiny-cell" colspan="2">5</td><use href="/flags.svg#flag-aus" /><a href="/en/players/alex-de-mi&#241;aur/dh58/overview">A.</a>
<a href="/en/players/x/dh58/rankings-breakdown?team=singles"> 3,650 </a></td></tr>"""


def test_a_saved_page_of_the_atp(tmp_path):
    """Everybody is on it twice. A page of another week than its name says, or of an unknown one, is not taken."""
    file, row = tmp_path / "2026-08-31.html", (5, 3650, "Alex De Miñaur", "AUS", None)
    file.write_text(PAGE.format("selected") * 2, encoding="utf-8")
    assert official.webpage(file) == (dt.date(2026, 8, 31), [row])
    file.write_bytes(gzip.compress(PAGE.format("selected").encode()))
    assert official.webpage(file)[1] == [row]
    other = tmp_path / "2026-08-24.html"
    for mark, week in (("selected", "2026.08.31"), ("", "an unknown week")):
        other.write_text(PAGE.format(mark), encoding="utf-8")
        with pytest.raises(ValueError, match=f"shows the list of {week}"):
            official.webpage(other)


def test_pages_that_do_not_agree_are_read_in_another_size(monkeypatch):
    """The WTA's list of 28 December 2026 has one of three women with equal points on two pages, and another one on none."""
    one, two, three, four = ((r, p, n, "AUS", None) for r, p, n in ((1, 9, "A B"), (2, 8, "C D"), (2, 8, "E F"), (4, 7, "G H")))
    reads = {100: [one, two, two, four], 90: [one, three, three, four]}
    monkeypatch.setattr(official, "_women", lambda day, size=100: reads[size])
    got = official.women(MONDAY)
    assert set(got) == {one, two, three, four} and [r[0] for r in got] == [1, 2, 2, 4]


def test_who_is_who():
    born = dt.date(2004, 4, 23)
    who = official.Link([
        person("M1", "Daniel Merida Aguilar", "ESP"), person("M2", "Joel Schwaerzler", "AUT"), person("M3", "Soon Woo Kwon", "KOR"),
        person("M4", "Martin Damm", "CZE", last=dt.date(2010, 1, 1)), person("M5", "Martin Damm", "USA"), person("M6", "Anastasiya Soboleva", "UKR", born),
        person("M7", "Julia Stusek", "GER", dt.date(2008, 6, 23)), person("M8", "Wei Li", "CHN"), person("M9", "Li Wei", "CHN")], {"Sasha Hand": "M99"})
    assert [who(*x, None) for x in (("Daniel Merida", "ESP"), ("Joel Schwärzler", "AUT"), ("Kwon Soonwoo", "KOR"), ("Martin Damm", "USA"), ("Sasha Hand", None))] == ["M1", "M2", "M3", "M5", "M99"]
    assert who("Anastasiia Sobolieva", "UKR", born) == "M6"         # another spelling, but the same birthday
    assert who("Julia Stusek", "GER", dt.date(2008, 6, 30)) == "M7"     # a wrong birthday in one source
    assert who("Wei Li", "CHN", None) is None and who("Nobody Known", "FRA", None) is None and who("", None, None) is None      # two who fit are nobody


def test_only_a_whole_list_is_taken():
    rows = [(n, 5000 - n, f"P{n}", None, None) for n in range(1, 1201)]
    who = lambda name, ioc, dob: None if name == "P900" else name       # noqa: E731
    got, lost = official.link("W", MONDAY, rows, who)
    assert len(got) == 1199 and [x[0] for x in lost] == [900] and got[0] == ("W", "P1", MONDAY, 1, 4999)
    swapped = [rows[1], rows[0], *rows[2:]]
    for bad, day in ((rows[:500], MONDAY), (rows[1:], MONDAY), (swapped, MONDAY), (rows, MONDAY + dt.timedelta(1))):
        with pytest.raises(ValueError, match="not a whole ranking list"):
            official.link("W", day, bad, who)
    with pytest.raises(ValueError, match="P7"):
        official.link("W", MONDAY, rows, lambda name, *_: None if name == "P7" else name)


def test_a_list_replaces_itself(tmp_path, monkeypatch):
    monkeypatch.setattr(official, "OFFICIAL", tmp_path / "official" / "ranks.parquet")
    official.add([("W", "W1", MONDAY, 1, 10), ("W", "W2", MONDAY, 2, 9)])
    official.add([("W", "W2", MONDAY, 1, 11), ("M", "M1", MONDAY, 1, 5)])
    assert sorted(tuple(r.values()) for r in official.held().to_pylist()) == [("M", "M1", MONDAY, 1, 5), ("W", "W2", MONDAY, 1, 11)]


def test_the_committed_lists():
    con = duckdb.connect()
    for tour, day, n, first, people in con.execute(f"""select tour, date, count(*) filter(rank<=100), min(rank), count(*) from read_parquet('{OFFICIAL.as_posix()}') group by all""").fetchall():
        assert day.weekday() == 0 and day > dt.date(2026, 6, 8) and 95 <= n <= 105 and first == 1 and people > 1000, (tour, day)


def test_women_get_the_rank_of_the_week():
    """The newest list on the Monday of the event, but none that is much older. A Friday belongs to the Monday before, a Sunday to the next day."""
    con = duckdb.connect()
    con.execute("""create table recent as select * from (values ('W', date '2026-07-13', 'a', 'b', null::int, null::int, null::int, null::int), ('W', date '2026-07-06', 'a', 'c', null, null, null, null),
        ('W', date '2026-10-01', 'a', 'b', null, null, null, null), ('W', date '2026-07-10', 'a', 'd', null, null, null, null), ('W', date '2026-07-12', 'a', 'e', null, null, null, null), ('W', date '2026-07-13', 'b', 'a', 7, 70, 8, 80), ('M', date '2026-07-13', 'a', 'b', null, null, null, null))
        t(tour, start, winner_id, loser_id, winner_rank, winner_points, loser_rank, loser_points)""")
    ranks.on_matches(con, "select * from (values ('a', date '2026-06-29', 5, 50), ('a', date '2026-07-13', 1, 100), ('b', date '2026-07-13', 2, 90)) t(player_id, date, rank, points)")
    got = con.execute("select winner_rank, winner_points, loser_rank, loser_points from recent order by tour, start, winner_id").fetchall()
    assert got == [(None,) * 4, (5, 50, None, None), (5, 50, None, None), (1, 100, None, None), (1, 100, 2, 90), (7, 70, 8, 80), (None,) * 4]


def test_men_get_the_official_place_of_the_week():
    """In weeks whose list we hold, also for qualifying. On a Monday without a list the one before counts, and a week whose list we lack keeps what the match file says."""
    con = duckdb.connect()
    con.execute("""create table events as select * from (values ('E1', 'G', 'Wimbledon', date '2026-06-29', 'M'), ('E1Q', 'Q', 'Wimbledon', date '2026-06-22', 'M'), ('E2', 'M', 'Canada', date '2026-08-02', 'M'), ('E3', 'C', 'Sion', date '2026-08-17', 'M')) t(event_id, tier, name, start, tour);
        create table recent as select * from (values ('M', 'E1', date '2026-06-29', 'a', 'b', 29, 1680, 99, 658), ('M', 'E1Q', date '2026-06-22', 'b', 'a', 99, 658, 29, 1680), ('M', 'E2', date '2026-08-02', 'a', 'b', 29, 1680, 90, 700), ('M', 'E3', date '2026-08-17', 'a', 'b', 29, 1680, 90, 700))
        t(tour, event_id, start, winner_id, loser_id, winner_rank, winner_points, loser_rank, loser_points)""")
    ranks.correct(con, "select 'a' player_id, unnest([date '2026-06-29', date '2026-08-10']) date, 4 rank, 4390 points")
    assert con.execute("select winner_rank, winner_points, loser_rank, loser_points from recent order by event_id").fetchall() == [(4, 4390, 99, 658), (99, 658, 4, 4390), (29, 1680, 90, 700), (4, 4390, 90, 700)]


def test_dotted_lines_meet_the_solid_ones():
    days = pd.date_range("2026-06-01", periods=6, freq="7D")
    h = pd.DataFrame({"date": days, "rank": [3, 3, 2, 2, 1, 1], "kind": ["official", "official", "estimated", "observed", "official", "official"]})
    (solid, a), (dotted, b) = metrics.rank_parts(h)
    assert (a, b) == (False, True) and list(dotted.date) == list(days[1:5]) and dotted["rank"].notna().all()
    assert solid["rank"].isna().sum() == 1 and solid.date[solid["rank"].isna()].between(days[1], days[4]).all()       # the solid line stops where the dotted one is
    assert [est for _, est in metrics.rank_parts(h[h.kind == "official"])] == [False] and metrics.rank_dots(h).empty
    said = [str(x) for t in career.rank_line(h).data if t.customdata is not None for x, day in zip(t.customdata, t.x, strict=True) if pd.Timestamp(day) in (days[1], days[4])]
    assert said and not any(said)           # an official place is never called estimated, on neither line


def test_the_hover_names_every_player_once():
    days = pd.date_range("2026-06-01", periods=6, freq="7D")
    h = pd.DataFrame({"date": days, "rank": [3, 3, 2, 2, 1, 1], "kind": ["official", "official", "estimated", "observed", "official", "official"]})
    speaking = [t for t in compare.rank_lines({"A": h, "B": h}, {"A": "#fff", "B": "#000"}).data if t.hoverinfo != "skip"]
    assert [t.name for t in speaking] == ["A", "B"] and list(speaking[0].customdata) == ["", "", ", estimated", ", estimated", "", ""] and len(speaking[0].x) == 6


def test_a_lonely_place_is_a_dot():
    """An official place far from any other list, as after a long pause."""
    h = pd.DataFrame({"date": pd.to_datetime(["2026-06-01", "2026-06-08", "2026-12-28"]), "rank": [160, 161, 105], "kind": "official"})
    assert list(metrics.rank_dots(h)["rank"]) == [105] and any(t.mode == "markers" and list(t.y) == [105] for t in career.rank_line(h).data)


def test_a_tour_that_fails_does_not_cost_the_other_its_list(tmp_path, monkeypatch):
    monkeypatch.setattr(official, "OFFICIAL", tmp_path / "ranks.parquet")
    monkeypatch.setattr(official, "RAW_OFFICIAL", tmp_path)
    (tmp_path / "atp").mkdir()
    (tmp_path / "atp" / "newest.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(official, "download", lambda url, file: None)
    people = [(n, 5000 - n, f"P{n}", None, None) for n in range(1, 1201)]
    monkeypatch.setattr(official, "men", lambda file: (MONDAY, people))
    monkeypatch.setattr(official, "women", lambda day: 1 / 0)
    monkeypatch.setattr(official, "Link", lambda people, by_hand: lambda name, ioc, dob: f"M{name}")

    class Store:
        rows = staticmethod(lambda sql, given: [])
    saved, failed = official.update(Store, MONDAY - official.WEEK, say=lambda text: None)
    assert saved == 1 and len(failed) == 1 and failed[0].startswith("WTA") and official.held().num_rows == 1200
    assert (tmp_path / "atp" / f"{MONDAY}.pdf").exists() and not (tmp_path / "atp" / "newest.pdf").exists()
    monkeypatch.setattr(official, "women", lambda day: people if day == MONDAY else None)
    assert official.update(Store, MONDAY - official.WEEK, again=True, say=lambda text: None) == (2, []) and official.held().num_rows == 2400      # also a women's list that has no file here


def test_the_weekly_job_can_tell_a_tour_that_failed_from_a_crash(monkeypatch, tmp_path):
    """After a 3 it publishes the lists that came. After anything else it stops, or lists that wait would get lost."""
    monkeypatch.setattr(config, "PUBLISHED", tmp_path / "none")
    for failed, code in ([], 0), (["WTA: no answer"], 3):
        monkeypatch.setattr(official, "update", lambda *a, failed=failed, **k: (1, failed))
        assert cli.rankings(argparse.Namespace(again=False, waiting=None)) == code
    assert "[ $code = 3 ]" in (config.ROOT / ".github" / "workflows" / "rankings.yml").read_text(encoding="utf-8")


def test_lists_that_wait_are_taken_along(tmp_path, monkeypatch):
    """Only the weeks that we do not hold: our own version of a week can be better linked."""
    here, there = tmp_path / "here.parquet", tmp_path / "there.parquet"
    late = MONDAY + official.WEEK
    monkeypatch.setattr(official, "OFFICIAL", there)
    official.add([("M", "M1", MONDAY, 1, 90), ("M", "M1", late, 1, 95), ("W", "W1", MONDAY, 1, 80)])
    monkeypatch.setattr(official, "OFFICIAL", here)
    official.add([("M", "M2", MONDAY, 1, 90)])
    for said in (["ATP 2027-01-04: 1 players, read before.", "WTA 2026-12-28: 1 players, read before."], []):
        told = []
        assert official.take(there, say=told.append) == len(said) and told == said
        assert [tuple(r.values()) for r in official.held().to_pylist()] == [("M", "M1", late, 1, 95), ("M", "M2", MONDAY, 1, 90), ("W", "W1", MONDAY, 1, 80)]


def test_lists_from_github_come_on_top_of_the_committed_ones(tmp_path, monkeypatch):
    """A week that is committed counts as it is there, and a player whose two profiles were joined gets the one that stayed."""
    con, late = duckdb.connect(), MONDAY + official.WEEK
    con.execute("create table player_alias as select 'W' tour, '7' alias_id, '1' canonical_id")
    ours, theirs = [("W", "W1", MONDAY, 1, 80), ("W", "W2", MONDAY, 2, 70)], [("M", "M7", MONDAY, 1, 90), ("W", "W1", late, 1, 95)]

    def lists():
        ranks.newer(con)
        return con.execute("select * from newer order by tour, date, rank").fetchall()
    for name in ("OFFICIAL", "PUBLISHED"):
        monkeypatch.setattr(ranks, name, tmp_path / f"{name}.parquet")
    assert lists() == []
    monkeypatch.setattr(official, "OFFICIAL", tmp_path / "OFFICIAL.parquet")
    official.add(ours)
    assert lists() == ours
    monkeypatch.setattr(official, "OFFICIAL", tmp_path / "PUBLISHED.parquet")
    official.add([("W", "W9", MONDAY, 1, 80), ("W", "W7", late, 1, 95), ("M", "M7", MONDAY, 1, 90)])
    assert lists() == [theirs[0], *ours, theirs[1]]


def test_the_newest_official_list_is_the_rank_of_today():
    store = live.open_store()
    guessed = store.meta["through"]["M"].get("estimated ranking")
    for tour in "W" if guessed else "MW":
        wrong = store.rows("select p.name, p.rank_now, t.rank from top t join players p using(player_id) where t.tour=? and t.date=(select max(date) from top where tour=?) and (p.rank_now<>t.rank or p.rank_kind<>'official')", [tour, tour])
        assert not wrong and str(store.meta["through"][tour]["ranking"])[:10] == str(store.rows("select max(date) d from top where tour=?", [tour])[0]["d"])
