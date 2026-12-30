# 果子狸のTennisVis

Tennis careers in charts, for men and women, from the first Wimbledon in 1877 to this week. Live at **[tennis-vis.onrender.com](https://tennis-vis.onrender.com)**.

1.94 million matches, 94,000 players, official rankings since 1973 (men) and 1987 (women), and an Elo rating after every match. Built with Dash, Plotly, D3 and DuckDB. New results arrive by themselves, twice a day.

Press `/` on any page to find a player, a tournament or a page. Two names, as in `nadal v federer`, open their head to head. The sun and moon button switches between day and night. On a phone, "Add to Home screen" in the browser's menu installs the site as an app.

| Page | What you can do there |
| --- | --- |
| [Home](https://tennis-vis.onrender.com/) | The network of all Grand Slam champions, which can grow year by year |
| [Latest](https://tennis-vis.onrender.com/latest) | The Top 10 of both tours, the newest champions and the biggest upsets |
| [Dynamics](https://tennis-vis.onrender.com/dynamics) | The weekly ranking race at any speed, titles of up to eight players by year or age, weeks at No. 1, any old ranking list |
| [GeoTennis](https://tennis-vis.onrender.com/geotennis) | A map of where the Top 100 come from, played over the years, by birthplace or country |
| [Leaderboard](https://tennis-vis.onrender.com/leaderboard) | Titles, weeks at No. 1, wins, serve and return: one board to choose, for any years, surface and level |
| [All Players](https://tennis-vis.onrender.com/players) | Find anyone since 1877 by name or country. Every profile has Slam results, ranking, Elo, seasons, titles and rivals |
| [Head to Head](https://tennis-vis.onrender.com/h2h) | Every meeting of two players, and who the ratings favour |
| [Tournaments](https://tennis-vis.onrender.com/tournaments) | The draw and champions of every edition of every tour event; point at a player to follow them |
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
uv run --with pypdf python -m tennisvis rankings       # newest official rankings (GitHub does it every week)
uv run pytest
```

## How it works

```
archive (to June 2026)  ──►  data/base      committed, never changes         ┐
ATP and WTA (weekly)    ──►  data/official  committed, newer ones on GitHub  ├─►  DuckDB  ──►  pages
TennisMyLife (daily)    ──►  data/live      built on each machine, not in git ┘
```

- **New results need no hand.** The running site looks for new results twice a day in a quiet moment, rebuilds the recent seasons in a separate process, and shows them only if every data check passes. If a source fails, the site keeps the data it has.
- **New ranking lists too.** A GitHub job fetches them on Monday, Wednesday and Friday, tests the site with them and publishes them in the branch `rankings`. The running site finds them there at its next look. Until then a men's week is estimated and marked.
- **GitHub Actions** run the tests on every push, start the site in the same 512 MB that the host gives it, and check the live site and the sources every week. A failure sends an email.
- **The moving charts are drawn in the browser** with D3, in the style of the Flourish charts of earlier versions. Everything they need (scripts, fonts, flags, map) is in `assets/`, so no page depends on another site.
- **AI agents** find the workflows, rules and pitfalls in [AGENTS.md](AGENTS.md).

| Folder | Contents |
| --- | --- |
| `app.py`, `pages/`, `assets/` | The site: frame, one file per page, style and browser code |
| `tennisvis/` | Queries, metrics, charts and shared page parts |
| `tennisvis/pipeline/` | Download, merge, tournament levels, Elo, rankings and data checks |
| `data/base/` | The committed data, as Parquet files |
| `data/official/` | The ranking lists since June 2026, from the ATP and the WTA |
| `tests/` | Tests of the data, the site and the server |
| `tools/` | How the open-source files and the pictures of the logo in `assets/` were made |
| `archive/` | Everything from versions 1 and 2: notebooks, scraped files and old tables ([what is where](archive/README.md)) |

## Data and licence

The code is under the [MIT licence](LICENSE). The fonts, flags, map shapes and D3 in `assets/` have [their own open licences](assets/LICENCES.txt). The logos of the four Grand Slam tournaments belong to the tournaments and are not covered by any of these. The data is different: it is for **non-commercial use only**.

- Matches, players and rankings to June 2026 come from [Jeff Sackmann / Tennis Abstract](https://github.com/JeffSackmann), licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). `data/base` is a changed version under the same licence ([details](data/README.md)).
- Later results come from [TennisMyLife](https://stats.tennismylife.org). They are downloaded by each running copy and are not part of this repository.
- The official rankings after 8 June 2026 come from the tours: the men's from the [ATP's ranking document](https://www.protennislive.com/posting/ramr/singles_entry_numerical.pdf) and its [rankings pages](https://www.atptour.com/en/rankings/singles), the women's from the [WTA's site](https://www.wtatennis.com/rankings/singles). They belong to ATP Tour, Inc. and WTA Tour, Inc., and no open licence covers them. This site is not connected with either tour or endorsed by them.
- Men's Top 100 lists that we could not get are estimated from results and marked as such.
- Nothing here is sold and there are no ads. The site only draws tennis numbers for people who love tennis.

Made with heart for tennis lovers by Jerry Cheng.
