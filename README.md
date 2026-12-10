# Practice exam

A student opens a short math exam, answers it, and hands it in. The hand-in saves that attempt in one transaction. Scoring happens afterward and writes one score file. The result page shows the score when the file exists.

Two services share one image. `ROLE=exam` serves the page, login, paper, and hand-in. `ROLE=result` serves `/results` and `/coach`. With `ROLE` unset, one process serves every path, which is what the laptop does.

The scoring function runs from a Pub/Sub message and writes `scores/{attempt_id}.json`. PostgreSQL runs on a virtual machine with no public address. On the laptop, with no Pub/Sub topic set, the API writes the score file itself after one second.

## Run it locally

```bash
docker compose up --build
```

Open http://localhost:8081.

| Username | Password | Role |
|---|---|---|
| student | student123 | student |
| coach | coach123 | coach |

`s1` through `s200` use the password `student123`. Locust uses those accounts so the students do not share one attempt.

## What a hand-in does

1. `exam-api` locks the attempt and saves the answers. A second submit on the same paper is refused.
2. The attempt becomes `submitted`. If the exam clock has already hit zero, it is marked late.
3. `exam-api` publishes one message and returns. The student is told the answers were received.
4. The function scores the paper, including a right and wrong count per chapter, and writes one file.
5. The next read of `/results/{id}` on `result-api` finds that file and shows the score.

## Load test

Locust sends the same calls the site sends. `EXAM_MIX` selects the run: `paper`, `score`, `handoff`, `onefile`, or `both`.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-locust.txt
EXAM_MIX=paper .venv/bin/locust -f locustfile.py --headless -u 50 -r 10 -t 8m --host http://localhost:8081
```

`paper` is hand-ins. Even-numbered students wait 305 seconds, past the 300-second clock. `score` only reads scores. `handoff` hands papers in for 60 seconds, then only checks scores. `onefile` submits one paper twice at the same moment. `both` sends even-numbered students to scores and odd-numbered students to the hand-in.

`score-wait` in the Locust table is the time from the hand-in until the score file exists. The submit row is only how fast the API said received.

The live site is http://8.232.37.108. The load balancer sends `/results` and `/coach` to `result-api` and everything else to `exam-api`. `scripts/run-series.sh` runs the five mixes against that address. The charts from 10 December 2026 are in `docs/metrics/`.

Region `us-central1`, zone `us-central1-a`. The manifests are in `k8s/`. Each copy requests 100m CPU and 256Mi memory. Each service has its own autoscaler, from 1 to 3 copies at 70% CPU. The e2-medium keeps about one CPU for the node itself, so about three copies fit in total.
