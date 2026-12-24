#!/usr/bin/env bash
# Start the site as Render does, in 512 MB, and visit every page. Linux only (needs systemd).
# With EXPECT_REFRESH=1 it also waits for the background update to put new data live.
set -euo pipefail
export PORT=10000
cleanup() { sudo systemctl stop tennisvis-test.service >/dev/null 2>&1 || true; }
trap cleanup EXIT

sudo systemd-run --unit tennisvis-test --collect --uid "$(id -u)" --working-directory "$PWD" \
  -p MemoryMax=512M -p MemorySwapMax=0 -p MemoryAccounting=yes \
  -E PATH="$PATH" -E PORT="$PORT" -E LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" -E TENNISVIS_OFFLINE="${TENNISVIS_OFFLINE:-0}" \
  "$(command -v gunicorn)" --preload app:server

fail() { echo "FAILED: $1"; sudo journalctl -u tennisvis-test --no-pager | tail -60; exit 1; }
memory() { echo "memory: now $(( $(systemctl show -P MemoryCurrent tennisvis-test) >> 20 )) MB, peak $(( $(systemctl show -P MemoryPeak tennisvis-test) >> 20 )) MB of 512"; }

for i in $(seq 60); do curl -fsS -m 5 "localhost:$PORT/healthz" -o /tmp/health.json 2>/dev/null && break; sleep 1; done
[ -s /tmp/health.json ] || fail "the server did not start"
cat /tmp/health.json; memory

if [ "${EXPECT_REFRESH:-0}" = "1" ]; then
  before=$(python -c "import json; print(json.load(open('/tmp/health.json'))['built'])")
  for i in $(seq 60); do
    sleep 5
    now=$(curl -fsS -m 10 "localhost:$PORT/healthz" | python -c "import json, sys; print(json.load(sys.stdin)['built'])")
    [ "$now" != "$before" ] && break
  done
  [ "$now" != "$before" ] || fail "the background update put no new data live"
  echo "updated: $before -> $now"; memory
fi

python tests/visit.py "http://localhost:$PORT" || fail "a page did not answer"
memory
sudo journalctl -u tennisvis-test --no-pager | grep -iE "traceback|out of memory|killed|SIGKILL" && fail "errors in the server log"
echo "PASS"
