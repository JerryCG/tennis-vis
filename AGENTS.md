# Guide for AI agents

TennisVis is a Dash site with its own data pipeline. Read `README.md` for the overview and `data/README.md` for the tables.

## Commands

Everything runs through uv. On Windows, set `PYTHONUTF8=1` first.

| Task | Command |
| --- | --- |
| Install | `uv sync` |
| Run the site | `uv run python app.py` |
| Newest results | `uv run python -m tennisvis update` |
| What data is served | `uv run python -m tennisvis status` |
| Data checks | `uv run python -m tennisvis check` |
| Rebuild the base (rare, 465 MB download the first time) | `uv run python -m tennisvis base` |
| Tests and lint | `uv run pytest -q` and `uv run ruff check .`. Run the tests again with `TENNISVIS_DATA=base`: that is what visitors see right after a deploy |
| Test a running site | `uv run python tests/visit.py http://127.0.0.1:8050` |
| After changing dependencies | `uv lock`, then `uv export --locked --no-dev --no-hashes -q -o requirements.txt` |

`TENNISVIS_OFFLINE=1` turns the background update off.

## When something breaks

- **An update is rejected.** The message names the failed check. The site keeps its old data, so there is no hurry. Find out whether the source or the check is wrong. Never loosen a check just to make it pass.
- **A new player is linked to the wrong person, or not linked.** Add a row to `tennisvis/pipeline/maps/tml_players.csv` (TennisMyLife id to player id) and run `update --force --no-download`.
- **A tournament has a wrong name or level.** The rules are in `tennisvis/pipeline/tiers.py` and `maps/men_series.csv`. Then run `base --no-download` and `update --force --no-download`, and commit `data/base`.
- **TennisMyLife is gone or has changed its files.** `pipeline/fetch.py` downloads and `pipeline/tml.py` merges. The site runs on the base alone if it must.
- **The live site is old.** Open `/healthz`: `built` says when the data was made. Then read the host's log for lines from `tennisvis.live`.

## Rules

1. Never commit `data/raw`, `data/live`, or anything made from TennisMyLife files. `data/base` comes from the archive only.
2. Do not scrape Tennis Abstract. Its robots.txt disallows it.
3. The host has 512 MB. Only one worker, two queries at a time (`db.AT_ONCE`), and nothing large in a cache without a small `keep`.
4. Never open the database or start a thread when a module is imported: gunicorn imports the app before it forks.
5. All SQL for the site is in `tennisvis/queries.py`, with `?` for every value that comes from a visitor.
6. Results from `@queries.cached` functions are shared. Do not change them.
7. Mark estimates as estimates. Official lists end on 8 June 2026.
8. Look at a page after you change it, at desktop width and at 390 px.
9. Leave `_all_sessions_transcript.txt` alone. It belongs to the owner. Stage files by name, never with `git add -A`.

## Style

- Dark page, gold title and active link, sky-blue links. Gold is never a data colour.
- Series colours come from `charts/theme.py` in fixed order, at most eight, checked for colour blindness. A player keeps their colour when others are added or removed.
- One axis per chart. Two or more series need a legend. Every chart shows its numbers on hover, and important ones also in a table.
- Page text is short and plain.
