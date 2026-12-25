import datetime as dt

import numpy as np
import pyarrow as pa

from tennisvis import elo
from tennisvis.pipeline import common, derive


def test_equal_players_split_the_first_match():
    before_w, before_l, (rating, played) = elo.run([0], [1], 2)
    assert before_w[0] == before_l[0] == elo.START
    assert rating[0] > elo.START > rating[1]
    assert rating[0] + rating[1] == 2 * elo.START and played == [1, 1]


def test_upset_moves_ratings_more_than_an_expected_win():
    _, _, state = elo.run([0] * 20, [1] * 20, 2)
    favourite = elo.run([0], [1], 2, state)[2][0][0] - state[0][0]
    upset = elo.run([1], [0], 2, state)[2][0][1] - state[0][1]
    assert upset > 5 * favourite > 0


def test_continuing_equals_one_long_run_even_with_new_players():
    rng = np.random.default_rng(1)
    w = rng.integers(0, 30, 400)
    lo = (w + rng.integers(1, 30, 400)) % 30
    lo[:200], w[:200] = lo[:200] % 15, w[:200] % 15 + 15
    whole = elo.run(w, lo, 30)
    first = elo.run(w[:200], lo[:200], 30)
    second = elo.run(w[200:], lo[200:], 30, first[2])
    assert np.array_equal(whole[0][200:], second[0]) and whole[2] == second[2]


def test_matches_rated_in_parts_equal_one_long_run(monkeypatch):
    """Also when a match of an earlier part was played later, and when a part has no clay."""
    monkeypatch.setattr(derive, "PART", 1)
    rng, first = np.random.default_rng(2), dt.date(2016, 1, 4)
    pairs = [rng.permutation(6)[:2].tolist() for _ in range(5000)]
    rows = [(f"M{w}", f"M{lo}", "Clay" if i % 3 == 0 and i < 4096 else "Hard", dt.date(2030, 1, 1) if i == 4000 else None, first + dt.timedelta(i // 10 * 7), i) for i, (w, lo) in enumerate(pairs)]
    con = common.connect()
    con.execute("create table events as select 'e' event_id, 'G' tier")
    con.execute("create table wide (winner_id text, loser_id text, surface text, played date, start date, match_num int, score text default '6-0 6-0', event_id text default 'e', draw text default 'M', round text default 'F')")
    con.register("rows", pa.table(dict(zip(("winner_id", "loser_id", "surface", "played", "start", "match_num"), zip(*rows, strict=True), strict=True))))
    con.execute("insert into wide by name select * from rows")
    state = derive.rate(con, "wide")
    for surface in ("All", "Clay"):
        mine = [i for i, r in enumerate(rows) if surface in ("All", r[2])]
        _, _, (rating, played) = elo.run([pairs[i][0] for i in mine], [pairs[i][1] for i in mine], 6)
        assert [state[surface][f"M{p}"][:2] for p in range(6)] == list(zip(rating, played, strict=True))
        for p in range(6):
            assert state[surface][f"M{p}"][4].date() == max(rows[i][3] or rows[i][4] for i in mine if p in pairs[i])
    assert con.execute("select count(*), count(distinct rid) from elo_rows").fetchone() == (5000, 5000)
    con.close()


def test_expected_is_symmetric():
    assert elo.expected(1700, 1500) + elo.expected(1500, 1700) == 1
