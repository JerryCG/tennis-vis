# Archive

Files from versions 1 and 2 (2022 to 2026). The site does not need them. The pipeline reads the two sets of Parquet files when `data/base` is rebuilt.

| File | What it holds |
| --- | --- |
| `legacy-matches/` | The 65,919 per-player match files scraped from Tennis Abstract (men to April 2025, women to May 2024). Every original can be rebuilt exactly, and was checked against git |
| `legacy-rankings.parquet` | The 2,361 weekly ATP lists, 1973 to 2026 |
| `v2-files.zip` | 2,393 original files, byte for byte: ranking lists, Flourish imports, title and leader tables, player lists, old README, requirements and Procfile |
| `notebooks/` | The six notebooks that scraped and processed the data |
| `2023logonew.png` | The New Year 2023 banner |
| `tools/` | The scripts that packed and checked all this, and the one that made `tennisvis/pipeline/maps/men_profiles.csv` |

Every removed file is also still in git history. For example: `git show 289117704:"m/matches/txt/Rafael Nadal.txt"`.

The scraping notebooks no longer work and should not be revived: Tennis Abstract's robots.txt disallows those pages.
