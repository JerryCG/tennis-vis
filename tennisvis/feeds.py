"""Data for the moving charts, as JSON at /feed/<name>.

A page registers a function with @feed("name") and shows the chart with ui.live("kind", feeds.url("name", tour="M")).
The address contains the versions of the data and of the site, so browsers may keep an answer until either changes.
"""

import datetime as dt
import json
import re

from flask import Response, request

from . import __version__, db, queries

_feeds = {}
_VERSUS = re.compile(r"\s+(?:v|vs|vs\.|versus|against)\s+", re.I)
_YEAR = re.compile(r"(.*\S)\s+((?:18|19|20)\d\d)")


def plain(x):
    if isinstance(x, (dt.date, dt.datetime)):
        return x.isoformat()[:10]
    if hasattr(x, "item"):          # numpy numbers
        return x.item()
    raise TypeError(f"{type(x).__name__} does not go into JSON")


def feed(name):
    """Register a function whose arguments are strings from the address. It must reject what it does not know with ValueError."""
    def wrap(fn):
        @queries.cached(keep=1)        # for several who ask at once; tennisvis/answers.py keeps the answers
        def body(**args):
            return json.dumps(fn(**args), default=plain, separators=(",", ":"), ensure_ascii=False).encode()
        _feeds[name] = body
        return fn
    return wrap


def version():
    return f"{db.current().version}:{__version__}"


def url(name, **args):
    from urllib.parse import urlencode
    args = {k: v for k, v in args.items() if v not in (None, "")}
    return f"/feed/{name}?" + urlencode({**args, "v": version()})


def one_of(value, allowed, what="value"):
    if value not in allowed:
        raise ValueError(f"unknown {what}")
    return value


def register(server):
    @server.get("/feed/<name>")
    def answer(name):
        if name not in _feeds:
            return Response("{}", 404, mimetype="application/json")
        args = {k: v[:200] for k, v in request.args.items()}
        fixed = args.pop("v", None)
        try:
            body = _feeds[name](**args)
        except (TypeError, ValueError):
            return Response('{"error":"unknown request"}', 400, mimetype="application/json")
        keep = "public, max-age=31536000, immutable" if fixed == version() else "public, max-age=300"
        return Response(body, mimetype="application/json", headers={"Cache-Control": keep})


def _pair(one, two):
    """Two typed names as a head to head, or nothing."""
    a = next(iter(queries.search(one, None, 1)), None)
    b = a and next((r for r in queries.search(two, a["tour"], 2) if r["player_id"] != a["player_id"]), None)
    return [{"a": a["player_id"], "b": b["player_id"], "name": f"{a['name']} v {b['name']}", "tour": a["tour"]}] if b else []


@feed("search")
def search(q=""):
    """What the finder shows, best first: a pair for "nadal v federer", then players, then tournaments. A tournament typed in full comes before the players.
    "wimbledon 1987" is that tournament in that year, and two names that nobody has together are two players."""
    q = " ".join(q.split())[:80]
    pair = _VERSUS.split(q, maxsplit=1)
    if len(pair) == 2 and all(len(p.strip()) > 1 for p in pair):
        return _pair(*pair)
    if dated := _YEAR.fullmatch(q):
        q, year = dated[1], int(dated[2])
        held = [r for r in queries.find_events(q) if any(e["season"] == year for e in queries.editions(r["tour"], r["name"]))]
        if held:
            return [{"event": r["name"], "season": year, "name": f"{r['name']} {year}", "tour": r["tour"]} for r in held]
    players = [{"id": r["player_id"], "name": r["name"], "tour": r["tour"], "ioc": r["ioc"], "from": r["first_season"], "to": r["last_season"]} for r in queries.search(q, None, 12)]
    events = [{"event": r["name"], "name": r["name"], "tour": r["tour"], "from": r["first"], "to": r["last"]} for r in queries.find_events(q)]
    whole = any((r["name"].lower() + " ").startswith(q.lower() + " ") for r in events)
    if not players and not events:
        words = q.split()[:6]       # only two who have met: "davis cup" is not Scott Davis v F Cupples
        return next((both for i in range(1, len(words)) if (both := _pair(" ".join(words[:i]), " ".join(words[i:]))) and queries.rivalries(((both[0]["a"], both[0]["b"]),))), [])
    return events + players if whole else players + events
