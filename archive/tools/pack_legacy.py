"""Pack the old per-player text files into one Parquet snapshot, losslessly.

The v2 project kept one CSV-like .txt file per player (about 66,000 files).
This reads them straight from git, writes a single compressed Parquet file per
tour, then rebuilds every file from the snapshot and compares it with git.

Usage:  python archive/tools/pack_legacy.py m     (or w)
        python archive/tools/pack_legacy.py m --verify-only
Set LEGACY_REV to a commit that still has the text files (default: cb3e1eedd).
"""
import hashlib, os, subprocess, sys, tarfile
import pyarrow as pa, pyarrow.parquet as pq

REV = os.environ.get("LEGACY_REV", "cb3e1eedd")
OUT = os.path.join(os.path.dirname(__file__), "..", "legacy-matches")


def read_git(tour):
    """Yield (player, text) for each old file, with newlines normalised."""
    p = subprocess.Popen(["git", "archive", REV, f"{tour}/matches/txt"], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
        for m in tar:
            if m.isfile() and m.name.endswith(".txt"):
                raw = tar.extractfile(m).read().replace(b"\r\n", b"\n")
                yield m.name.rsplit("/", 1)[1][:-4], raw.decode("utf-8")
    if p.wait():
        raise SystemExit("git archive failed")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pack(tour):
    header, cols, players, counts, boms = None, None, [], [], []
    for player, text in read_git(tour):
        boms.append(text.startswith("\ufeff"))  # some files were saved without one
        lines = text.removeprefix("\ufeff").split("\n")
        assert lines[-1] == "", f"{player}: no newline at end of file"
        if header is None:
            header = lines[0]
            cols = [[] for _ in header.split(",")]
        assert lines[0] == header, f"{player}: different header"
        for line in lines[1:-1]:
            row = line.split(",")
            assert len(row) == len(cols), f"{player}: wrong column count"
            for c, v in zip(cols, row):
                c.append(v)
        players.append(player)
        counts.append(len(lines) - 2)
    names = header.split(",")
    # Rows stay in file order, so (player, n_rows) is enough to rebuild each file.
    table = pa.table({n: pa.array(c, pa.string()) for n, c in zip(names, cols)})
    index = pa.table({"player": players, "n_rows": pa.array(counts, pa.int32()), "bom": boms})
    index = index.replace_schema_metadata({"header": header})
    os.makedirs(OUT, exist_ok=True)
    pq.write_table(table, f"{OUT}/{tour}_matches.parquet", compression="zstd", compression_level=19)
    pq.write_table(index, f"{OUT}/{tour}_players.parquet", compression="zstd")


def verify(tour):
    index = pq.read_table(f"{OUT}/{tour}_players.parquet")
    header = index.schema.metadata[b"header"].decode("utf-8")
    table = pq.read_table(f"{OUT}/{tour}_matches.parquet")
    cols = [c.to_pylist() for c in table.columns]
    rows = [",".join(r) for r in zip(*cols)]
    pos, rebuilt = 0, {}
    for player, n, bom in zip(*(index[c].to_pylist() for c in ("player", "n_rows", "bom"))):
        rebuilt[player] = digest("\ufeff" * bom + "\n".join([header, *rows[pos:pos + n], ""]))
        pos += n
    seen = bad = 0
    for player, text in read_git(tour):
        seen += 1
        bad += rebuilt.get(player) != digest(text)
    ok = bad == 0 and seen == len(rebuilt) and pos == len(rows)
    size = os.path.getsize(f"{OUT}/{tour}_matches.parquet") / 1e6
    print(f"[{tour}] files in git {seen}, in snapshot {len(rebuilt)}, rows {len(rows)}, "
          f"mismatches {bad}, size {size:.1f} MB -> {'IDENTICAL' if ok else 'FAILED'}")
    return ok


if __name__ == "__main__":
    tour = sys.argv[1]
    if "--verify-only" not in sys.argv:
        pack(tour)
    sys.exit(0 if verify(tour) else 1)
