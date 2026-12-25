"""Download source files. Only changed files are transferred, and writes are atomic."""

import datetime as dt
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

from ..config import ARCHIVE_REPO, ARCHIVE_REVISION, RAW_ARCHIVE, RAW_TML, RECENT_FROM, TML_URL

AGENT = "data-updater/1.0"        # deliberately generic: do not name the project or its owner here


def download(url: str, dest: Path, *, retries=3, timeout=60) -> str:
    """Fetch url to dest. Returns 'updated', 'unchanged' or 'missing' (HTTP 404)."""
    headers = {"User-Agent": AGENT}
    if dest.exists():
        stamp = dt.datetime.fromtimestamp(dest.stat().st_mtime, dt.UTC)
        headers["If-Modified-Since"] = stamp.strftime("%a, %d %b %Y %H:%M:%S GMT")
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                body, modified, length = r.read(), r.headers.get("Last-Modified"), r.headers.get("Content-Length")
            if length and not r.headers.get("Content-Encoding") and int(length) != len(body):
                raise OSError(f"short read: {len(body)} of {length} bytes")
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


def _run(jobs, workers=4):
    """jobs: {name: (url, dest)} -> {name: status}. Any failure is raised after the rest finish."""
    with ThreadPoolExecutor(workers) as pool:
        futures = {n: pool.submit(download, *job) for n, job in jobs.items()}
    errors = {n: f.exception() for n, f in futures.items() if f.exception()}
    if errors:
        raise RuntimeError("download failed: " + "; ".join(f"{n}: {e}" for n, e in sorted(errors.items())))
    return {n: f.result() for n, f in futures.items()}


def fetch_live(year: int | None = None, folder: Path = RAW_TML) -> dict:
    """Current TennisMyLife results. A new season's files may not exist yet, so 404 is allowed."""
    year = year or dt.date.today().year
    names = ["ATP_Database.csv", "ongoing_tourneys.csv", "challenger_ongoing_tourneys.csv", "wta_ongoing_tourneys.csv"]
    for y in range(RECENT_FROM, year + 1):
        names += [f"{y}.csv", f"{y}_challenger.csv", f"{y}_wta.csv", f"atp_quali/{y}_atp_quali.csv"]
    status = _run({n: (TML_URL + n, folder / n) for n in names})
    gone = [f"{RECENT_FROM}.csv", f"{RECENT_FROM}_wta.csv", "ATP_Database.csv"]
    if lost := [n for n in gone if status[n] == "missing"]:
        raise RuntimeError(f"TennisMyLife no longer serves {lost}; check {TML_URL} before rebuilding")
    return status


def state(folder: Path = RAW_TML) -> str:
    """The downloaded files with their sizes and dates, to see whether a build has used them all."""
    files = {p.relative_to(folder).as_posix(): p.stat() for p in folder.rglob("*.csv")}
    return "\n".join(f"{name} {s.st_size} {int(s.st_mtime)}" for name, s in sorted(files.items()))


def fetch_archive(folder: Path = RAW_ARCHIVE) -> dict:
    """The pinned archive (about 465 MB). Files already present at the right size are skipped."""
    api = f"https://huggingface.co/api/datasets/{ARCHIVE_REPO}/tree/{ARCHIVE_REVISION}?recursive=true&limit=1000"
    with urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": AGENT}), timeout=60) as r:
        tree = json.load(r)
    want = {x["path"]: x["size"] for x in tree if x["type"] == "file" and "doubles" not in x["path"]
            and (x["path"].startswith(("atp/", "wta/")) or x["path"] in ("LICENSE", "README.md"))}
    have = {p for p, size in want.items() if (folder / p).exists() and (folder / p).stat().st_size == size}
    base = f"https://huggingface.co/datasets/{ARCHIVE_REPO}/resolve/{ARCHIVE_REVISION}/"
    status = dict.fromkeys(have, "unchanged") | _run({p: (base + p, folder / p) for p in want if p not in have}, 6)
    if bad := [p for p, size in want.items() if (folder / p).stat().st_size != size]:
        raise RuntimeError(f"wrong size after download: {bad[:5]}")
    return status
