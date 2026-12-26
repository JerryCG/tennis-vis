#!/usr/bin/env bash
# Start the site as Render does, in 512 MB, and visit every page. Linux only (needs systemd).
# With EXPECT_REFRESH=1 the server also updates itself: before it opens, and between two workers in a quiet moment. Visitors who come meanwhile must only wait.
# With it, at the end, the server also gets a broken source and must go on with the data it has.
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
  built() { curl -fsS -m 120 "localhost:$PORT/healthz" | python -c "import json, sys; print(json.load(sys.stdin)['built'])"; }
  asked() { log | grep -c "making room for a build" || true; }
  grep -q '"estimated ranking":"2' /tmp/health.json || fail "the server opened without the newest data"
  log | grep "prepare:" || true

  rm -f data/live/built-from              # as if there were new results
  before=$(built)
  start=$SECONDS
  while [ $((SECONDS - start)) -lt $((TENNISVIS_EVERY + 20)) ]; do
    python tests/visit.py "http://localhost:$PORT" --many 100 > /tmp/due.txt || { cat /tmp/due.txt; fail "a page did not answer while an update was due"; }
  done
  echo "visitors while an update becomes due, at the end: $(cat /tmp/due.txt)"; memory
  [ "$(asked)" = 0 ] || fail "the update did not wait for the visitors"
  for i in $(seq 120); do [ "$(asked)" -gt 0 ] && break; sleep 1; done
  [ "$(asked)" -gt 0 ] || fail "no update in a quiet moment"
  sleep 3
  curl -fsS -m 1 "localhost:$PORT/healthz" -o /dev/null 2>/dev/null && fail "a worker was alive during the build"
  python tests/visit.py "http://localhost:$PORT" --many 250 > /tmp/during.txt || { cat /tmp/during.txt; fail "a page did not answer during an update"; }
  echo "visitors during an update: $(cat /tmp/during.txt)"
  [ "$(built)" != "$before" ] || fail "the update brought no new data"
  memory
  log | grep -E "live:(prepare|update)" || true
  log | grep "prepare failed" && fail "a build failed"
fi

python tests/visit.py "http://localhost:$PORT" || fail "a page did not answer"
memory
python tests/browse.py "http://localhost:$PORT" --visits "${VISITS:-200}" || fail "a page did not answer what a browser asks for"
memory
python tests/visit.py "http://localhost:$PORT" --many "${MANY:-1000}" || fail "a page did not answer on a busy day"
memory
renewed=$(log | grep -c "renewing the worker" || true)       # no grep -q: with pipefail it fails when it stops reading early
echo "the worker was renewed $renewed times"
[ -z "${TENNISVIS_RENEW:-}" ] || [ "$renewed" -gt 0 ] || fail "the worker was not renewed at $TENNISVIS_RENEW MB"
log | grep -iE "traceback|out of memory|killed|SIGKILL|WORKER TIMEOUT|exited with code" && fail "errors in the server log"

if [ "${EXPECT_REFRESH:-0}" = "1" ]; then       # last, because the log of the failed build may look like an error of the server
  rooms=$(asked); before=$(built)
  printf '<html>\n<body>Maintenance</body>\n</html>\n' > "data/raw/tml/$(date +%Y).csv"
  for i in $(seq 400); do [ "$(asked)" -gt "$rooms" ] && break; sleep 1; done
  [ "$(asked)" -gt "$rooms" ] || fail "no update with the broken file"
  sleep 3
  [ "$(built)" = "$before" ] || fail "a failed build changed the data"
  log | grep "prepare failed" || fail "the broken file was not noticed"
  [ "$(ls -d data/live/2* | wc -l)" -le 2 ] || fail "unfinished builds stay in data/live"
  python tests/visit.py "http://localhost:$PORT" --many 50 || fail "a page did not answer after a failed build"
  memory
fi
echo "PASS"
