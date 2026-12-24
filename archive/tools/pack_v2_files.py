"""Pack the old generated files (ranking lists, title tables, player lists ...) into archive/v2-files.zip.

Every entry is read from a git commit and compared with that commit again after writing, byte for byte.
Usage: python archive/tools/pack_v2_files.py [commit]
"""

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "archive" / "v2-files.zip"
FOLDERS = ("m/rank/", "m/titles/", "m/leaders/", "m/basics/", "m/ds/")
FILES = ("m/matches/txt/Novak Djokovic.xlsx", "mp.txt", "wp.txt", "mwplayerlist.txt", "mwplayerlist_processed.txt", "Procfile", "requirements.txt", "README.md")


def git(*args, data=None):
    return subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def blobs(commit):
    """{path: git object id} of the files to pack."""
    out = {}
    for entry in git("ls-tree", "-r", "-z", commit).decode("utf-8").split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            if path.startswith(FOLDERS) or path in FILES:
                out[path] = meta.split()[2]
    return out


def contents(ids):
    raw, at = git("cat-file", "--batch", data="\n".join(ids).encode() + b"\n"), 0
    for want in ids:
        end = raw.index(b"\n", at)
        name, _, size = raw[at:end].decode().split()
        assert name == want
        yield raw[end + 1:end + 1 + int(size)]
        at = end + 2 + int(size)


def main(commit="HEAD"):
    files = blobs(commit)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_LZMA) as z:
        for path, body in zip(files, contents(list(files.values())), strict=True):
            z.writestr(zipfile.ZipInfo(path, (2026, 3, 2, 0, 0, 0)), body, zipfile.ZIP_LZMA)
    with zipfile.ZipFile(OUT) as z:
        assert sorted(z.namelist()) == sorted(files)
        for path, want in files.items():
            body = z.read(path)
            assert hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest() == want, path
    print(f"{len(files)} files packed and verified against {commit}: {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(*sys.argv[1:])
