"""Data for the moving charts, as JSON at /feed/<name>.

A page registers a function with @feed("name") and shows the chart with ui.live("kind", feeds.url("name", tour="M")).
The address contains the versions of the data and of the site, so browsers may keep an answer until either changes.
"""

import datetime as dt
import json

from flask import Response, request

from . import __version__, db, queries

_feeds = {}


def plain(x):
    if isinstance(x, (dt.date, dt.datetime)):
        return x.isoformat()[:10]
    if hasattr(x, "item"):          # numpy numbers
        return x.item()
    raise TypeError(f"{type(x).__name__} does not go into JSON")


def feed(name):
    """Register a function whose arguments are strings from the address. It must reject what it does not know with ValueError."""
    def wrap(fn):
        @queries.cached(keep=8)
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


@feed("search")
def search(q=""):
    q = q.strip()
    return [{"id": r["player_id"], "name": r["name"], "tour": r["tour"], "ioc": r["ioc"], "from": r["first_season"], "to": r["last_season"]}
            for r in queries.search(q, None, 12)]
