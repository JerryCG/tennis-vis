"""Paths, sources and shared numbers. No logic lives here."""

import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"          # downloads, git-ignored
RAW_ARCHIVE = RAW / "sackmann"
RAW_TML = RAW / "tml"
BASE = ROOT / "data" / "base"        # built from the CC BY-NC-SA archive, committed
LIVE = ROOT / "data" / "live"        # built from TennisMyLife files, never committed
OFFICIAL = ROOT / "data" / "official" / "ranks.parquet"       # ranking lists after the end of the archive, from the tours, committed
PUBLISHED = RAW / "official" / "published.parquet"            # the same file as GitHub has it: with the lists that came out since the last commit

RECENT_FROM = 2025                   # seasons that newer files may still change; older ones are sealed
# No need to move it every year: an update with the seasons of ten more years was tested in 100 MB for DuckDB, and a sealed season loses what TennisMyLife adds to it.

# The archive is pinned, so a rebuild always starts from the same bytes.
ARCHIVE_REPO = "Aneeshers/tennis-sackmann-archive"
ARCHIVE_REVISION = "8ac86f7c62889b5d5c4cfec4c6403edcb8c5d993"
TML_URL = "https://stats.tennismylife.org/data/"  # robots.txt allows /data/, not /api/
PUBLISHED_URL = "https://raw.githubusercontent.com/JerryCG/tennis-vis/rankings/ranks.parquet"       # .github/workflows/rankings.yml puts the lists there that passed the tests

ARCHIVE_END = dt.date(2026, 6, 8)       # the last ranking lists in the archive. Later ones come from the tours: tennisvis/pipeline/official.py

# How sure the estimated men's lists are. Measured with tennisvis/pipeline/ranks.py on all official lists from 16 June 2025 to 25 May 2026:
# each was estimated from the last list half a year or less before, knowing nothing that came later. Measure again after a change of the estimate.
# Every page that says how sure an estimate is takes the numbers from here, through ui.how_sure().
ESTIMATES = {
    "sure": 5,                          # places that were right on every list. After them a ~ says "about", and after 50 a range is shown
    "lists": 39, "right": 38,           # lists, and those with a right Top 10
    "miss": "On the last one of 2025 two neighbours had changed places.",
    "exact": 97,                        # right places in the Top 100 on average
    "later": 23, "found": 91, "few": 79,        # the same for 15 June to 14 December 2026, estimated from the list of 8 June: lists, all with a right Top 10, right places on average, and on the worst at the end of the season
}

ATTRIBUTION = (
    "Matches: Jeff Sackmann / Tennis Abstract (CC BY-NC-SA 4.0) and TennisMyLife. Rankings: Jeff Sackmann, ATP Tour and WTA. "
    "Made for tennis lovers, not for commercial use, and not connected with the ATP or the WTA."
)
