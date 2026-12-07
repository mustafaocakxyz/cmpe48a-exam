# Practice exam

A student opens a short math exam, answers it, and hands it in. The API saves that attempt in one transaction. Scoring happens afterward and writes one score file. The result page shows the score when the file exists.

Two programs:

- The API, on Kubernetes. Login, the paper, saving answers, and the hand-in.
- The scoring function. It runs from a Pub/Sub message and writes `scores/{attempt_id}.json`.

PostgreSQL runs on a virtual machine with no public address. The pages are served by the API. On the laptop, with no Pub/Sub topic set, the API writes the score file itself after one second.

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

1. The API locks the attempt and saves the answers. A second submit on the same paper is refused.
2. The attempt becomes `submitted`. If the exam clock has already hit zero, it is marked late.
3. The API publishes one message and returns. The student is told the answers were received.
4. The function scores the paper, including a right and wrong count per chapter, and writes one file.
5. The next read of the result finds that file and shows the score.

## Load test

Locust sends the same calls the site sends. `EXAM_MIX` selects the run: `read`, `submit`, `double`, `late`, or `bell`.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-locust.txt
EXAM_MIX=read .venv/bin/locust -f locustfile.py --headless -u 50 -r 10 -t 5m --host http://localhost:8081
```

`score-wait` in the Locust table is the time from the hand-in until the score file exists. The submit row is only how fast the API said received.

The live site is http://34.69.235.50:30080. `scripts/run-series.sh` runs the five mixes against that address: reading, handing in, and the double tap for 5 minutes, late papers for 8 minutes, then the bell for 4 minutes. The charts from 7 December 2026 are in `docs/metrics/`.

Region `us-central1`, zone `us-central1-a`. Each API copy requests 100m CPU and 256Mi memory, and the autoscaler runs from 2 to 3 copies at 70% CPU. The e2-medium keeps about one CPU for the node itself, so a fourth copy does not fit.
