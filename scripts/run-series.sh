#!/bin/bash
# Five Locust runs against the live exam site. Continues after a run that reports errors.
set -u
cd "$(dirname "$0")/.."
mkdir -p results
HOST="${EXAM_HOST:-http://34.69.235.50:30080}"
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
  sleep 15
}

echo "SERIES $(date -u +%Y-%m-%dT%H:%M:%SZ) host=$HOST" | tee -a "$LOG"
run read -u 50 -r 10 -t 5m
run submit -u 50 -r 10 -t 5m
run double -u 50 -r 10 -t 5m
# Even students wait 305s, past the 300s exam clock, before handing in.
run late -u 50 -r 10 -t 8m
run bell -u 200 -r 50 -t 5m
echo "SERIES_DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"
