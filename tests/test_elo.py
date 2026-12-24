import numpy as np

from tennisvis import elo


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


def test_expected_is_symmetric():
    assert elo.expected(1700, 1500) + elo.expected(1500, 1700) == 1
