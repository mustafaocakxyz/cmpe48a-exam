# Practice exam

A student opens a short original math exam, answers it, and hands it in. The API saves the attempt and the answers in one transaction, then returns. A separate function scores the paper and writes one file. The result page shows the score when that file exists.

The live site is http://34.69.235.50:30080. The project is `cmpe48a-exam`, region `us-central1`, zone `us-central1-a`.

## How a hand-in moves

1. The API locks the attempt and saves the answers. A second submit on the same paper is refused.
2. The attempt becomes `submitted`. If the clock has already hit zero, it is marked late.
3. The API publishes one message and returns. The page says the answers were received.
4. The function scores the paper, including a right and wrong count per chapter, and writes `scores/{attempt_id}.json`.
5. The next read of the result finds that file and shows the score.

The function never reads the database. The message already carries the answers and the correct letter. One score file from the bucket is saved as `docs/metrics/score-example.json`. Attempt 1271 scored 3 out of 8, on time, with a right and wrong count for each of the four chapters.

## Diagram

![Practice exam on Google Cloud](exam-architecture.png)

The site and Locust talk to the API over HTTP. The API commits the paper on the virtual machine, then publishes. Pub/Sub delivers the message to the function. The function writes the file. A later read picks that file up.

## Deploy

The container image is `us-central1-docker.pkg.dev/cmpe48a-exam/exam/api:latest`, built for `linux/amd64`. The cluster `exam` is zonal, with one `e2-medium` node. Two API copies run there. Each copy requests 100m CPU and 256Mi memory. The autoscaler is allowed to add a third copy when CPU stays above 70%. A fourth copy does not fit: the node keeps about one CPU for itself. A rolling update uses `maxSurge: 0` and `maxUnavailable: 1`, so a new copy can replace an old one without a spare CPU slot.

The node pool is named `api` and its OAuth scope is `cloud-platform`. The default node pool could not publish to Pub/Sub, so it was removed. The service is a NodePort on 30080, open only to the laptop address. There is no load balancer.

PostgreSQL 17 runs on `exam-db`, an `e2-micro` with no public address. The API reaches it at `10.128.0.4`. Port 5432 is open only from the pod range `10.24.0.0/14`. The scoring function is `score-attempt`, second generation, triggered by the topic `exam-submitted`, and it writes to `gs://cmpe48a-exam-scores`.

## The five runs

Locust used the accounts `s1` through `s200`. The series ran from 21:38 to 22:07, Turkey time, on 7 December 2026. `scripts/run-series.sh` is the exact sequence. A user who finishes starts another paper. The late run is 8 minutes because half the students wait 305 seconds, past the 300-second clock, before handing in. The bell is 200 students for one minute, then 10 students for three minutes.

| Run | Users | Requests | Failed | Error | Median | 95th | Req/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reading | 50 | 6,096 | 180 | 2.95% | 1,600 | 5,400 | 20.33 |
| Handing in | 50 | 2,137 | 35 | 1.64% | 5,200 | 35,000 | 7.13 |
| Double tap | 50 | 1,903 | 88 | 4.62% | 7,500 | 36,000 | 6.36 |
| Late papers | 50 | 2,793 | 846 | 30.29% | 1,900 | 27,000 | 5.83 |
| Bell, then quiet | 200 then 10 | 1,060 | 180 | 16.98% | 8,300 | 25,000 | 4.40 |

Checks: 180 / 6,096 = 2.95%, 35 / 2,137 = 1.64%, 88 / 1,903 = 4.62%, 846 / 2,793 = 30.29%, and 180 / 1,060 = 16.98%. Times are milliseconds. The median is for every call in the run, so the reading median stays near the fast page loads.

The hand-in itself, and the wait until the score file existed:

| Run | Hand-in calls | Hand-in median | Score-wait calls | Score-wait median |
|---|---:|---:|---:|---:|
| Reading | 139 | 5.7 s | 106 | 6.7 s |
| Handing in | 347 | 11 s | 302 | 14 s |
| Double tap | 522 | 9.0 s | 218 | 21 s |
| Late papers | 292 | 9.6 s | 260 | 19 s |
| Bell, then quiet | 42 | 4.8 s | 19 | 8.2 s |

Most failures were `connection refused` or a connection reset. Those happen when a copy is restarting. The late run had 814 refused connections. The liveness probe was timing out while the copy sat on the 100m CPU cap, so Kubernetes restarted it.

