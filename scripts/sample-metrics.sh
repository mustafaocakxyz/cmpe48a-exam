#!/bin/bash
# Sample both services until SERIES_DONE is in results/series.log.
set -u
cd "$(dirname "$0")/.."
mkdir -p results
CTX=gke_cmpe48a-exam_us-central1-a_exam
OUT=results/samples.tsv
echo -e "time_utc\tservice\tready\tdesired\tcpu_pct\tpods" > "$OUT"

sample_one() {
  svc="$1"
  ready=$(kubectl --context "$CTX" get deploy "$svc" -o jsonpath='{.status.readyReplicas}' 2>/dev/null || true)
  desired=$(kubectl --context "$CTX" get hpa "$svc" -o jsonpath='{.status.desiredReplicas}' 2>/dev/null || true)
  cpu=$(kubectl --context "$CTX" get hpa "$svc" -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}' 2>/dev/null || true)
  pods=$(kubectl --context "$CTX" top pods -l "app=${svc}" --no-headers 2>/dev/null | tr '\n' '|' | tr '\t' ' ' || true)
  echo -e "${ts}\t${svc}\t${ready:-0}\t${desired:-0}\t${cpu:-?}\t${pods}" >> "$OUT"
}

for _ in $(seq 1 240); do
  if grep -q '^SERIES_DONE ' results/series.log 2>/dev/null; then
    break
  fi
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  sample_one exam-api
  sample_one result-api
  sleep 15
done
