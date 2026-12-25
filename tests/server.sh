#!/usr/bin/env bash
# Start the site as Render does, in 512 MB, and visit every page. Linux only (needs systemd).
# With EXPECT_REFRESH=1 it also waits for the background update to put new data live, while visitors ask for pages.
# CPU=50% gives the server half a processor.
# With TENNISVIS_RENEW=<MB> it also makes sure that the worker is replaced when it gets that large.
set -euo pipefail
export PORT=10000
cleanup() { sudo systemctl stop tennisvis-test.service >/dev/null 2>&1 || true; }
trap cleanup EXIT

sudo systemd-run --unit tennisvis-test ${CPU:+-p CPUQuota=$CPU} -p OOMPolicy=continue --collect --uid "$(id -u)" --working-directory "$PWD" \
  -p MemoryMax=512M -p MemorySwapMax=0 -p MemoryAccounting=yes \
  -E PATH="$PATH" -E PORT="$PORT" -E TENNISVIS_RENEW="${TENNISVIS_RENEW:-400}" -E LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" -E TENNISVIS_OFFLINE="${TENNISVIS_OFFLINE:-0}" \
  "$(command -v gunicorn)" --preload app:server

fail() { echo "FAILED: $1"; sudo journalctl -u tennisvis-test --no-pager | tail -60; exit 1; }
memory() { echo "memory: now $(( $(systemctl show -P MemoryCurrent tennisvis-test) >> 20 )) MB, peak $(( $(systemctl show -P MemoryPeak tennisvis-test) >> 20 )) MB of 512"; }

for i in $(seq 60); do curl -fsS -m 5 "localhost:$PORT/healthz" -o /tmp/health.json 2>/dev/null && break; sleep 1; done
[ -s /tmp/health.json ] || fail "the server did not start"
cat /tmp/health.json; memory

if [ "${EXPECT_REFRESH:-0}" = "1" ]; then
  before=$(python -c "import json; print(json.load(open('/tmp/health.json'))['built'])")
  python tests/visit.py "http://localhost:$PORT" --many 200 > /tmp/during.txt & visitors=$!
  for i in $(seq 60); do
    sleep 5
    now=$(curl -fsS -m 10 "localhost:$PORT/healthz" | python -c "import json, sys; print(json.load(sys.stdin)['built'])")
    [ "$now" != "$before" ] && break
  done
  [ "$now" != "$before" ] || fail "the background update put no new data live"
  echo "updated: $before -> $now"; memory
  wait $visitors || { cat /tmp/during.txt; fail "a page did not answer during the update"; }
  echo "during the update: $(cat /tmp/during.txt)"; memory
fi

python tests/visit.py "http://localhost:$PORT" || fail "a page did not answer"
memory
python tests/visit.py "http://localhost:$PORT" --many 1000 || fail "a page did not answer on a busy day"
memory
renewed=$(sudo journalctl -u tennisvis-test --no-pager | grep -c "renewing the worker" || true)       # no grep -q: with pipefail it fails when it stops reading early
echo "the worker was renewed $renewed times"
[ -z "${TENNISVIS_RENEW:-}" ] || [ "$renewed" -gt 0 ] || fail "the worker was not renewed at $TENNISVIS_RENEW MB"
sudo journalctl -u tennisvis-test --no-pager | grep -iE "traceback|out of memory|killed|SIGKILL" && fail "errors in the server log"
echo "PASS"
