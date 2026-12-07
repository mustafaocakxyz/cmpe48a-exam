# Demo, at most 2 minutes

Record this while http://34.69.235.50:30080 still answers. Log in as `student` / `student123`. Do not use a real coaching-app password.

1. Open the site. Log in. The list shows three exams. Say that a student starts a paper, and the API is the only program serving the page.
2. Start one exam. Pick a letter on the first question and press Bitir. The page says the answers were received and the score is still being calculated.
3. Open the result. The score, on time or late, the chapter table, and the wrong questions come from the score file, not from the hand-in call.
4. Show `docs/metrics/score-example.json`, or the same object in the bucket `cmpe48a-exam-scores`. One file, with a right and wrong count per chapter.
5. Show `docs/metrics/score-wait.png`. The blue line is the API saying received. The orange line is the wait until the file exists. The orange line sits above the blue one, and in the last run it jumps with the crowd and falls when the crowd leaves.
6. One sentence on cost: the project on its own is about $29 a month, under the $300 trial. Both clusters are on, so one of them also pays the zonal cluster fee, and the total is still under $300.

Stop before two minutes. The coach login `coach` / `coach123` is optional, only if there is time to show the table of attempts.
