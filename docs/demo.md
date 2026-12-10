# Demo, at most 2 minutes

Record this while http://8.232.37.108 still answers. Have these open before you press record:

- The site, already logged in as `student` / `student123`. Do not use a real coaching-app password.
- A terminal in this repo.
- Cloud Console, project `cmpe48a-exam`, already signed in.
- `docs/metrics/score-wait.png`.

## 0:00 The paper

**Do**

Go to http://8.232.37.108. Click Başla on one exam. Click one letter on the first question. Click Bitir. Wait until the page says "Cevapların alındı." Click Sonuca bak.

**Say**

"This is the practice exam. I start a paper, pick an answer, and hand it in. The page says the answers were received, and the score is still being calculated. The hand-in has already returned."

"The score is here now. The chapter counts and the wrong questions come from the score file."

## 0:35 The terminal

**Do**

Go to the terminal and run:

```bash
kubectl --context gke_cmpe48a-exam_us-central1-a_exam get pods,hpa,ingress
```

Leave the output on screen.

**Say**

"The load balancer is the only public address. exam-api serves the page and the hand-in. result-api serves the score. Each one has its own autoscaler, from one copy to three."

## 1:05 Google Cloud

**Do**

Go to the workload `exam-api`:

https://console.cloud.google.com/kubernetes/deployment/us-central1-a/exam/default/exam-api/overview?project=cmpe48a-exam

**Say**

"This is the hand-in service. One zonal cluster, one e2-medium, in us-central1-a."

**Do**

Go to the workload `result-api`:

https://console.cloud.google.com/kubernetes/deployment/us-central1-a/exam/default/result-api/overview?project=cmpe48a-exam

**Say**

"This is the other service, the one that reads the score. It scales on its own."

**Do**

Go to the function `score-attempt`:

https://console.cloud.google.com/functions/details/us-central1/score-attempt?project=cmpe48a-exam

**Say**

"This function scores the paper. It runs when Pub/Sub delivers the hand-in. The browser never calls it."

**Do**

Go to the bucket, open `scores`, and click one `.json` file:

https://console.cloud.google.com/storage/browser/cmpe48a-exam-scores/scores?project=cmpe48a-exam

**Say**

"And this is the file it wrote. The score, on time or late, and a right and wrong count for each chapter."

## 1:40 The chart and the cost

**Do**

Go back to `docs/metrics/score-wait.png`. Point at the blue line, then the orange line.

**Say**

"The blue line is how long the hand-in took to be accepted. The orange line is the wait until the score file existed. The file takes longer."

"Left on, this is about forty-seven dollars a month, under the three-hundred-dollar trial."

Stop before two minutes.
