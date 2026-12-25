"""Is the public site up, and does it still refresh its data? A sleeping server gets time to wake and update.

Usage: python tests/site_health.py https://example.org
"""

import datetime as dt
import json
import sys
import time
import urllib.request


def main(url, minutes=10, days=3):
    end, last = time.time() + 60 * minutes, "no answer"
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"{url}/healthz", timeout=90) as answer:
                health = json.load(answer)
            last = f"status {health['status']}, data built {health['built']}, compared with the sources {health['checked']}, {health['matches']:,} matches, {health['memory']} MB"
            age = dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(health["checked"] or "2000-01-01T00:00:00+00:00")
            if health["status"] == "ok" and age < dt.timedelta(days=days):
                print("OK:", last)
                return 0
        except (OSError, ValueError, KeyError) as error:
            last = f"{type(error).__name__}: {error}"
        time.sleep(20)
    print(f"PROBLEM after {minutes} minutes: {last}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1].rstrip("/")))
