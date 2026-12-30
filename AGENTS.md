# Guide for AI agents

TennisVis is a Dash site with its own data pipeline. Read `README.md` for the overview and `data/README.md` for the tables.

## Commands

Everything runs through uv. On Windows, set `PYTHONUTF8=1` first.

| Task | Command |
| --- | --- |
| Install | `uv sync` |
| Run the site | `uv run python app.py` |
| Newest results | `uv run python -m tennisvis update` |
| Newest official rankings | Nothing to do: GitHub fetches them every Monday, Wednesday and Friday (`.github/workflows/rankings.yml`), tests them and publishes them in the branch `rankings`, where each server looks at every update. GitHub pauses both timed jobs after 60 days without activity; the Actions page resumes them. To commit them, never on the server: `update`, `uv run --with pypdf python -m tennisvis rankings`, `update --force --no-download`, the tests, and commit `data/official`. A committed list counts more than the published one of the same week |
| What data is served | `uv run python -m tennisvis status` |
| Data checks | `uv run python -m tennisvis check` |
| Rebuild the base (rare, 465 MB download the first time) | `uv run python -m tennisvis base` |
| Tests and lint | `uv run pytest -q` and `uv run ruff check .`. Run the tests again with `TENNISVIS_DATA=base`: the committed data alone, the last resort of a new server |
| Test a running site | `uv run python tests/visit.py http://127.0.0.1:8050` loads every page. `tests/browse.py` also asks for all that a browser asks for, and shows how fast the answers come |
| Test in a real browser | `uv run --with playwright pytest -k "tap or typing"` (needs Microsoft Edge, otherwise skipped) |
| After changing dependencies | `uv lock`, then `uv export --locked --no-dev --no-hashes -q -o requirements.txt` |

`TENNISVIS_OFFLINE=1` turns all updates of a server off, also the build before it opens its port. A build and visitors do not fit into 512 MB together, so only the master process of gunicorn builds, and only while no worker is alive (`tennisvis/live.py`): before a new server opens its port, and twice a day in a quiet moment, when the worker ends to make room. Who comes in these seconds waits. A build that fails is tried again after half a day at the earliest (the one before the port opens: after an hour), because each try costs a pause. On Render, Health Check Path must stay empty: its normal check only needs the open port, but a check of a page fails during a build, and after 60 s Render would restart the server. After a change there, run the weekly check by hand: `gh workflow run health.yml`. On the server the worker is replaced when it uses more than 400 MB (`TENNISVIS_RENEW`, see `gunicorn.conf.py`).

## When something breaks

- **An update is rejected.** The message names the failed check. The running site keeps its old data, but a new server then has results to June 2026 only (`update --lists-only`: the base and all official lists). Find out whether the source or the check is wrong. Never loosen a check just to make it pass.
- **A new player is linked to the wrong person, or not linked.** Add a row to `tennisvis/pipeline/maps/tml_players.csv` (TennisMyLife id to player id) and run `update --force --no-download`.
- **The job "weekly rankings" fails.** Its log says why: "Nobody known for", "not a whole ranking list" or "REJECTED" (each has its own point here), a failed test, or a source that did not answer, which often repairs itself: on a Monday it only warns. Else repair it on `main` before the next Monday, then start it with `gh workflow run rankings.yml`: it reads the lists again, tests and publishes them. Lists that failed a test, or were read without the newest names, wait beside the others as `waiting.parquet` and are taken along. For a trial, start it with `--ref` and another branch: it then publishes in `rankings-of-<branch>`, which no site reads.
- **`rankings` says "Nobody known for".** That list and the later ones of that tour were not saved. Find out who the named players of the Top 100 are in our data, add rows to `maps/official_links.csv` (tour, name exactly as the message shows it, player id without its letter) and run it again. A ranked player below the Top 100 who is missing: add a row too. For a list that is published already, run `update` and `rankings --again`, which links all lists once more, then `update --force --no-download` and the tests, and commit `data/official`. It reads the men's lists from the files on this computer (`data/raw/official`): for a week that GitHub fetched, first save the page as in the next point.
- **A men's week is missing.** A person can open `https://www.atptour.com/en/rankings/singles?rankRange=0-5000&dateWeek=<Monday>` in a browser and save it ("HTML only") as `data/raw/official/atp/<Monday>.html`. Then run `update`, `rankings --again`, `update --force --no-download` and the tests, and commit `data/official`.
- **A man has somebody else's rank on his matches.** TennisMyLife mixes them up now and then. The official list of the week corrects it (`ranks.correct`), and an estimate ignores printed points that no result explains (`ranks.DOUBT`).
- **`rankings` says "not a whole ranking list".** The source has changed: see `pipeline/official.py`. The ATP's document only holds the newest list, so repair this within the week.
- **A player has a wrong country, name, birthday or birthplace.** Add a row to `maps/player_fixes.csv` or correct `maps/men_profiles.csv`. Then run `base --no-download` and `update --force --no-download`, and commit `data/base`.
- **One person has two profiles.** Add a row to `maps/player_alias.csv`: the id that goes, then the one that stays. The ranking lists follow by themselves. It needs a new base, like the next point.
- **Two people share one id, or matches at the age of twelve are missing from a career.** Add a row to `maps/player_moves.csv`: `new_id` is the player's own id, or starts with an N for an unknown namesake. It needs a new base, which adds about 50 MB to the repository, so collect such corrections.
- **A tournament has a wrong name or level.** The rules are in `tennisvis/pipeline/tiers.py` and `maps/men_series.csv`, single spellings in `maps/event_names.csv`. Then run `base --no-download` and `update --force --no-download`, and commit `data/base`.
- **TennisMyLife is gone or has changed its files.** `pipeline/fetch.py` downloads and `pipeline/tml.py` merges. Without them a new server shows results to June 2026 and all official lists (`update --lists-only`). New lists then wait in the job, and a running server does not show those that it finds.
- **A tour wants its lists taken down.** Delete the branch `rankings`. Then commit without `data/official`, `rankings.yml`, `fetch.fetch_lists`, the tests that read these lists, and the age of the rankings in `tests/site_health.py`. Men's weeks are then estimated, and women's lists end on 8 June 2026.
- **The live site is old.** Open `/healthz`: `built` says when the data was made, `checked` when it was last compared with the sources, `ranking` the day of the newest official lists. Then read the host's log for lines from `tennisvis.live`.

