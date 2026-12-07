import os
import random
import threading
import time

from locust import HttpUser, LoadTestShape, between, events, task

MIX = os.environ.get("EXAM_MIX", "read")
PASSWORD = os.environ.get("STUDENT_PASSWORD", "student123")
_lock = threading.Lock()
_next_user = 0


def take_username() -> str:
    global _next_user
    with _lock:
        _next_user += 1
        number = ((_next_user - 1) % 200) + 1
    return f"s{number}"


class ExamUser(HttpUser):
    """One simulated student. EXAM_MIX picks the run: read, submit, double, late, bell."""

    wait_time = between(0.1, 0.5)

    def on_start(self):
        username = take_username()
        response = self.client.post(
            "/login",
            json={"username": username, "password": PASSWORD},
            name="/login",
        )
        self.token = response.json()["token"]
        self.client.headers["Authorization"] = f"Bearer {self.token}"
        self.username = username

    def _paper(self):
        exams = self.client.get("/exams", name="/exams").json()
        exam = random.choice(exams)
        started = self.client.post(f"/exams/{exam['id']}/start", name="/exams/{id}/start").json()
        paper = self.client.get(f"/attempts/{started['id']}", name="/attempts/{id}").json()
        return started, paper

    def _answers(self, paper):
        if paper.get("status") != "open":
            return []
        return [
            {"question_id": question["id"], "choice": random.choice(["A", "B", "C", "D"])}
            for question in paper["questions"]
        ]

    def _submit(self, attempt_id, answers, double=False):
        def once():
            with self.client.post(
                f"/attempts/{attempt_id}/submit",
                json={"answers": answers},
                name="/attempts/{id}/submit",
                catch_response=True,
            ) as response:
                if response.status_code in (200, 409):
                    response.success()
                else:
                    response.failure(f"status {response.status_code}")

        if double:
            import gevent

            gevent.joinall([gevent.spawn(once), gevent.spawn(once)])
        else:
            once()

    def _wait_for_score(self, attempt_id):
        started = time.perf_counter()
        status = "submitted"
        while time.perf_counter() - started < 30:
            data = self.client.get(
                f"/attempts/{attempt_id}/result",
                name="/attempts/{id}/result",
            ).json()
            status = data.get("status")
            if status == "scored":
                break
            time.sleep(0.3)
        elapsed = (time.perf_counter() - started) * 1000
        events.request.fire(
            request_type="GET",
            name="score-wait",
            response_time=elapsed,
            response_length=0,
            exception=None if status == "scored" else RuntimeError("score file missing"),
            context={},
        )

    @task
    def act(self):
        if MIX == "read" and random.random() < 0.9:
            _, paper = self._paper()
            if paper.get("status") == "open" and paper["questions"]:
                question = random.choice(paper["questions"])
                self.client.put(
                    f"/attempts/{paper['id']}/answers",
                    json={"answers": [{"question_id": question["id"], "choice": "A"}]},
                    name="/attempts/{id}/answers",
                )
            return
        started, paper = self._paper()
        if paper.get("status") != "open":
            self._wait_for_score(started["id"])
            return
        if MIX == "late" and int(self.username[1:]) % 2 == 0:
            time.sleep(paper["duration_seconds"] + 5)
        answers = self._answers(paper)
        self._submit(started["id"], answers, double=MIX == "double")
        self._wait_for_score(started["id"])


if MIX == "bell":
    class Bell(LoadTestShape):
        """200 students for one minute, then 10 students refreshing for three minutes."""

        def tick(self):
            run = self.get_run_time()
            if run < 60:
                return (200, 50)
            if run < 240:
                return (10, 20)
            return None
