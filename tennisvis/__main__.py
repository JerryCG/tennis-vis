"""Command line: python -m tennisvis <command>

  update   download new results, rebuild the recent seasons, check them   (about half a minute)
  status   what data is being served and how fresh it is
  check    run every data check on the data being served
  base     rebuild the committed base from the archive   (rarely needed; downloads 465 MB the first time)
"""

import argparse
import contextlib
import json
import os
import shutil
import sys
import time
from pathlib import Path


def visitors_first():
    """On Linux, let the web server go first when the processor is busy, and stop this process first if memory runs out."""
    with contextlib.suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("1000")
    with contextlib.suppress(OSError, AttributeError):
        os.nice(19)


def update(args):
    visitors_first()
    from . import live
    from .config import BASE, LIVE
    from .pipeline import build, check, fetch
    say = (lambda *a: None) if args.quiet else print
    t = time.time()
    if not args.no_download:
        status = fetch.fetch_live()
        changed = sum(s == "updated" for s in status.values())
        say(f"Downloaded {changed} changed files of {len(status)}.")
        used = LIVE / live.BUILT_FROM
        if live.builds() and used.exists() and used.read_text(encoding="utf-8") == fetch.state() and not args.force:
            (live.builds()[0] / live.READY).touch()
            say("Nothing new. The current data stays.")
            return 0
    sources = fetch.state()
    out, meta = build.build_live()
    store = live.open_store(out)
    bad = check.problems(store, base_matches=json.loads((BASE / "recent" / "meta.json").read_text(encoding="utf-8"))["matches"])
    store.con.close()
    (LIVE / live.BUILT_FROM).write_text(sources, encoding="utf-8")
    if bad:
        shutil.rmtree(out, ignore_errors=True)
        print("REJECTED, the old data stays:\n- " + "\n- ".join(bad), file=sys.stderr)
        return 1
    (out / live.READY).write_text(json.loads((BASE / "recent" / "meta.json").read_text(encoding="utf-8"))["built"])
    live.prune()
    say(f"PASS: {meta['matches']:,} matches, men through {meta['through']['M']['tour']}, women through {meta['through']['W']['tour']} "
        f"({time.time() - t:.0f} s).")
    for tour, n in meta["merge"].items():
        say(f"  {tour}: " + ", ".join(f"{k} {v:,}" for k, v in n.items()))
    return 0


def status(args):
    from . import live
    print(json.dumps(live.open_store().meta, indent=1))
    return 0


def check_all(args):
    from . import live
    from .pipeline import check
    store = live.open_store()
    bad = check.problems(store, fresh_days=args.fresh_days)
    print("PASS: every data check holds." if not bad else "FAIL:\n- " + "\n- ".join(bad))
    return bool(bad)


def base(args):
    from .pipeline import build, fetch
    if not args.no_download:
        got = fetch.fetch_archive()
        print(f"Archive: {len(got)} files, {sum(s == 'updated' for s in got.values())} downloaded.")
    meta = build.build_base()
    print(f"Base built: {meta['matches']:,} matches, {meta['players']:,} players.")
    return check_all(argparse.Namespace(fresh_days=None))


def main():
    p = argparse.ArgumentParser(prog="python -m tennisvis", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    u = sub.add_parser("update")
    u.add_argument("--quiet", action="store_true")
    u.add_argument("--force", action="store_true", help="rebuild even if no file changed")
    u.add_argument("--no-download", action="store_true", help="use the files already downloaded")
    u.set_defaults(run=update)
    sub.add_parser("status").set_defaults(run=status)
    c = sub.add_parser("check")
    c.add_argument("--fresh-days", type=int, default=None, help="also fail if the newest result is older than this")
    c.set_defaults(run=check_all)
    b = sub.add_parser("base")
    b.add_argument("--no-download", action="store_true")
    b.set_defaults(run=base)
    args = p.parse_args()
    sys.exit(args.run(args))


if __name__ == "__main__":
    main()