## Rules

1. Never commit `data/raw`, `data/live`, or anything made from TennisMyLife files. `data/base` comes from the archive and the old files in `archive/` only, `data/official` from the tours only: it is not under the licence of `data/base`, so never mix them.
2. Do not scrape Tennis Abstract. Its robots.txt disallows it.
3. The host has 512 MB. Only one worker, two queries at a time (`db.AT_ONCE`), and nothing large in a cache without a small `keep`. Whole answers are kept as compressed bytes, at most 6 MB (`tennisvis/answers.py`), so an answer may only depend on the data, the day and the request.
4. Never open the database or start a thread when a module is imported: gunicorn imports the app before it forks.
5. All SQL for the site is in `tennisvis/queries.py`, with `?` for every value that comes from a visitor.
6. Results from `@queries.cached` functions are shared. Do not change them.
7. Mark estimates as estimates. The archive's lists end on 8 June 2026, later ones are in `data/official` and in the branch `rankings`. An official list always wins, and only men's weeks without one are estimated. The ATP's website refuses programs: do not work around that.
8. Look at a page after you change it, at desktop width and at 390 px.
9. Leave `_all_sessions_transcript.txt` alone. It belongs to the owner. Stage files by name, never with `git add -A`.
10. Leave nothing behind: with a change, also remove the functions, parameters, styles, columns and sentences that it makes useless, and delete your own branches and working files afterwards.
11. New data and `data/base` must have the same columns. A column that is no longer read goes with the next new base, not before.

## Live charts

The moving charts are drawn in the browser, not by Plotly: `network` (Home), `race` and `lines` (Dynamics), `map` with its followers `map-bars` and `map-trend` (GeoTennis), `bracket` (Tournaments), `bars` (many pages, data from `moving.bars`).

- One chart is `assets/chart-<kind>.js` plus `assets/chart-<kind>.css`. It calls `TV.chart("<kind>", el => ({update(data, first), resize(w, h), session(name), print(), destroy()}))`. Only `update` is required, and it must animate from the old data to the new. `print()` draws everything at once, before paper.
- A page shows it with `ui.live("<kind>", src=feeds.url("<feed>", tour="M"), height=520, label="what it shows")`, or `data=` for small data. Callbacks change `data-src` or `data-json` (with `ui.pack`).
- A feed is a function with `@feed("<name>")` in `tennisvis/charts/<kind>.py`, answered at `/feed/<name>`. Its arguments are strings from visitors: check each one and raise `ValueError` for anything unknown. Keep answers small (ids as positions in a list, no repeated names).
- `assets/10-core.js` has the shared parts: `TV.timeline` (play, scrub, speed), `TV.tip`, `TV.flag(ioc)`, `TV.link` (navigates without a reload), `TV.tint`, `TV.num`, `TV.date`, `TV.reduced()`, `TV.session()`, `TV.store`, and `TV.note(href, step)`, which writes choices into the address (with `step` the Back button undoes them). `data-small="<store id>"` tells a page about narrow screens. `TV.paper(elements)` lets charts keep their width and height on paper and makes them smaller as a whole (`--wide`, `--tall`, `--paper`). D3 7 is the global `d3`.
- What charts tell a page: the race has `data-week` (the week to show, and the one where it was stopped) and `data-tells` (the date field that follows it), the lines have `data-mode` (`scores` or `ranks`), the map has `data-list` (the link that follows its date). The network keeps `tour`, `era` and `who` in the address, and sets three classes that `assets/page-home.css` reads with `:has()`: `net-timed` (the years play, so the other choices are hidden), `net-listing` (the list is open) and `net-tight` (the list leaves little room, so the caption is hidden).
- The network at rest is quiet: only the five greatest have a name, and numbers count all titles, or those at the Slam that is pointed at. It gives every champion one place between their Slams, planned from all their titles (`plan`, `fan` and `seat` in `assets/chart-network.js`), so the same window always shows the same picture. `data-clear` lists the parts of the page that champions keep away from. If a class in the bar changes, change `CLEAR` in `pages/home.py`.
- Start motion only when the chart is on screen, stop it in `destroy()`, and show the finished state at once when `TV.reduced()`.
- Text from data goes in with `textContent`, never `innerHTML`.
- Any element can have the site's tooltip: `data-tip='{"title": ..., "rows": [[label, value]]}'`.
- Dash lists `assets/` when it starts: restart the server after adding or removing a file there.

