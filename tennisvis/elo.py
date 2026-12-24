"""Elo ratings: a strength score that moves after every match.

Beating a strong opponent earns more than beating a weak one, and new players move faster than
veterans (K = 250 / (matches + 5)^0.4). Ratings are kept overall and per surface. Walkovers must be
removed first: nobody won a point. Matches must be in playing order.
"""

import numpy as np

START = 1500.0


def expected(a, b):
    """Chance that a player rated `a` beats one rated `b`."""
    return 1.0 / (1.0 + 10.0 ** ((np.asarray(b) - np.asarray(a)) / 400.0))


def run(winner, loser, n_players, state=None):
    """Rate matches in order. winner/loser: integer codes below n_players.

    Returns (winner_before, loser_before, state). Pass `state` back in to continue from where an
    earlier run stopped; new codes may be larger than before.
    """
    rating = [START] * n_players
    played = [0] * n_players
    if state:
        rating[:len(state[0])] = state[0]
        played[:len(state[1])] = state[1]
    before_w = np.empty(len(winner))
    before_l = np.empty(len(loser))
    for i, (w, lo) in enumerate(zip(np.asarray(winner).tolist(), np.asarray(loser).tolist(), strict=True)):
        rw, rl = rating[w], rating[lo]
        before_w[i], before_l[i] = rw, rl
        surprise = 1.0 - 1.0 / (1.0 + 10.0 ** ((rl - rw) / 400.0))
        rating[w] = rw + 250.0 / (played[w] + 5) ** 0.4 * surprise
        rating[lo] = rl - 250.0 / (played[lo] + 5) ** 0.4 * surprise
        played[w] += 1
        played[lo] += 1
    return before_w, before_l, (rating, played)
