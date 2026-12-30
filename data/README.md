# Data

| Folder | In git | What it is |
| --- | --- | --- |
| `base/sealed` | yes | Seasons before 2025, the official ranking lists to 8 June 2026, and what every update starts from: the matches of the archive since 2025, the facts about players and the ratings at the end of 2024 |
| `base/recent` | yes | Seasons from 2025 to June 2026, players and ratings, from the archive alone |
| `official` | yes | Official ranking lists after 8 June 2026, from the ATP and the WTA. Made by `python -m tennisvis rankings` |
| `live` | no | The same tables as `base/recent`, extended with TennisMyLife results and the lists in `official`. Built by `python -m tennisvis update` |
| `raw` | no | Downloads |

## Licence of `base`

`data/base` is adapted from the tennis datasets of [Jeff Sackmann / Tennis Abstract](https://github.com/JeffSackmann) and is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): credit the source, no commercial use, and share changed versions under the same licence.

Changes made here: men and women merged into one format, tournament names and levels unified, players matched, impossible values removed, Elo ratings and season totals added, matches from before 1980 and 42 weeks of men's rankings (nearly all from 1975 to 1979) that the archive lacks added from earlier versions of this site, the Top 100 of two men's lists corrected from there (9 August 2021 and 12 August 2024), and a few Grand Slam finals added by hand from Wikipedia. The archive copy used is [Aneeshers/tennis-sackmann-archive](https://huggingface.co/datasets/Aneeshers/tennis-sackmann-archive), at the revision named in `tennisvis/config.py`.

TennisMyLife files, and anything built from them, must not be committed.

## Rights in `official`

`data/official` is not under the licence above. The lists belong to ATP Tour, Inc. and WTA Tour, Inc., and no open licence covers them. They are here only to draw tennis statistics, not for commercial use, and this project is not connected with the tours or endorsed by them.

Both tours have every list since 15 June 2026. A GitHub job looks for new ones three times a week, because the ATP's document only holds the newest list, and publishes them in the branch `rankings`. An update downloads them from there. Now and then they are committed here. The men's lists before 28 December 2026 were read from the ATP's rankings pages in a browser, that of 14 September from a copy of the page in the Internet Archive.

## Main tables

- `apps`: one row per player per match, so every match appears twice. Score is always written winner first. Statistics of the opponent start with `opp_`.
- `events`: one row per tournament edition, with champion and final score.
- `seasons`: totals per player, season, level and surface.
- `ranks`, `top`, `estimates`: official lists, their Top 100, and estimated men's lists for the weeks without an official one, if there are any.
- `ratings`: latest and highest Elo per player, overall and by surface.
- `players`: profile, totals and current rank.

Player ids start with `M` or `W`: `M104925` is Novak Djokovic, `W200033` is Serena Williams.
Levels (`tier`): `G` Grand Slam, `F` tour finals, `M` 1000, `O` Olympics, `500`, `250`, `T` other tour events, `D` team events, `Q` qualifying, `C` Challenger or WTA 125, `I` ITF, `E` exhibition, `J` junior.
