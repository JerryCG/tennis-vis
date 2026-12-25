"""Ask a running site for every page and moving chart the way browsers do, eight visitors at a time.

Usage: python tests/visit.py http://localhost:10000
"""

import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = sys.argv[1].rstrip("/")
PAGES = [("/", ""), ("/dynamics", ""), ("/geotennis", ""), ("/leaderboard", ""), ("/players", ""), ("/h2h", ""), ("/h2h", "?a=W200033&b=W200414"), ("/tournaments", ""),
         ("/tournaments", "?tour=W&name=Roland+Garros&season=2020"), ("/elo", ""), ("/records", ""), ("/records", "?player=W216347"), ("/stats", ""), ("/ds", ""), ("/about", "")]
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


def main():
    urllib.request.urlopen(URL, timeout=60).read()
    bad, took = [], []
    with ThreadPoolExecutor(8) as pool:
        for page, job in [(p, pool.submit(visit, p)) for p in (PAGES + FEEDS) * 3]:
            try:
                took.append(job.result())
            except Exception as error:
                bad.append(f"{page}: {error}")
    took.sort()
    print(f"{len(took)} of {len(PAGES + FEEDS) * 3} pages and charts answered, median {took[len(took) // 2]:.2f} s, slowest {took[-1]:.2f} s" if took else "nothing answered")
    print(*bad[:10], sep="\n")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
