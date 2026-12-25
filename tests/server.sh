#!/usr/bin/env bash
# Start the site as Render does, in 512 MB, and visit every page. Linux only (needs systemd).
# With EXPECT_REFRESH=1 the server also updates itself: before it opens, in a quiet moment, and while visitors ask for pages.
# CPU=50% gives the server half a processor.
# With TENNISVIS_RENEW=<MB> it also makes sure that the worker is replaced when it gets that large.
set -euo pipefail
export PORT=10000
cleanup() { sudo systemctl stop tennisvis-test.service >/dev/null 2>&1 || true; }
trap cleanup EXIT

sudo systemd-run --unit tennisvis-test ${CPU:+-p CPUQuota=$CPU} -p OOMPolicy=continue --collect --uid "$(id -u)" --working-directory "$PWD" \
  -p MemoryMax=512M -p MemorySwapMax=0 -p MemoryAccounting=yes \
  -E PATH="$PATH" -E PORT="$PORT" -E TENNISVIS_RENEW="${TENNISVIS_RENEW:-400}" -E LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" -E TENNISVIS_OFFLINE="${TENNISVIS_OFFLINE:-0}" \
  -E TENNISVIS_EVERY="${TENNISVIS_EVERY:-43200}" -E TENNISVIS_QUIET="${TENNISVIS_QUIET:-300}" \
  "$(command -v gunicorn)" --preload app:server

log() { sudo journalctl -u tennisvis-test --no-pager; }
fail() { echo "FAILED: $1"; log | grep -v '"GET ' | tail -60; exit 1; }
memory() { echo "memory: now $(( $(systemctl show -P MemoryCurrent tennisvis-test) >> 20 )) MB, peak $(( $(systemctl show -P MemoryPeak tennisvis-test) >> 20 )) MB of 512"; }

for i in $(seq 240); do curl -fsS -m 5 "localhost:$PORT/healthz" -o /tmp/health.json 2>/dev/null && break; sleep 1; done
[ -s /tmp/health.json ] || fail "the server did not start"
cat /tmp/health.json; memory

if [ "${EXPECT_REFRESH:-0}" = "1" ]; then
  built() { curl -fsS -m 20 "localhost:$PORT/healthz" | python -c "import json, sys; print(json.load(sys.stdin)['built'])"; }
  grep -q '"estimated ranking":"2' /tmp/health.json || fail "the server opened without the newest data"
  log | grep "prepare:" || true

  rm -f data/live/built-from              # as if the last build had been stopped, so the next update has something to do
  before=$(built)
  start=$SECONDS
  while [ $((SECONDS - start)) -lt $((TENNISVIS_EVERY + 20)) ]; do
    python tests/visit.py "http://localhost:$PORT" --many 100 > /tmp/due.txt || { cat /tmp/due.txt; fail "a page did not answer while an update was due"; }
  done
  echo "visitors while an update becomes due, at the end: $(cat /tmp/due.txt)"; memory
  [ "$(log | grep -c "refresh: building" || true)" = 0 ] || fail "the update did not wait for the visitors"
  for i in $(seq 60); do now=$(built); [ "$now" != "$before" ] && break; sleep 5; done
  [ "$now" != "$before" ] || fail "no update in a quiet moment"
  echo "updated in a quiet moment: $before -> $now"; memory

  rm -f data/live/built-from
  seen=$(log | grep -c "refresh: building" || true)
  for i in $(seq 90); do [ "$(log | grep -c "refresh: building" || true)" -gt "$seen" ] && break; sleep 2; done
  python tests/visit.py "http://localhost:$PORT" --many 250 > /tmp/during.txt || { cat /tmp/during.txt; fail "a page did not answer during an update"; }
  echo "visitors during an update: $(cat /tmp/during.txt)"
  memory
  log | grep "refresh" || true
fi

python tests/visit.py "http://localhost:$PORT" || fail "a page did not answer"
memory
python tests/visit.py "http://localhost:$PORT" --many "${MANY:-1000}" || fail "a page did not answer on a busy day"
memory
renewed=$(log | grep -c "renewing the worker" || true)       # no grep -q: with pipefail it fails when it stops reading early
echo "the worker was renewed $renewed times"
[ -z "${TENNISVIS_RENEW:-}" ] || [ "$renewed" -gt 0 ] || fail "the worker was not renewed at $TENNISVIS_RENEW MB"
log | grep -iE "traceback|out of memory|killed|SIGKILL" && fail "errors in the server log"
echo "PASS"
