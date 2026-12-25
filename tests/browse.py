"""Visit a running site as a browser does: load a page, then ask for everything that its scripts ask for, and make some choices.
tests/visit.py only loads the pages, which needs much less memory on the server.

Usage: python tests/browse.py http://localhost:10000 [--visits 330] [--at-once 8]
The visits are different ones, and the same every time.
"""

import argparse
import json
import random
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import brotli

SCREEN = {("st-small", "data"): False, ("ds-small", "data"): False}        # what scripts in the browser say about its window


class Site:
    def __init__(self, url):
        self.url, self.took = url.rstrip("/"), []
        self.callbacks = [c for c in self.ask("/_dash-dependencies") if not c["clientside_function"] and "_pages_content" not in c["output"]]

    def ask(self, path, body=None):
        start = time.perf_counter()
        request = urllib.request.Request(self.url + path, body and json.dumps(body).encode(), {"Accept-Encoding": "br", "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            text = answer.read()
            if answer.headers.get("Content-Encoding") == "br":
                text = brotli.decompress(text)
        self.took.append((time.perf_counter() - start, path if body is None else body["output"][:50]))
        return json.loads(text) if answer.status != 204 else {}


def key(i):
    """The id of a component as the renderer writes it."""
    return json.dumps(i, sort_keys=True, separators=(",", ":")) if isinstance(i, dict) else i


def targets(output):
    """The (id, property) pairs of a callback's output, without the @ of a shared one."""
    names = output.strip(".").split("...") if output.startswith("..") else [output]
    return [(i, p.split("@")[0], p) for i, p in (n.replace("\\.", "\0").rsplit(".", 1) for n in names)]


class Page:
    """One open page: the properties of its components by id, and the charts to load."""

    def __init__(self, site, path, search=""):
        self.site, self.props, self.charts = site, {"_pages_location": {"id": "_pages_location", "pathname": path, "search": search}}, []
        where = [{"id": "_pages_location", "property": p, "value": v} for p, v in (("pathname", path), ("search", search))]
        self.take(site.ask("/_dash-update-component", {
            "output": ".._pages_content.children..._pages_store.data..", "outputs": [{"id": "_pages_content", "property": "children"}, {"id": "_pages_store", "property": "data"}],
            "inputs": where, "changedPropIds": ["_pages_location.pathname"], "state": []})["response"])
        self.run([c for c in site.callbacks if not c["prevent_initial_call"] and any(self.match(x["id"]) for x in c["inputs"])])

    def take(self, x):
        """Remember every component in an answer."""
        if isinstance(x, list):
            for y in x:
                self.take(y)
        elif isinstance(x, dict):
            props = x["props"] if "props" in x and "type" in x else x
            if props is not x and "id" in props:
                self.props[key(props["id"])] = props
            if props is not x and isinstance(props.get("data-src"), str):
                self.charts.append(props["data-src"])
            for value in list(props.values()):
                if isinstance(value, (dict, list)):
                    self.take(value)

    def match(self, i):
        """The components that an id of a callback means: itself, or all of a pattern."""
        if not i.startswith("{"):
            return [i] if i in self.props else []
        want = json.loads(i)
        return [k for k in self.props if k.startswith("{") and (have := json.loads(k)).keys() == want.keys() and all(isinstance(v, list) or have[a] == v for a, v in want.items())]

    def values(self, asked):
        def one(i):
            p = asked["property"]
            return {"id": json.loads(i) if i.startswith("{") else i, "property": p, "value": SCREEN.get((i, p), self.props[i].get(p))}
        found = [one(i) for i in self.match(asked["id"])]
        return found if '["ALL"]' in asked["id"] else found[0] if found else None

    def call(self, c):
        inputs, state = ([self.values(x) for x in c[k]] for k in ("inputs", "state"))
        if None in inputs:
            return
        outputs = []
        for i, _, p in targets(c["output"]):
            ids = [{"id": json.loads(k) if k.startswith("{") else k, "property": p} for k in self.match(i)]
            outputs.append(ids if '["ALL"]' in i else ids[0] if ids else {"id": i, "property": p})
        answer = self.site.ask("/_dash-update-component", {"output": c["output"], "outputs": outputs if c["output"].startswith("..") else outputs[0], "inputs": inputs, "state": state, "changedPropIds": []})
        for i, changed in answer.get("response", {}).items():
            for p, value in changed.items():
                if i in self.props:
                    self.props[i][p.split("@")[0]] = value
                    if p == "data-src":
                        self.charts.append(value)
                    self.take(value)

    def run(self, todo):
        """These callbacks, each after those that it waits for, and then the charts."""
        while todo:
            coming = [(c, {t[:2] for t in targets(c["output"])}) for c in todo]
            now = [c for c in todo if not any((x["id"], x["property"]) in made for x in c["inputs"] for d, made in coming if d is not c)] or todo[:1]
            for c in now:
                self.call(c)
            todo = [c for c in todo if c not in now]
        for src in dict.fromkeys(self.charts):
            self.site.ask(src)
        self.charts.clear()

    def choose(self, i, prop, value):
        """What a visitor changes on the page."""
        self.props[i][prop] = value
        self.run([c for c in self.site.callbacks if any(x["property"] == prop and i in self.match(x["id"]) for x in c["inputs"])])


def visits(site, count):
    pick, players = random.Random(7), {}
    for text in ("an", "er", "in", "ov", "el", "ar", "is", "on", "ra", "le", "ka", "mi", "jo", "da", "st", "th", "la", "ro", "ne", "ma", "ch", "al", "be", "so", "ti", "gu"):
        players |= {p["id"]: p["name"] for p in site.ask(f"/feed/search?q={text}") if "id" in p}
    ids = {t: sorted(i for i in players if i[0] == t) for t in "MW"}
    out = [(p, "", []) for p in ("/", "/latest", "/geotennis", "/about", "/stats", "/player/M104925", "/player/W200033", "/player/M100029")]
    out += [("/geotennis", "", [("geo-tour", "value", "W")]), ("/dynamics", "", [("dyn-tour", "value", "W")]), ("/stats", "?players=M104925,M104745,M103819", [("st-surface", "value", "Clay")])]
    while len(out) < count:
        t = pick.choice("MW")
        (a, b, c, d), year, surface = pick.sample(ids[t], 4), pick.randint(1975, 2015), pick.choice(("Clay", "Hard", "Grass"))
        first, *_, last = (urllib.parse.quote(n) for n in f"{players[d]} {players[d]}".split())
        out += [(f"/player/{a}", "", []), ("/h2h", f"?a={a}&b={b}", []), ("/records", f"?player={c}", []), ("/players", f"?q={first}", []), (None, f"/feed/search?q={last}", []),
                ("/stats", f"?players={a},{b},{c}", [("st-dates", "start_date", f"{year}-01-01"), ("st-surface", "value", surface), ("st-level", "value", "all")]),
                ("/leaderboard", f"?tour={t}&years={year}-{year + 9}", [("lb-kind", "value", pick.choice(("wins", "win_pct", "aces", "hold", "titles", "hours")))]),
                ("/tournaments", f"?tour={t}&name=Wimbledon&season={year}", []),
                ("/elo", "", [("elo-tour", "value", t), ("elo-surface", "value", surface)]),
                ("/dynamics", "", [("list-date", "date", f"{year}-06-{pick.randint(1, 28):02d}"), ("career-slots", "data", [a, b, c]), ("career-view", "value", "ranking")]),
                ("/ds", "", [("ds-tour", "value", t), ("ds-y", "value", pick.choice(("win_pct", "elo_peak"))), ("ds-min", "value", pick.choice((100, 200)))])]
    return out[:count]


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("url")
    ask.add_argument("--visits", type=int, default=330)
    ask.add_argument("--at-once", type=int, default=8)
    args = ask.parse_args()
    site, bad = Site(args.url), []

    def visit(v):
        path, search, choices = v
        try:
            if path is None:
                return site.ask(search)
            page = Page(site, path, search)
            for choice in choices:
                page.choose(*choice)
        except Exception as error:
            bad.append(f"{path or ''}{search}: {type(error).__name__} {error}")
    todo = visits(site, args.visits)
    site.took.clear()
    start = time.perf_counter()
    with ThreadPoolExecutor(args.at_once) as pool:
        list(pool.map(visit, todo))
    took = sorted(site.took)
    print(f"{len(todo) - len(bad)} of {len(todo)} visits as in a browser, {len(took)} requests in {time.perf_counter() - start:.0f} s, median {took[len(took) // 2][0]:.2f} s, "
          f"95% {took[len(took) * 95 // 100][0]:.2f} s, slowest " + ", ".join(f"{t:.2f} s {what}" for t, what in took[:-4:-1]))
    print(*bad[:10], sep="\n")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