## Charts

The time axis is Turkey time on 7 December 2026.

API CPU. Each copy is drawn until it is restarted, which is why the lines drop to the bottom and a new one climbs back to the cap.

![API CPU during the load test](metrics/gke-cpu.png)

API memory stayed under about 150MiB, below the 256MiB limit. The restarts are not from running out of memory.

![API memory during the load test](metrics/gke-memory.png)

Copies. The autoscaler did create a third pod. It was rarely ready. Ready copies spent much of the series at 1, and during the bell they hit 0.

![API copies during the load test](metrics/gke-replicas.png)

Database CPU on `exam-db` stayed under 6%.

![Database CPU during the load test](metrics/vm-cpu.png)

Database memory stayed near half of the machine.

![Database memory during the load test](metrics/vm-memory.png)

Score-file wait. The orange line is the median time until the score file existed. The blue line is how long the API took to say the answers were received. The orange line sits above the blue one once students are handing in. In the bell, the orange line jumps during the busy minute and falls once only 10 students are left.

![Hand-in time and score-file wait](metrics/score-wait.png)

## What the rows say about each run

Reading still filled the CPU cap. The median page load was 1.6 seconds, and 2.95% of calls failed while a copy restarted. Students who only opened a paper did not create a score file. The 141 papers that were handed in during this run, about one in ten actions, did. 119 of those were scored by the time the run ended.

Handing in kept the API slower than the score file. The hand-in median was 11 seconds and the score-file median was 14 seconds. 333 of 341 papers were scored. 50 of the scored papers were late, because the reading run had left them open and the 300-second clock had already ended. The copies stepped toward 3, then a restart brought the ready count back down.

The double tap stored 262 papers. Locust completed 507 hand-in calls (522 minus 15 failures). The extra calls are the second tap. The API answers that tap with 409, and Locust counts 409 as success. The bucket gets one file per paper, not one file per call. Every one of the 218 score waits in this run found a file.

Late papers: the 25 even-numbered students waited past the clock, and all 25 of their papers were marked late and scored. The odd-numbered students did not wait, so they handed in many more papers, 244 of them on time. Three further papers were late because they had been opened earlier. The file count is not half late. The students who waited are late, and the students who did not wait produced most of the files. The 30% error rate is the refused connections while the copies were restarting, not a wrong late flag.

The bell is the short crowd. The running median wait for the score file climbed to about 33 seconds in the busy minute and was 8.2 seconds by the end of the quiet part. The database shows 127 papers handed in in that window. Locust recorded 42 completed hand-in calls, because many calls were still open when the user count dropped. 23 papers were scored. 104 were still `submitted` when the run ended: the result read did not get through while the copies were down. The bucket still has the files. After the whole series it held 1,153 score files, in line with the papers stored.

The database was not the limit. Its CPU stayed under 6% and its memory near 50%. The limit is the 100m cap on each API copy, on a node that can only keep two copies ready and sometimes a third.

After the series the autoscaler returned to 2 copies, and http://34.69.235.50:30080/health answered 200 again.

## Cost

Prices are US-dollar list prices for `us-central1`, for a month of 730 hours, the same prices used for the catalog project. The console shows the account in Turkish lira. The billing export is not set up, so the command line has no usage rows for this project yet.

| Piece | Monthly price | Charged if this were the only cluster |
|---|---:|---:|
| `e2-medium` node | $24.46 | $24.46 |
| Public IPv4 on that node, $0.005 × 730 hours | $3.65 | $3.65 |
| Standard disks, (50 − 30) GiB × $0.04 | $0.80 | $0.80 |
| `e2-micro` database | free tier, one machine in this region | $0 |
| Zonal cluster management, $0.10 × 730 hours = $73.00 | covered by the monthly credit while it is the only zonal cluster | $0 |
| Function, topic, and bucket | inside the free allowances at this size | $0 |
| **Total if this project were alone all month** | | **$28.91** |

The charged lines add as $24.46 + $3.65 + $0.80 = $28.91. That is under a tenth of the $300 trial.

The catalog cluster is still on, by choice. The credit covers one zonal cluster on the billing account, so one of the two clusters pays the $73 fee. Only one `e2-micro` stays in the free tier. Leaving both on raises the monthly run rate by that cluster fee, and by whichever micro is no longer free. It is still well under $300. There is no load balancer, and the node count does not grow.

The trial on this account ends on 23 December 2026.
