import os
import random
import threading
import time

from locust import HttpUser, between, events, task

MIX = os.environ.get("EXAM_MIX", "paper")
PASSWORD = os.environ.get("STUDENT_PASSWORD", "student123")
_lock = threading.Lock()
_next_user = 0
STARTED = time.time()


def take_username() -> str:
    global _next_user
    with _lock:
        _next_user += 1
        number = ((_next_user - 1) % 200) + 1
    return f"s{number}"


class Student(HttpUser):
    """EXAM_MIX is paper, score, handoff, onefile, or both."""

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
        self.attempt_id = None
        if MIX == "score":
            exams = self.client.get("/exams", name="/exams").json()
            finished = [
                exam["attempt"]["id"]
                for exam in exams
                if exam.get("attempt") and exam["attempt"]["status"] != "open"
            ]
            self.attempt_id = random.choice(finished) if finished else None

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
            data = self.client.get(f"/results/{attempt_id}", name="/results/{id}").json()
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

    def _hand_in(self, double=False, late=False):
        started, paper = self._paper()
        self.attempt_id = started["id"]
        if paper.get("status") != "open":
            return
        if late and int(self.username[1:]) % 2 == 0:
            time.sleep(paper["duration_seconds"] + 5)
        self._submit(started["id"], self._answers(paper), double=double)

    @task
    def act(self):
        if MIX == "score":
            if self.attempt_id is not None:
                self.client.get(f"/results/{self.attempt_id}", name="/results/{id}")
            return
        if MIX == "handoff" and time.time() - STARTED >= 60:
            if self.attempt_id is not None:
                self._wait_for_score(self.attempt_id)
            return
        if MIX == "onefile":
            self._hand_in(double=True)
            if self.attempt_id is not None:
                self._wait_for_score(self.attempt_id)
            return
        if MIX == "both" and int(self.username[1:]) % 2 == 0:
            if self.attempt_id is None:
                exams = self.client.get("/exams", name="/exams").json()
                finished = [
                    exam["attempt"]["id"]
                    for exam in exams
                    if exam.get("attempt") and exam["attempt"]["status"] != "open"
                ]
                self.attempt_id = random.choice(finished) if finished else None
            if self.attempt_id is not None:
                self.client.get(f"/results/{self.attempt_id}", name="/results/{id}")
            return
        self._hand_in(late=MIX == "paper")
