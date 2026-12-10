#!/bin/bash
# Sample exam-db CPU and memory over IAP until the Locust series finishes.
set -u
cd "$(dirname "$0")/.."
mkdir -p results
OUT=results/vm-samples.tsv
echo -e "time_utc\tcpu_pct\tmem_used_pct\tmem_used_mib" > "$OUT"
remote='a=$(awk "/^cpu /{idle=\$5+\$6; t=0; for(i=2;i<=NF;i++) t+=\$i; print idle, t}" /proc/stat); sleep 1; b=$(awk "/^cpu /{idle=\$5+\$6; t=0; for(i=2;i<=NF;i++) t+=\$i; print idle, t}" /proc/stat); awk -v a="$a" -v b="$b" "BEGIN{split(a,x); split(b,y); printf \"cpu_pct %.1f\\n\", (1-(y[1]-x[1])/(y[2]-x[2]))*100}"; awk "/MemTotal/{t=\$2} /MemAvailable/{m=\$2} END{printf \"mem_used_pct %.1f\\nmem_used_mib %.0f\\n\", (t-m)/t*100, (t-m)/1024}" /proc/meminfo'
for _ in $(seq 1 160); do
  if grep -q '^SERIES_DONE ' results/series.log 2>/dev/null; then
    break
  fi
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  stats=$(gcloud compute ssh exam-db --project=cmpe48a-exam --zone=us-central1-a --tunnel-through-iap --quiet --command="$remote" 2>/dev/null || true)
  cpu=$(printf '%s\n' "$stats" | awk '/cpu_pct/{print $2}')
  mem=$(printf '%s\n' "$stats" | awk '/mem_used_pct/{print $2}')
  mib=$(printf '%s\n' "$stats" | awk '/mem_used_mib/{print $2}')
  echo -e "${ts}\t${cpu:-?}\t${mem:-?}\t${mib:-?}" >> "$OUT"
  sleep 25
done
