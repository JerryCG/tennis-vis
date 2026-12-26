"""The latest answers to browsers, kept as the compressed bytes that went out. One takes about 7 KB, where the same page as Python
objects takes up to 2 MB, and to send it again costs almost nothing. A new day makes new keys. New data comes with a new
worker (live.py), which starts without answers."""

import datetime as dt
import hashlib
import threading
from collections import OrderedDict

from flask import Response, g, request

from . import db

ROOM = 6 << 20      # bytes for all of them together: about 800 answers. The one that was not asked for the longest makes way
SMALL = 600         # bytes that an answer takes beside its body, so that a million empty ones do not fit
KEPT = ("Content-Type", "Content-Encoding", "Cache-Control", "Vary")

_answers, _lock, _used = OrderedDict(), threading.Lock(), 0


def _key():
    """All that an answer depends on: the data, the day (ages, "this season"), the method, the address, what the browser sent, and the compression it can read."""
    told = "\n".join((db.current().version, dt.date.today().isoformat(), request.method, request.full_path, request.headers.get("Accept-Encoding", "")))
    return hashlib.sha256(told.encode() + b"\n" + request.get_data()).digest()


def find():
    """Before a request: the kept answer, or None, and the page is made."""
    if not request.path.startswith(("/_dash-update-component", "/feed/")):
        return None
    key = _key()
    with _lock:
        if found := _answers.get(key):
            _answers.move_to_end(key)
            return Response(found[0], headers=found[1])
    g.answer = key
    return None


def keep(response):
    """After a request, when the answer is compressed."""
    global _used
    if (key := g.pop("answer", None)) and response.status_code == 200 and not response.is_streamed:
        body = response.get_data()
        with _lock:
            if key not in _answers and len(body) < ROOM / 8:
                _answers[key] = body, [(k, v) for k, v in response.headers if k in KEPT]
                _used += len(body) + SMALL
                while _used > ROOM:
                    _used -= len(_answers.popitem(last=False)[1][0]) + SMALL
    return response


def register(server):
    server.before_request(find)
    server.after_request_funcs.setdefault(None, []).insert(0, keep)     # Flask calls the first of this list last, so after the compression
