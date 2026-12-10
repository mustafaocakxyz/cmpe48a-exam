#!/bin/bash
# Five Locust runs against the load balancer. Continues after a run that reports errors.
set -u
cd "$(dirname "$0")/.."
mkdir -p results
HOST="${EXAM_HOST:-http://8.232.37.108}"
LOG=results/series.log

run() {
  name="$1"
  shift
  echo "START $name $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"
  EXAM_MIX="$name" .venv/bin/locust -f locustfile.py --headless \
    --host "$HOST" \
    --csv "results/$name" \
    --html "results/$name.html" \
    "$@" >> "results/$name.log" 2>&1
  status=$?
  echo "END $name $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=$status" | tee -a "$LOG"
  # Long enough for a quiet service to drop back to one copy.
  sleep 90
}

echo "SERIES $(date -u +%Y-%m-%dT%H:%M:%SZ) host=$HOST" | tee -a "$LOG"
# Even students wait 305s, past the 300s exam clock, before handing in.
run paper -u 50 -r 10 -t 8m
run score -u 50 -r 10 -t 5m
run handoff -u 50 -r 10 -t 6m
run onefile -u 50 -r 10 -t 5m
run both -u 50 -r 10 -t 5m
echo "SERIES_DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"
