# TennisVis

Tennis careers in charts, for men and women, from the first Wimbledon in 1877 to this week. Live at **[tennis-vis.onrender.com](https://tennis-vis.onrender.com)**.

1.94 million matches, 94,000 players, official rankings since 1973 (men) and 1987 (women), and an Elo rating after every match. Built with Dash, Plotly and DuckDB. New results arrive by themselves, twice a day.

| Page | What you can do there |
| --- | --- |
| [Home](https://tennis-vis.onrender.com/) | A map of every Grand Slam champion, this week's Top 10, the latest champions and the biggest upsets |
| [Dynamics](https://tennis-vis.onrender.com/dynamics) | Play the ranking race, compare Grand Slam titles by year or age, weeks at No. 1, any old ranking list |
| [GeoTennis](https://tennis-vis.onrender.com/geotennis) | Where the Top 100 come from, played over the years |
| [Leaderboard](https://tennis-vis.onrender.com/leaderboard) | Titles, win percentage, serve, return and pressure leaders for any years and surface |
| [Players](https://tennis-vis.onrender.com/players) | A full profile of any player: Slam results, ranking, Elo, titles, surfaces, opponents |
| [Head to Head](https://tennis-vis.onrender.com/h2h) | Every meeting of two players, and who would win today |
| [Tournaments](https://tennis-vis.onrender.com/tournaments) | The draw and champions of every edition of every tour event |
| [Elo](https://tennis-vis.onrender.com/elo) | The strongest players now and ever, by surface |
| [Records Search](https://tennis-vis.onrender.com/records) | Filter a player's matches by opponent, date, event, surface, round, result or streak, and download them |
| [Stats Visualization](https://tennis-vis.onrender.com/stats) | Compare up to eight players: titles, meetings, win rate, serve, return, break points, thrillers |
| [DSTennis](https://tennis-vis.onrender.com/ds) | Regressions on player features, such as height and ace rate |

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs Python and the packages.

```sh
uv sync
uv run python app.py                    # http://127.0.0.1:8050
uv run python -m tennisvis update       # newest results, about half a minute
uv run pytest
```

## How it works

```
archive (to June 2026)  ──►  data/base   committed, never changes         ┐
                                                                          ├─►  DuckDB  ──►  pages
TennisMyLife (daily)    ──►  data/live   built on each machine, not in git ┘
```

- **Nothing is done by hand.** The running site looks for new results twice a day, rebuilds the recent seasons in a separate process, and shows them only if every data check passes. If a source fails, the site keeps the data it has.
- **GitHub Actions** run the tests on every push, start the site in the same 512 MB that the host gives it, and check the live site and the sources every week. A failure sends an email.
- **AI agents** find the workflows, rules and pitfalls in [AGENTS.md](AGENTS.md).

| Folder | Contents |
| --- | --- |
| `app.py`, `pages/`, `assets/` | The site: frame, one file per page, style and browser code |
| `tennisvis/` | Queries, metrics, charts and shared page parts |
| `tennisvis/pipeline/` | Download, merge, tournament levels, Elo, rankings and data checks |
| `data/base/` | The committed data, as Parquet files |
| `tests/` | Tests of the data, the site and the server |
| `archive/` | Everything from versions 1 and 2: notebooks, scraped files and old tables ([what is where](archive/README.md)) |

## Data and licence

The code is under the [MIT licence](LICENSE). The data is not: it is for **non-commercial use only**.

- Matches, players and rankings to June 2026 come from [Jeff Sackmann / Tennis Abstract](https://github.com/JeffSackmann), licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). `data/base` is a changed version under the same licence ([details](data/README.md)).
- Later results come from [TennisMyLife](https://stats.tennismylife.org). They are downloaded by each running copy and are not part of this repository.
- Men's rankings after 8 June 2026 are estimated from results and marked as such.

Made with heart for tennis lovers by Jerry Cheng.
