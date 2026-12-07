#!/bin/bash
# Sample API CPU, memory, and ready copies until SERIES_DONE is in results/series.log.
set -u
cd "$(dirname "$0")/.."
mkdir -p results
CTX=gke_cmpe48a-exam_us-central1-a_exam
OUT=results/samples.tsv
echo -e "time_utc\treplicas\tcpu_pct\tpods" > "$OUT"
for _ in $(seq 1 200); do
  if grep -q '^SERIES_DONE ' results/series.log 2>/dev/null; then
    break
  fi
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  replicas=$(kubectl --context "$CTX" get deploy exam-api -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo "?")
  cpu=$(kubectl --context "$CTX" get hpa exam-api -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}' 2>/dev/null || echo "?")
  pods=$(kubectl --context "$CTX" top pods -l app=exam-api --no-headers 2>/dev/null | tr '\n' '|' | tr '\t' ' ')
  echo -e "${ts}\t${replicas}\t${cpu}\t${pods}" >> "$OUT"
  sleep 15
done
