"""One-off: pack the 2,361 scraped ATP top-100 files (m/rank/dates/*.txt) into one Parquet file and verify it.

Usage: python archive/tools/pack_rankings.py m/rank/dates
"""
import csv
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

OUT = Path("archive/legacy-rankings.parquet")
COLS = ["Date", "Rank", "Country", "Image", "Player", "Points"]


def rows(folder):
    for f in sorted(Path(folder).glob("*.txt")):
        with open(f, encoding="utf-8-sig", newline="") as h:
            reader = csv.DictReader(h)
            for i, r in enumerate(reader):
                yield (f.stem, i, *[r.get(c) for c in COLS])


data = list(rows(sys.argv[1]))
names = ["file", "line", *[c.lower() for c in COLS]]
pq.write_table(pa.table(dict(zip(names, map(list, zip(*data)), strict=True))), OUT, compression="zstd", compression_level=19)
back = pq.read_table(OUT).to_pydict()
same = list(zip(*[back[n] for n in names], strict=True)) == data
print("PASS" if same else "FAIL", len({d[0] for d in data}), "files", len(data), "rows", OUT.stat().st_size, "bytes")
sys.exit(not same)
