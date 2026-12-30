"""Command line: python -m tennisvis <command>

  update   download new results, rebuild the recent seasons, check them   (about half a minute)
  status   what data is being served and how fresh it is
  check    run every data check on the data being served
  rankings add the official lists that came out since the last commit to data/official   (GitHub does it every week for the site; uv run --with pypdf)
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
    if not args.no_download and not args.lists_only and not live.news() and not args.force:
        say("Nothing new. The current data stays.")
        return 0
    sources = fetch.state()
    out, meta = build.build_live(results=not args.lists_only)
    store = live.open_store(out)
    bad = check.problems(store, base_matches=json.loads((BASE / "recent" / "meta.json").read_text(encoding="utf-8"))["matches"])
    store.con.close()
    if bad:
        shutil.rmtree(out, ignore_errors=True)
        print("REJECTED, the old data stays:\n- " + "\n- ".join(bad), file=sys.stderr)
        return 1
    (out / live.READY).write_text(json.loads((BASE / "recent" / "meta.json").read_text(encoding="utf-8"))["built"])
    live.confirm(out)
    if args.lists_only:         # never compared with the source of the results, so the next update stays due
        os.utime(out / live.READY, (0, 0))
        (LIVE / live.BUILT_FROM).unlink(missing_ok=True)
    else:
        (LIVE / live.BUILT_FROM).write_text(sources, encoding="utf-8")      # last: rejected files are not old news, or /healthz would call them compared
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


def rankings(args):
    from . import live
    from .config import ARCHIVE_END, PUBLISHED
    from .pipeline import official
    before = official.take(PUBLISHED) if PUBLISHED.exists() else 0        # first: they have passed the tests, so nobody asks the tours for them again
    n, failed = official.update(live.open_store(), ARCHIVE_END, again=args.again)
    if args.waiting:        # last: a list that the tours still offer is linked again with the names of today
        n += official.take(args.waiting)
    n += before
    print(*(f"FAILED: {x}" for x in failed), f"{n} lists saved in {official.OFFICIAL.relative_to(official.OFFICIAL.parents[2]).as_posix()}." + (" Now run: update --force --no-download" if n else ""), sep="\n")
    return 3 if failed else 0       # the weekly job goes on after a 3, with the lists that came. Any other error stops it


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
    u.add_argument("--lists-only", action="store_true", help="the committed data and the official lists: what a new server shows while the source of the results is down")
    u.set_defaults(run=update)
    sub.add_parser("status").set_defaults(run=status)
    c = sub.add_parser("rankings")
    c.add_argument("--again", action="store_true", help="link all lists once more, after a change of official_links.csv or with a new saved page of the ATP: the files in data/raw/official, and from the WTA also what is not there")
    c.add_argument("--waiting", metavar="FILE", help="then add the lists of this file that we do not hold: those that once failed a test")
    c.set_defaults(run=rankings)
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
