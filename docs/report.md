# CMPE 48A Term Project

**Practice exam on Google Cloud**

Mustafa Ocak

The system is a short practice exam. A student logs in, opens one of three original math papers, answers it, and hands it in. Two services in Kubernetes share one image. `exam-api` serves the page, the login, the paper, and the hand-in. `result-api` serves the score and the coach table. A load balancer is the only public entrance. PostgreSQL runs on a virtual machine. Handing in saves the paper in one transaction and publishes a message. A Cloud Function scores the paper afterward and writes one file. The result service shows the score when that file exists. Locust, on the laptop, sends the same calls the site sends.

Source and deploy files: [github.com/mustafaocakxyz/cmpe48a-exam](https://github.com/mustafaocakxyz/cmpe48a-exam)

Live site: [http://8.232.37.108](http://8.232.37.108)

Demo video: [Watch](https://drive.google.com/file/d/1MAASI5yNfeZTDj3-1Luz_MHydUpd_WNw/view?usp=sharing)

## Architecture

![Practice exam on Google Cloud](exam-architecture.png)

A student and Locust both talk to the load balancer over HTTP. The balancer sends `/results` and `/coach` to `result-api`. Every other path goes to `exam-api`. Opening a paper only touches the database. Handing in does five steps:

1. `exam-api` locks the attempt and saves the answers. A second submit on the same paper is refused.
2. The attempt becomes `submitted`. If the 300-second clock has already hit zero, the row is marked late.
3. `exam-api` publishes one message and returns. The page says the answers were received. It does not wait for the score.
4. Pub/Sub delivers the message to the function. The message already carries the answers and the correct letter, so the function never reads the database. It writes `scores/{attempt_id}.json`, with the score, the late flag, a right and wrong count per chapter, and the wrong questions.
5. The next read of `/results/{id}` on `result-api` finds that file and shows the score. That read is what marks the row `scored`.

One file from the bucket is saved as `docs/metrics/score-example.json`. Attempt 2199 scored 1 out of 8, on time, with a count for each of the four chapters: Gerçek Sayılar, Üslü İfadeler, Problemler, and Sayma.

Each paper has 8 questions and a 5-minute clock. The questions were written for this project. A student can have one open attempt per exam. After it is handed in, a new attempt is allowed. The coach login sees a table of attempts.

Each service has its own autoscaler. A busy service can add a copy while the other stays at one. Both start at one copy and stop at three. The node is one `e2-medium`. It keeps about one CPU for itself, and each copy asks for 0.1 CPU, so about three copies fit in total. A second copy of one service and a second copy of the other do not both fit.

## What was deployed

| Piece | Setting |
|---|---|
| Cluster | Zonal Standard, `us-central1-a`, one `e2-medium`, 30 GB standard disk. No node autoscaling. The node pool is named `api` and can publish to Pub/Sub. |
| exam-api | The page, login, paper, and hand-in. One copy to start, up to three. Each copy is capped at 0.1 vCPU and 256 MiB. The autoscaler adds a copy when average CPU stays above 70% of that 0.1 vCPU. |
| result-api | `/results` and `/coach`. Same image, same limits, its own autoscaler from one to three copies. |
| Load balancer | The only public entrance, at `http://8.232.37.108`. Health checks use `/live`. The backend timeout is 120 seconds. |
| Database | `exam-db`, `e2-micro`, Debian, PostgreSQL 17, 20 GB standard disk, no public address. Port 5432 accepts traffic only from the pod network `10.24.0.0/14`. |
| Topic | `exam-submitted`. |
| Function | 2nd gen, Python 3.12, 256 MB, Pub/Sub trigger, region `us-central1`. |
| Bucket | `cmpe48a-exam-scores`, region `us-central1`. |

The database address, the token secret, the topic, and the bucket name are in the Kubernetes secret `exam-api`, not in the repository. The function is not a service in the cluster. The browser never calls it.

## How it was deployed

The manifests are in `k8s/`. This is what each step does, and why it comes in this order. Project `cmpe48a-exam`, region `us-central1`, zone `us-central1-a`.

1. Turn on the APIs for Compute Engine, Kubernetes, Cloud Functions, Cloud Storage, Artifact Registry, Cloud Build, Pub/Sub, Eventarc, and Cloud Run. A 2nd-generation function does not need an App Engine app.

2. Create the bucket `cmpe48a-exam-scores` in `us-central1`, and the topic `exam-submitted`. Deploy the function `score-attempt` from the `function` folder: Python 3.12, 256 MB, triggered by that topic. The bucket name is an environment variable on the function. A message on the topic is what runs it. The function's HTTP address is not part of the hand-in.

3. Create a Docker repository named `exam`, build the API image for `linux/amd64`, and push it. The laptop builds for an Apple chip. The cluster node is the other chip, so an image built without that flag will not start. The same image is used for both services. The `ROLE` environment variable decides which paths a copy serves.

4. Create the cluster `exam`: one `e2-medium`, a 30 GB standard disk, one zone, no extra nodes. Download credentials so `kubectl` talks to this cluster. The node pool is named `api` and uses the `cloud-platform` scope, so a copy can publish to Pub/Sub.

5. Create the virtual machine `exam-db` in the same zone: `e2-micro`, Debian, 20 GB standard disk, no public address. Install PostgreSQL with `scripts/setup-postgres.sh`. The machine cannot download packages with no public address, so a temporary address is added for the install and removed when it finishes. A firewall rule then opens port 5432 only from the pod range `10.24.0.0/14` to that machine. PostgreSQL listens on the internal address `10.128.0.4`.

6. Put the database URL, the token secret, the topic, and the bucket name in the Kubernetes secret `exam-api`. Apply the two deployments, the two services, the two autoscalers, and the load balancer. Each copy asks for 100m CPU. A request of 250m was tried first, and a second copy stayed pending, because the node keeps about one CPU for itself and only about 940m is left for pods. The cap is therefore 100m, and each autoscaler stops at 3 copies. A rolling update uses `maxSurge: 0` and `maxUnavailable: 1`, so a new copy can replace an old one on a full node. The load balancer's health check is `GET /live`, because `result-api` does not serve the page. A copy is ready for traffic only when `GET /health` can reach PostgreSQL.

7. The public address is the load balancer's address. `http://8.232.37.108/` returns the exam page when `exam-api` can reach PostgreSQL.

## Load test

The five mixes are aimed at the two services and the load balancer.

What was measured: how long the hand-in took to be accepted, how long until the score file existed, how long a score read took, median and 95th-percentile latency, requests per second, error rate, CPU, memory, and how many copies of each service were ready.

Locust uses the accounts `s1` through `s200`, so the students do not share one attempt. A user waits 0.1–0.5 seconds between actions. Fifty users, started at 10 per second. A user who finishes a paper starts another. `scripts/run-series.sh` is the exact sequence. The host was `http://8.232.37.108`.

| Run | Who | How long |
|---|---|---|
| Hand-ins | 50 users handing papers in. Even-numbered students wait 305 seconds, past the 300-second clock, then hand in. This run does not read scores. | 8 minutes |
| Score checks | 50 users. Each logs in, opens the exam list once, then only reads a score. | 5 minutes |
| Handoff | 50 users hand papers in for 60 seconds, then only check scores. | 6 minutes |
| One file | 50 users submit the same paper twice at the same moment, then wait for the one score file. | 5 minutes |
| Both doors | 50 users through the load balancer. Even-numbered students only check scores. Odd-numbered students only hand papers in. | 5 minutes |

The series ran from 08:43 to 09:20, Turkey time, on 10 December 2026. There is a 90-second gap between runs so a quiet service can drop back toward one copy.

### Results

Error rate is failed requests divided by all requests. Latency in the first table is in milliseconds, for every call in the run. Requests per second is the average over the whole run, including the ramp. A 502 from the load balancer is a failure. A 409 on a second submit is counted as success.

| Run | Users | Requests | Failed | Error | Median | 95th | Req/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Hand-ins | 50 | 4,847 | 11 | 0.23% | 1,900 | 6,500 | 10.10 |
| Score checks | 50 | 1,637 | 1,304 | 79.66% | 170 | 51,000 | 5.46 |
| Handoff | 50 | 3,515 | 2,665 | 75.82% | 170 | 56,000 | 9.80 |
| One file | 50 | 2,409 | 252 | 10.46% | 2,100 | 53,000 | 8.03 |
| Both doors | 50 | 4,907 | 3,433 | 69.96% | 170 | 16,000 | 16.36 |

Checks: 11 / 4,847 = 0.23%, 1,304 / 1,637 = 79.66%, 2,665 / 3,515 = 75.82%, 252 / 2,409 = 10.46%, and 3,433 / 4,907 = 69.96%.

The hand-in call and the wait for the score file are separate. The score read is the call to `/results/{id}`.

| Run | Hand-in calls | Hand-in median | Score reads | Score-read median | Score-wait calls | Score-wait median |
|---|---:|---:|---:|---:|---:|---:|
| Hand-ins | 1,167 | 4.1 s | 0 | — | 0 | — |
| Score checks | 0 | — | 1,538 | 0.17 s | 0 | — |
| Handoff | 110 | 16 s | 2,836 | 0.17 s | 178 | 56 s |
| One file | 751 | 3.8 s | 343 | 0.17 s | 100 | 54 s |
| Both doors | 262 | 9.4 s | 2,467 | 0.17 s | 0 | — |

Hand-ins stored 1,165 papers, and the function wrote a file for all 1,165. The 25 even-numbered students each handed in one paper, and all 25 were marked late. The odd-numbered students did not wait, and 1,137 of their papers were on time. Three more were late, because that attempt was already past the clock. This run does not read scores, so `result-api` was not part of it. Eleven calls failed, all of them a 502 while `exam-api` restarted once. The hand-in median was 4.1 seconds.

Score checks stored no papers. Each user logged in and opened the exam list once, which is the only work `exam-api` did, and then read one existing score for five minutes. 1,303 of the 1,538 score reads failed. 1,300 of those failures were `502 Bad Gateway`. The median stayed at 0.17 seconds because a 502 comes back quickly. The 95th percentile of the score reads was 52 seconds, which is a read that waited while a copy was restarting.

Handoff stored 109 papers and 109 score files, matching 110 hand-in calls with 1 failure. For the first minute `exam-api` was the busy service. After that it fell back to one quiet copy, and `result-api` took the score checks. 2,656 of the 2,836 score reads were 502s. All 178 score waits that finished found the file. The wait median was 56 seconds, because a score read inside that wait can sit until the copy is back. The hand-in median was 16 seconds.

One file stored 376 papers and 376 score files. Locust completed 747 hand-in calls, from 751 calls with 4 failures. The calls above 376 are the second tap. The API answers that tap with 409, and Locust counts 409 as success. The second tap did not write a second file. All 100 score waits in this run found a file. The wait median was 54 seconds. The hand-in median was 3.8 seconds. 238 of the 252 failures were score reads that got a 502. The hand-in path itself lost 4 calls.

Both doors stored 256 papers, all of them from the odd-numbered students, matching 262 hand-in calls with 6 failures. 255 of those papers had a score file. The even-numbered students only checked scores. 2,243 of 2,467 score reads were 502s, and 1,076 of 1,471 exam-list calls were 502s. Those exam-list calls are the even-numbered students retrying after a bad response. The two doors were both busy, and the failures sat on whichever service was restarting.

The restarts have one cause. A copy on the 0.1 vCPU cap does not answer the liveness probe within one second. Kubernetes restarts it. The load balancer then has no healthy copy for a moment and returns 502. Sampled memory did not exceed 164 MiB of the 256 MiB limit, so the restarts were from CPU. The database was not full. One sample reached 46.6% CPU, at the start of the score checks. The other 72 samples stayed under 5%, and the median was 1.5%. Memory on that machine stayed between 44% and 60%.

After the series the page at `http://8.232.37.108/` returned 200. Each autoscaler was on its way back toward one copy.

### Charts

The time axis is Turkey time on 10 December 2026. The bands are the five runs, in order: hand-ins, score checks, handoff, one file, and both doors. Blue is `exam-api`. Orange is `result-api`.

CPU of each copy. A line sits near 5 millicores while that service is idle, and on the 100m cap while it is the busy one. During hand-ins the blue lines are on the cap and the orange line stays near the bottom. During score checks that swaps.

![CPU of each copy during the load test](metrics/gke-cpu.png)

Memory of each copy. Usage does not exceed 164 MiB of the 256 MiB allowed.

![Memory of each copy during the load test](metrics/gke-memory.png)

Copies of each service. The solid line is how many were ready. The dashed line is how many the autoscaler wanted. The wanted line goes to 3 for the busy service. The ready line reaches 2 and falls to 0 while a copy restarts. The idle service stays at 1. In both doors, `result-api` reaches 2 ready copies while `exam-api` wants a second copy and does not get one. The node does not have room for both.

![Copies of each service during the load test](metrics/gke-replicas.png)

Database CPU, virtual machine `exam-db`. One sample at the start of the score checks reaches about 47%. The rest of the line stays under 5%.

![Database CPU during the load test](metrics/vm-cpu.png)

Database memory, same machine.

![Database memory during the load test](metrics/vm-memory.png)

Hand-in time, score read, and score-file wait. This chart is from the Locust logs. The blue line is how long the API took to say the answers were received. The green line is a score read. The orange line is the median time until the score file existed, and it appears in the two runs that wait for the file. The orange line stays near 55 seconds, above the blue line. The green line drops to about 0.2 seconds once most reads, including the fast 502s, are in the median.

![Hand-in time, score read, and score-file wait](metrics/score-wait.png)

## Cost

Prices are US-dollar list prices for `us-central1`, for a month of 730 hours. The console shows the same account in Turkish lira.

| Piece | Monthly price | Charged |
|---|---:|---:|
| `e2-medium` node | $24.46 | $24.46 |
| Public IPv4 on that node, $0.005 × 730 hours | $3.65 | $3.65 |
| Standard disks, (50 − 30) GiB × $0.04 | $0.80 | $0.80 |
| Load balancer forwarding rule, $0.025 × 730 hours | $18.25 | $18.25 |
| `e2-micro` compute | free tier, one machine in this region | $0 |
| Zonal cluster management, $0.10 × 730 hours = $73.00 | covered by the $74.40 monthly credit | $0 |
| Function, topic, and bucket | inside the free allowances at this size | $0 |
| **Total if left on all month** | | **$47.16** |

The charged lines add as $24.46 + $3.65 + $0.80 + $18.25 = $47.16. That is under a sixth of the $300 trial. The disk line uses the 30 GiB-month free allowance, so only 20 GiB of the 50 GiB is billed. The node's public address is still billed, and clients do not use it. The load balancer is the entrance, and its hourly charge is the forwarding rule. The node count does not grow.

The trial on this account ends on 23 December 2026. On 11 December the command line still had no usage rows for this project. The comparison with the $300 trial is the list price above.

## What the test showed

The hand-in returns before the score exists. In the handoff the score file took 56 seconds and the hand-in took 16. In the one-file run the file took 54 seconds and the hand-in took 3.8. Every score wait that finished found the file. A second tap does not create a second paper or a second file: 376 papers, 376 score files, 747 completed hand-in calls. A student who waits past the clock is marked late: all 25 even-numbered students in the hand-in run.

The two services scale apart. Hand-ins put `exam-api` on the 100m cap and left `result-api` at one copy, near 5 millicores. Score checks did the opposite. The handoff shows the same swap inside one run. Both doors made both services want another copy, and the node only had room for one of them to get it.

The copies did not stay up while that happened. Once a service sat on 0.1 vCPU, the liveness probe failed and Kubernetes restarted the copy. The load balancer answered 502 until a copy was ready again. That is 80% of the calls in the score checks, 76% in the handoff, and 70% in both doors. The hand-in run, which never called the result service, lost 0.23%. The database still had spare CPU and memory, apart from one sample at 47%. The monthly run rate, $47.16, fits in the trial with room to spare.
