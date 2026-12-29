"""Rates computed from match rows (the `apps` columns), and rankings as lines."""

import numpy as np
import pandas as pd

# key: (label, short label, better when higher)
RATES = {
    "ace_pct": ("Ace rate", "A%", True),
    "df_pct": ("Double fault rate", "DF%", False),
    "first_in_pct": ("First serves in", "1stIn", True),
    "first_won_pct": ("First-serve points won", "1st%", True),
    "second_won_pct": ("Second-serve points won", "2nd%", True),
    "dominance": ("Dominance ratio", "DR", True),
    "points_won_pct": ("Total points won", "TPW", True),
    "return_won_pct": ("Return points won", "RPW", True),
    "bp_saved_pct": ("Break points saved", "BPSvd%", True),
    "bp_won_pct": ("Break points won", "BPCnv%", True),
}


def rates_of(s):
    """Rates from a frame of match rows, or from a Series of column sums. Percentages run 0-100."""
    with np.errstate(divide="ignore", invalid="ignore"):
        lost_on_serve = s["svpt"] - s["first_won"] - s["second_won"]
        won_on_return = s["opp_svpt"] - s["opp_first_won"] - s["opp_second_won"]
        out = {
            "ace_pct": 100 * s["ace"] / s["svpt"], "df_pct": 100 * s["df"] / s["svpt"], "first_in_pct": 100 * s["first_in"] / s["svpt"],
            "first_won_pct": 100 * s["first_won"] / s["first_in"], "second_won_pct": 100 * s["second_won"] / (s["svpt"] - s["first_in"]),
            "dominance": (won_on_return / s["opp_svpt"]) / (lost_on_serve / s["svpt"]),
            "points_won_pct": 100 * (s["first_won"] + s["second_won"] + won_on_return) / (s["svpt"] + s["opp_svpt"]),
            "return_won_pct": 100 * won_on_return / s["opp_svpt"],
            "bp_saved_pct": 100 * s["bp_saved"] / s["bp_faced"], "bp_won_pct": 100 * (s["opp_bp_faced"] - s["opp_bp_saved"]) / s["opp_bp_faced"],
        }
    return out


STAT_COLUMNS = ["ace", "df", "svpt", "first_in", "first_won", "second_won", "sv_games", "bp_saved", "bp_faced"]
STAT_COLUMNS += [f"opp_{c}" for c in STAT_COLUMNS]


def with_rates(frame):
    """The same rows with one column per rate. Matches without statistics get NaN."""
    f = frame.assign(**{c: frame[c].astype(float) for c in STAT_COLUMNS})
    return f.assign(**{k: v.replace([np.inf, -np.inf], np.nan) for k, v in rates_of(f).items()})


def total_rates(frame):
    """Career-style rates: sums first, then divides, over matches that have statistics."""
    f = frame[frame.svpt.notna() & (frame.svpt > 0)]
    if f.empty:
        return dict.fromkeys(RATES, np.nan)
    return rates_of(f[STAT_COLUMNS].astype(float).sum())


def sets_of(score):
    """[(winner games, loser games, tie-break?)] of the completed sets, from a winner-first score."""
    out = []
    for part in str(score or "").split():
        head = part.split("(")[0]
        a, dash, b = head.partition("-")
        if dash and a.isdigit() and b.isdigit():
            out.append((int(a), int(b), "(" in part))
    return out


def turnarounds(frame):
    """(won from one set down in best of three, won from two sets down, and the same two lost)."""
    n = dict.fromkeys(("up3", "up5", "down3", "down5"), 0)
    for won, status, best_of, score in zip(frame.won, frame.status, frame.best_of, frame.score, strict=True):
        if status:
            continue
        s = [a > b for a, b, _ in sets_of(score)]       # did the match winner take this set?
        if len(s) == 3 and best_of != 5 and not s[0]:
            n["up3" if won else "down3"] += 1
        elif len(s) == 5 and not s[0] and not s[1]:
            n["up5" if won else "down5"] += 1
    return n


# ---- rankings ----

def rank_parts(h):
    """A rank history as lines: (rows, estimated). Estimated weeks begin and end at the official places beside them, so that the lines meet.
    A row without a rank breaks a line where there was no list, or no place on it, for more than ten weeks."""
    h = h.assign(date=pd.to_datetime(h.date)).reset_index(drop=True)
    guess = h.kind != "official"
    beside = ~guess & (guess.shift(1, fill_value=False) | guess.shift(-1, fill_value=False))
    for part, estimated in ((h[~guess], False), (h[guess | beside], True)):
        if part.empty or estimated and not guess.any():
            continue
        gone = (part.date.diff().dt.days > 70) | (part.index.to_series().diff() > 1)
        breaks = part[gone].assign(rank=np.nan)
        breaks["date"] = breaks.date - pd.Timedelta(days=1)
        yield pd.concat([part, breaks]).sort_values("date"), estimated


def rank_dots(h):
    """The places in a rank history that no line reaches, because there is no list within ten weeks before and after them."""
    days = pd.to_datetime(h.date)
    return h[~(days.diff().dt.days <= 70) & ~(-days.diff(-1).dt.days <= 70)]
