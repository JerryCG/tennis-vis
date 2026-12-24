"""Reading score text such as "6-4 3-6 7-6(5)" or "4-1 RET"."""

import re

_SET = re.compile(r"^\[?(\d+)-(\d+)\]?(?:\((\d+)\))?$")


def parse(score):
    """(status, sets won, sets lost, games won, games lost, tie-breaks won, tie-breaks lost).

    All from the winner's side. status is "" (played to the end), "RET", "DEF", "W/O" or "?".
    A match tie-break such as [10-7] counts as a set and a tie-break but not as games.
    """
    if not score:
        return ("?", None, None, None, None, None, None)
    text = score.upper().replace(".", "")
    if re.search(r"W/?O\b|WALKOVER", text):
        return ("W/O", None, None, None, None, None, None)
    status = "RET" if "RET" in text or "ABD" in text or "ABN" in text else "DEF" if "DEF" in text else ""
    sw = sl = gw = gl = tw = tl = 0
    found = False
    for part in text.split():
        m = _SET.match(part)
        if not m:
            continue
        a, b = int(m[1]), int(m[2])
        found = True
        breaker = part.startswith("[")
        if not breaker:
            gw, gl = gw + a, gl + b
        done = breaker or max(a, b) >= 6 or not status
        if not done or a == b:
            continue
        sw, sl = sw + (a > b), sl + (a < b)
        if breaker or m[3] is not None or {a, b} == {7, 6}:
            tw, tl = tw + (a > b), tl + (a < b)
    if not found:
        return (status or "?", None, None, None, None, None, None)
    return (status, sw, sl, gw, gl, tw, tl)
