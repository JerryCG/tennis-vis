"""Paths, sources and shared vocabulary. No logic lives here."""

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

ATTRIBUTION = (
    "Match and ranking data: Jeff Sackmann / Tennis Abstract (CC BY-NC-SA 4.0) and "
    "TennisMyLife. Non-commercial use only."
)
