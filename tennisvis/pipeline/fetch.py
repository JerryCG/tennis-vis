"""Download source files. Only changed files are transferred, and writes are atomic."""

import datetime as dt
import http.client
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

from ..config import ARCHIVE_REPO, ARCHIVE_REVISION, OFFICIAL, PUBLISHED, PUBLISHED_URL, RAW_ARCHIVE, RAW_TML, RECENT_FROM, TML_URL

AGENT = "data-updater/1.0"        # deliberately generic: do not name the project or its owner here


def download(url: str, dest: Path, *, retries=3, timeout=60, end=float("inf")) -> str:
    """Fetch url to dest. Returns 'updated', 'unchanged' or 'missing' (HTTP 404). It gives up when time.monotonic() has reached `end`."""
    headers = {"User-Agent": AGENT}
    if dest.exists():
        stamp = dt.datetime.fromtimestamp(dest.stat().st_mtime, dt.UTC)
        headers["If-Modified-Since"] = stamp.strftime("%a, %d %b %Y %H:%M:%S GMT")
    for attempt in range(retries):
        if time.monotonic() > end:
            raise TimeoutError("no time left")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                modified, length, parts = r.headers.get("Last-Modified"), r.headers.get("Content-Length"), []
                while part := r.read1(1 << 20):     # comes back with every packet: `timeout` alone never ends a source that sends a byte now and then
                    parts.append(part)
                    if time.monotonic() > end:
                        raise TimeoutError("too slow")
            body = b"".join(parts)
            if dest.suffix in (".csv", ".json", ".pdf") and body.lstrip()[:1] == b"<":     # kept, it would never be replaced: the source answers 304 to our newer date
                raise OSError("a web page instead of the file")
            if dest.suffix == ".parquet" and not body[:4] == body[-4:] == b"PAR1":
                raise OSError("not a whole Parquet file")
            if length and not r.headers.get("Content-Encoding") and int(length) != len(body):
                raise OSError(f"short read: {len(body)} of {length} bytes")
            if not modified and dest.exists() and dest.read_bytes() == body:        # GitHub names no date, and a new one would look like news
                return "unchanged"
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_name(dest.name + ".part")
            part.write_bytes(body)
            os.replace(part, dest)
            if modified:
                t = parsedate_to_datetime(modified).timestamp()
                os.utime(dest, (t, t))
            return "updated"
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return "unchanged"
            if e.code == 404:
                return "missing"
            if attempt == retries - 1 or e.code in (401, 403):   # refused: never retry around it
                raise
        except (OSError, http.client.HTTPException):   # dropped or truncated connection
            if attempt == retries - 1:
                raise
        time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def _run(jobs, workers=4, limit=float("inf")):
    """jobs: {name: (url, dest)} -> {name: status}. Any failure is raised after the rest finish, or after about `limit` seconds.
    Daemon threads, unlike those of a ThreadPoolExecutor: a worker of the web server that has to end must not wait for a slow source."""
    left, got, errors, end = list(jobs.items())[::-1], {}, {}, time.monotonic() + limit

    def work():
        while left:
            try:
                name, job = left.pop()
            except IndexError:
                return
            try:
                got[name] = download(*job, end=end)
            except Exception as error:
                errors[name] = error
    threads = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise RuntimeError("download failed: " + "; ".join(f"{n}: {e}" for n, e in sorted(errors.items())))
    return got


def fetch_live(limit=float("inf")) -> dict:
    """Current TennisMyLife results. A new season's files may not exist yet, so 404 is allowed."""
    names = ["ATP_Database.csv", "ongoing_tourneys.csv", "challenger_ongoing_tourneys.csv", "wta_ongoing_tourneys.csv"]
    for y in range(RECENT_FROM, dt.date.today().year + 1):
        names += [f"{y}.csv", f"{y}_challenger.csv", f"{y}_wta.csv", f"atp_quali/{y}_atp_quali.csv"]
    status = _run({n: (TML_URL + n, RAW_TML / n) for n in names}, limit=limit)
    gone = [f"{RECENT_FROM}.csv", f"{RECENT_FROM}_wta.csv", "ATP_Database.csv"]
    if lost := [n for n in gone if status[n] == "missing"]:
        raise RuntimeError(f"TennisMyLife no longer serves {lost}; check {TML_URL} before rebuilding")
    return status


def fetch_lists(limit=60):
    """The official ranking lists that came out since the last commit. The results do not wait for them: without an answer, the lists at hand stay."""
    try:
        said = _run({PUBLISHED.name: (PUBLISHED_URL, PUBLISHED)}, limit=limit)[PUBLISHED.name]
    except RuntimeError as error:
        said = error
    if said not in ("updated", "unchanged"):
        logging.getLogger(__name__).warning("no new ranking lists, going on with those at hand: %s", said)


def state() -> str:
    """The downloaded files and the official lists with their sizes and dates, to see whether a build has used them all."""
    files = {p.relative_to(RAW_TML).as_posix(): p.stat() for p in RAW_TML.rglob("*.csv")} | {p.name: p.stat() for p in (OFFICIAL, PUBLISHED) if p.exists()}
    return "\n".join(f"{name} {s.st_size} {int(s.st_mtime)}" for name, s in sorted(files.items()))


def fetch_archive() -> dict:
    """The pinned archive (about 465 MB). Files already present at the right size are skipped."""
    api = f"https://huggingface.co/api/datasets/{ARCHIVE_REPO}/tree/{ARCHIVE_REVISION}?recursive=true&limit=1000"
    with urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": AGENT}), timeout=60) as r:
        tree = json.load(r)
    want = {x["path"]: x["size"] for x in tree if x["type"] == "file" and "doubles" not in x["path"]
            and (x["path"].startswith(("atp/", "wta/")) or x["path"] in ("LICENSE", "README.md"))}
    have = {p for p, size in want.items() if (RAW_ARCHIVE / p).exists() and (RAW_ARCHIVE / p).stat().st_size == size}
    base = f"https://huggingface.co/datasets/{ARCHIVE_REPO}/resolve/{ARCHIVE_REVISION}/"
    status = dict.fromkeys(have, "unchanged") | _run({p: (base + p, RAW_ARCHIVE / p) for p in want if p not in have}, 6)
    if bad := [p for p, size in want.items() if (RAW_ARCHIVE / p).stat().st_size != size]:
        raise RuntimeError(f"wrong size after download: {bad[:5]}")
    return status
