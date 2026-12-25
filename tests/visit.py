"""Ask a running site for every page and moving chart the way browsers do, eight visitors at a time.

Usage: python tests/visit.py http://localhost:10000 [--many 1000]
With --many it asks for that many different pages as well, so that no cache helps, as on a busy day.
"""

import json
import random
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tennisvis import menu  # noqa: E402

URL = sys.argv[1].rstrip("/")
PAGES = [("/", ""), *[(page[1], "") for _, pages in menu.GROUPS for page in pages], (menu.ABOUT[1], "")]       # every address of the menu
PAGES += [("/players", "?tour=W&active=all"), ("/players", "?q=williams"), ("/h2h", "?a=W200033&b=W200414"), ("/tournaments", "?tour=W&name=Roland+Garros&season=2020"), ("/records", "?player=W216347")]
PAGES += [(f"/player/{p}", "") for p in ("M104925", "M104745", "M103819", "M104918", "M206173", "M207989", "M100644", "W200033", "W200414", "W200144", "W216347", "M100029")]
FEEDS = [("/feed/" + f, "") for f in ("race?tour=M", "race?tour=W", "map?tour=M", "map?tour=W", "network?tour=M&era=open", "network?tour=W&era=all", "lines?tour=M&players=M104925,M104745,M103819&count=all",
                                  "search?q=fed")]
OUT = ".._pages_content.children..._pages_store.data.."


def visit(page):
    path, search = page
    if path.startswith("/feed/"):
        start = time.time()
        with urllib.request.urlopen(URL + path, timeout=60) as answer:
            json.load(answer)
        return time.time() - start
    body = {"output": OUT, "outputs": [{"id": "_pages_content", "property": "children"}, {"id": "_pages_store", "property": "data"}],
            "inputs": [{"id": "_pages_location", "property": "pathname", "value": path}, {"id": "_pages_location", "property": "search", "value": search}],
            "changedPropIds": ["_pages_location.pathname"], "state": []}
    start = time.time()
    request = urllib.request.Request(f"{URL}/_dash-update-component", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        text = answer.read().decode()
    if "404" in text[:400] or len(text) < 500:
        raise RuntimeError(f"{path}{search}: {text[:200]}")
    return time.time() - start


def different(count):
    """Pages of players found by searching for pairs of letters, in an order that is the same every time."""
    pick, players = random.Random(1), {}
    for text in ("an", "er", "in", "ov", "el", "ar", "is", "on", "ra", "le", "ka", "mi", "jo", "da", "st", "th", "la", "ro", "ne", "ma", "ch", "al", "be", "so", "ti", "gu"):
        with urllib.request.urlopen(f"{URL}/feed/search?q={text}", timeout=60) as answer:
            players |= {p["id"]: p for p in json.load(answer) if "id" in p}
    ids = {t: [i for i in players if i[0] == t] for t in "MW"}
    out = []
    while len(out) < count:
        t = pick.choice("MW")
        a, b, c = pick.sample(ids[t], 3)
        first = pick.randint(1968, 2015)
        out += [(f"/player/{a}", ""), ("/h2h", f"?a={a}&b={b}"), ("/records", f"?player={c}"), ("/stats", f"?players={a},{b},{c}"), (f"/feed/lines?tour={t}&players={a},{b},{c}&count=all", ""),
                ("/leaderboard", f"?tour={t}&years={first}-{first + 9}"), ("/tournaments", f"?tour={t}&name=Wimbledon&season={first}"), (f"/feed/search?q={players[a]['name'].split()[-1]}", "")]
    return out[:count]


def main():
    urllib.request.urlopen(URL, timeout=60).read()
    bad, took = [], []
    asked = (PAGES + FEEDS) * 3 + (different(int(sys.argv[3])) if "--many" in sys.argv else [])
    with ThreadPoolExecutor(8) as pool:
        for page, job in [(p, pool.submit(visit, p)) for p in asked]:
            try:
                took.append((job.result(), "".join(page)))
            except Exception as error:
                bad.append(f"{page}: {error}")
    took.sort()
    print(f"{len(took)} of {len(asked)} pages and charts answered, median {took[len(took) // 2][0]:.2f} s, slowest " + ", ".join(f"{t:.2f} s {p}" for t, p in took[:-4:-1]) if took else "nothing answered")
    print(*bad[:10], sep="\n")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
