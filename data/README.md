# Data

| Folder | In git | What it is |
| --- | --- | --- |
| `base/sealed` | yes | Seasons before 2025, all official ranking lists, and what every update starts from: the matches of the archive since 2025, the facts about players and the ratings at the end of 2024 |
| `base/recent` | yes | Seasons from 2025 to June 2026, players and ratings, from the archive alone |
| `live` | no | The same tables as `base/recent`, extended with TennisMyLife results. Built by `python -m tennisvis update` |
| `raw` | no | Downloads |

## Licence of `base`

`data/base` is adapted from the tennis datasets of [Jeff Sackmann / Tennis Abstract](https://github.com/JeffSackmann) and is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): credit the source, no commercial use, and share changed versions under the same licence.

Changes made here: men and women merged into one format, tournament names and levels unified, players matched, impossible values removed, Elo ratings and season totals added, matches from before 1980 that the archive lacks added from earlier versions of this site, and a few Grand Slam finals added by hand from Wikipedia. The archive copy used is [Aneeshers/tennis-sackmann-archive](https://huggingface.co/datasets/Aneeshers/tennis-sackmann-archive), at the revision named in `tennisvis/config.py`.

TennisMyLife files, and anything built from them, must not be committed.

## Main tables

- `apps`: one row per player per match, so every match appears twice. Score is always written winner first. Statistics of the opponent start with `opp_`.
- `events`: one row per tournament edition, with champion and final score.
- `seasons`: totals per player, season, level and surface.
- `ranks`, `top`, `estimates`: official lists, their Top 100, and estimated men's lists after June 2026.
- `ratings`: latest and highest Elo per player, overall and by surface.
- `players`: profile, totals and current rank.

Player ids start with `M` or `W`: `M104925` is Novak Djokovic, `W200033` is Serena Williams.
Levels (`tier`): `G` Grand Slam, `F` tour finals, `M` 1000, `O` Olympics, `500`, `250`, `T` other tour events, `D` team events, `Q` qualifying, `C` Challenger or WTA 125, `I` ITF, `E` exhibition, `J` junior.