## A page

- `tennisvis/menu.py` lists the pages in three groups (Rankings, Players, Records), each with a short line and hidden search words. The menu, the line above every title and the finder all follow it. Tests check that every page has its place there.
- A page is a column: `html.Div([ui.heading(title, one short line, "/path", *switches of the whole page), cards ..., ui.onward(links)], className="stack")`. A switch that changes one part stands in the heading of that part.
- The answer comes first: one chart or list on the first screen at 1440x900 and on a phone. Long tables show ten rows with `ui.show_all`, filters that few people need wait in `ui.fold`.
- Every choice of the visitor is in the address, and nothing else is: a playing chart does not write there. `#part` opens a page at that part (`TV.arrive`).
- A Plotly chart is shown with `ui.graph(id, style={"height": ...})`: its box is as high as the chart from the first moment, so nothing below it moves. Do not use `dcc.Graph` directly.
- A row of examples to try is `html.Div([html.Span("Try"), buttons or links], className="try")`.
- `ui.tour_switch` stands in the heading. The browser remembers men or women and the menu carries it along (`TV.mine`), so a page must read `tour` from its address. A page without the switch links with `ui.mine(text, href)`, which keeps that choice.
- Links to other pages carry the players, the tour and the date.
- `/feed/search` answers the finder: players, tournaments, a tournament with a year, and two names with "v" between them, or without it if the two have met. Pages come from the menu.
- Decide by the `kind` of a list whether it is estimated, never by its date: estimated weeks can lie between official ones. `ui.official_end(tour)` is the day of the newest official list and `ui.guessed_weeks()` names the estimated weeks. `ESTIMATES` in `tennisvis/config.py` holds the numbers of the tests of the estimated ones. `ui.how_sure()` and `ui.rank_text()` are built from them. After a change of the estimate test it again, also against the official lists of 2026, and write the new numbers there.
- When a page opens, `TV.opened` puts the focus on its title, or on the part that the address names, and the Back button leads to the old place.

## Style

- The site is called 果子狸のTennisVis. The four characters come from their own small font file, see `assets/LICENCES.txt` before changing them.
- The logo is drawn three times: `assets/logo.svg` (bar on top), `assets/logo-tab.svg` (browser tabs), `assets/icons/app.svg` (app on a phone). After a change run `tools/make_icons.py`, which makes all other pictures of it, also the one that chats show beside a link (`assets/app.png`).
- `/manifest.webmanifest` lets phones install the site as an app without the bar with title and address. There is no Back or reload button then, so a page must always lead on by itself.
- The look is a stage: calm, warm and dark, with gold hairlines and much room, and the charts are what shines. The day session is the same hall in morning light. Every colour is a token in `charts/theme.py`, with a night and a day value, and a CSS variable of the same name. Python and Plotly always use the night value; the browser swaps it. Never write a colour that has a token.
- Gold is for the name, the main button and what is selected. In charts gold only marks champions in the network, where red marks 20 or more Slams, and the tooltip says so in words.
- Cormorant Garamond (`--title`) for the name, titles and large numbers in text, Source Sans 3 (`--text`) for everything else, Archivo (`--display`) only for numbers in charts. No text below 14 px.
- Series colours are the pastels of the original Flourish charts (`--s1` to `--s8`), in fixed order, at most eight, checked for colour blindness. A player keeps their colour when others are added or removed. Titles have the same colours everywhere: Grand Slams 2, 1000 events 3, Tour Finals 4, Olympics 5, all titles 1 (`moving.LEVELS`).
- The map has its own land, sea and rank colours, with a day and a night value, at the top of `assets/chart-map.css`.
- CSS files load in alphabetical order, so `chart-*.css` and `page-*.css` come before `style.css`. To override a shared rule, use a more specific selector.
- One axis per chart. Two or more series need a legend. Every chart shows its numbers on hover, and important ones also in a table.
- Page text is short and plain.
