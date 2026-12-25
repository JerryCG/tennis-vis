"""Paths, sources and shared vocabulary. No logic lives here."""

import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"          # downloads, git-ignored
RAW_ARCHIVE = RAW / "sackmann"
RAW_TML = RAW / "tml"
BASE = ROOT / "data" / "base"        # built from the CC BY-NC-SA archive, committed
LIVE = ROOT / "data" / "live"        # built from TennisMyLife files, never committed

RECENT_FROM = 2025                   # seasons that newer files may still change; older ones are sealed

# The archive is pinned, so a rebuild always starts from the same bytes.
ARCHIVE_REPO = "Aneeshers/tennis-sackmann-archive"
ARCHIVE_REVISION = "8ac86f7c62889b5d5c4cfec4c6403edcb8c5d993"
TML_URL = "https://stats.tennismylife.org/data/"  # robots.txt allows /data/, not /api/

TOURS = {"M": "ATP", "W": "WTA"}
SURFACES = ["Hard", "Clay", "Grass", "Carpet"]
ROUNDS = ["R128", "R64", "R32", "R16", "QF", "SF", "F"]
SLAMS = ["Australian Open", "Roland Garros", "Wimbledon", "US Open"]
SLAM_SHORT = {"Australian Open": "AO", "Roland Garros": "RG", "Wimbledon": "WC", "US Open": "USO"}

OFFICIAL_END = dt.date(2026, 6, 8)      # the last official ranking lists in the archive. assets/chart-map.js holds the same day

# How sure the men's lists after that day are. Tested on official lists from June 2025 to May 2026: each was estimated from results as if it had not come out.
# Every page that says how sure an estimate is takes the numbers from here, through ui.how_sure().
ESTIMATES = {
    "sure": 3,          # places that were right on every list. After them a ~ says "about", and after 50 a range is shown
    "lists": 37, "right": 36,           # lists, and those with a right Top 10
    "worst": "the last list of 2025", "wrong": 4, "off": 3,         # places of the Top 10 that were wrong there, and by how much at most
    "spring": 93, "autumn": 50, "near": 95,         # right places in the Top 100, January to May 2026 and on the last lists of 2025, and those at most three places off there
}

ATTRIBUTION = (
    "Match and ranking data: Jeff Sackmann / Tennis Abstract (CC BY-NC-SA 4.0) and "
    "TennisMyLife. Non-commercial use only."
)
