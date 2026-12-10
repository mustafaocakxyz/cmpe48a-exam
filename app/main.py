import hmac
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from app.scoring import score_paper
from app.seed_data import EXAMS

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

TOKEN_SECRET = os.environ.get("TOKEN_SECRET", "local-dev-secret").encode()
PUBSUB_TOPIC = os.environ.get("PUBSUB_TOPIC", "")
BUCKET = os.environ.get("BUCKET", "")
SCORE_DIR = Path(os.environ.get("SCORE_DIR", "scores"))
STUDENT_PASSWORD = os.environ.get("STUDENT_PASSWORD", "student123")
COACH_PASSWORD = os.environ.get("COACH_PASSWORD", "coach123")
LOAD_USERS = int(os.environ.get("LOAD_USERS", "200"))
ROLE = os.environ.get("ROLE", "all")

pool = ConnectionPool(
    conninfo=DATABASE_URL,
    min_size=1,
    max_size=10,
    kwargs={"row_factory": dict_row},
    open=False,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'coach'))
);
CREATE TABLE IF NOT EXISTS exams (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    duration_seconds INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id SERIAL PRIMARY KEY,
    exam_id INTEGER NOT NULL REFERENCES exams (id),
    number INTEGER NOT NULL,
    chapter TEXT NOT NULL,
    prompt TEXT NOT NULL,
    choice_a TEXT NOT NULL,
    choice_b TEXT NOT NULL,
    choice_c TEXT NOT NULL,
    choice_d TEXT NOT NULL,
    correct CHAR(1) NOT NULL,
    UNIQUE (exam_id, number)
);
CREATE TABLE IF NOT EXISTS attempts (
    id SERIAL PRIMARY KEY,
    exam_id INTEGER NOT NULL REFERENCES exams (id),
    student_id INTEGER NOT NULL REFERENCES users (id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    submitted_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('open', 'submitted', 'scored')),
    late BOOLEAN NOT NULL DEFAULT FALSE,
    score INTEGER,
    total INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_attempt
    ON attempts (student_id, exam_id) WHERE status = 'open';
CREATE TABLE IF NOT EXISTS answers (
    attempt_id INTEGER NOT NULL REFERENCES attempts (id),
    question_id INTEGER NOT NULL REFERENCES questions (id),
    choice CHAR(1) NOT NULL,
    PRIMARY KEY (attempt_id, question_id)
);
"""


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=80)


class AnswerIn(BaseModel):
    question_id: int
    choice: str = Field(pattern="^[ABCD]$")


class AnswersIn(BaseModel):
    answers: list[AnswerIn]


def issue_token(username: str, role: str) -> str:
    expires = int((datetime.now(timezone.utc) + timedelta(hours=12)).timestamp())
    body = f"{username}.{role}.{expires}"
    signature = hmac.new(TOKEN_SECRET, body.encode(), sha256).hexdigest()
    return f"{body}.{signature}"


def read_token(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="login required")
    token = authorization.removeprefix("Bearer ")
    username, role, expires, signature = _split_token(token)
    body = f"{username}.{role}.{expires}"
    expected = hmac.new(TOKEN_SECRET, body.encode(), sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="login required")
    if int(expires) < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=401, detail="login required")
    return {"username": username, "role": role}


def _split_token(token: str) -> tuple[str, str, str, str]:
    parts = token.split(".")
    if len(parts) != 4:
        raise HTTPException(status_code=401, detail="login required")
    return parts[0], parts[1], parts[2], parts[3]


def seed(conn) -> None:
    conn.execute(
        """
        INSERT INTO users (username, password, role)
        VALUES (%s, %s, 'student'), (%s, %s, 'coach')
        ON CONFLICT (username) DO NOTHING
        """,
        ("student", STUDENT_PASSWORD, "coach", COACH_PASSWORD),
    )
    for i in range(1, LOAD_USERS + 1):
        conn.execute(
            """
            INSERT INTO users (username, password, role)
            VALUES (%s, %s, 'student')
            ON CONFLICT (username) DO NOTHING
            """,
            (f"s{i}", STUDENT_PASSWORD),
        )
    existing = conn.execute("SELECT count(*) AS n FROM exams").fetchone()["n"]
    if existing:
        return
    for exam in EXAMS:
        exam_id = conn.execute(
            """
            INSERT INTO exams (title, duration_seconds)
            VALUES (%s, %s)
            RETURNING id
            """,
            (exam["title"], exam["duration_seconds"]),
        ).fetchone()["id"]
        for item in exam["questions"]:
            conn.execute(
                """
                INSERT INTO questions (
                    exam_id, number, chapter, prompt,
                    choice_a, choice_b, choice_c, choice_d, correct
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    exam_id,
                    item["number"],
                    item["chapter"],
                    item["prompt"],
                    item["choice_a"],
                    item["choice_b"],
                    item["choice_c"],
                    item["choice_d"],
                    item["correct"],
                ),
            )


def score_path(attempt_id: int) -> Path:
    return SCORE_DIR / f"{attempt_id}.json"


def read_local_score(attempt_id: int) -> dict | None:
    path = score_path(attempt_id)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def read_bucket_score(attempt_id: int) -> dict | None:
    from google.cloud import storage

    blob = storage.Client().bucket(BUCKET).blob(f"scores/{attempt_id}.json")
    if not blob.exists():
        return None
    return json.loads(blob.download_as_text())


def read_score(attempt_id: int) -> dict | None:
    if BUCKET:
        return read_bucket_score(attempt_id)
    return read_local_score(attempt_id)


def write_local_score(payload: dict) -> None:
    time.sleep(1)
    result = score_paper(payload)
    SCORE_DIR.mkdir(parents=True, exist_ok=True)
    score_path(payload["attempt_id"]).write_text(json.dumps(result))


def publish(payload: dict) -> None:
    if PUBSUB_TOPIC:
        from google.cloud import pubsub_v1

        pubsub_v1.PublisherClient().publish(
            PUBSUB_TOPIC,
            json.dumps(payload).encode(),
        )
        return
    threading.Thread(target=write_local_score, args=(payload,), daemon=True).start()


def user_row(conn, username: str) -> dict:
    row = conn.execute(
        "SELECT id, username, role FROM users WHERE username = %s",
        (username,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="login required")
    return row


def load_attempt(conn, attempt_id: int) -> dict:
    row = conn.execute(
        """
        SELECT a.*, e.title AS exam_title, e.duration_seconds, u.username
        FROM attempts a
        JOIN exams e ON e.id = a.exam_id
        JOIN users u ON u.id = a.student_id
        WHERE a.id = %s
        """,
        (attempt_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="attempt not found")
    return row


def require_owner_or_coach(attempt: dict, user: dict, student_id: int) -> None:
    if user["role"] != "coach" and attempt["student_id"] != student_id:
        raise HTTPException(status_code=404, detail="attempt not found")


app = FastAPI(title="Practice exam")
if ROLE in ("all", "exam"):
    app.mount("/static", StaticFiles(directory="app/static"), name="static")


def route(role: str, method: str, path: str):
    """Register a path for this process. ROLE=all serves every path."""

    def decorator(fn):
        if ROLE == "all" or ROLE == role or role == "both":
            getattr(app, method)(path)(fn)
        return fn

    return decorator


@app.on_event("startup")
def startup() -> None:
    pool.open()
    pool.wait(timeout=10)
    with pool.connection() as conn:
        conn.execute(SCHEMA)
        seed(conn)
        conn.commit()


@app.on_event("shutdown")
def shutdown() -> None:
    pool.close()


@route("both", "get", "/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@route("both", "get", "/health")
def health() -> dict[str, str]:
    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok"}


@route("exam", "get", "/")
def index() -> FileResponse:
    return FileResponse("app/static/index.html")


@route("exam", "post", "/login")
def login(body: LoginIn) -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT username, password, role FROM users WHERE username = %s",
            (body.username,),
        ).fetchone()
    if row is None or not hmac.compare_digest(row["password"], body.password):
        raise HTTPException(status_code=401, detail="Kullanıcı adı veya şifre hatalı.")
    return {
        "token": issue_token(row["username"], row["role"]),
        "username": row["username"],
        "role": row["role"],
    }


@route("exam", "get", "/exams")
def list_exams(authorization: str | None = Header(default=None)) -> list[dict]:
    user = read_token(authorization)
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        if student["role"] != "student":
            raise HTTPException(status_code=403, detail="student login required")
        rows = conn.execute(
            """
            SELECT e.id, e.title, e.duration_seconds,
                   (SELECT count(*) FROM questions q WHERE q.exam_id = e.id) AS question_count,
                   a.id AS attempt_id, a.status, a.score, a.total
            FROM exams e
            LEFT JOIN LATERAL (
                SELECT id, status, score, total
                FROM attempts
                WHERE exam_id = e.id AND student_id = %s
                ORDER BY id DESC
                LIMIT 1
            ) a ON TRUE
            ORDER BY e.id
            """,
            (student["id"],),
        ).fetchall()
    exams = []
    for row in rows:
        attempt = None
        if row["attempt_id"] is not None:
            attempt = {
                "id": row["attempt_id"],
                "status": row["status"],
                "score": row["score"],
                "total": row["total"],
            }
        exams.append(
            {
                "id": row["id"],
                "title": row["title"],
                "duration_seconds": row["duration_seconds"],
                "question_count": row["question_count"],
                "attempt": attempt,
            }
        )
    return exams


@route("exam", "post", "/exams/{exam_id}/start")
def start_exam(exam_id: int, authorization: str | None = Header(default=None)) -> dict:
    user = read_token(authorization)
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        if student["role"] != "student":
            raise HTTPException(status_code=403, detail="student login required")
        exam = conn.execute(
            "SELECT id, duration_seconds FROM exams WHERE id = %s",
            (exam_id,),
        ).fetchone()
        if exam is None:
            raise HTTPException(status_code=404, detail="exam not found")
        open_attempt = conn.execute(
            """
            SELECT id, started_at FROM attempts
            WHERE exam_id = %s AND student_id = %s AND status = 'open'
            """,
            (exam_id, student["id"]),
        ).fetchone()
        if open_attempt is None:
            try:
                open_attempt = conn.execute(
                    """
                    INSERT INTO attempts (exam_id, student_id, status)
                    VALUES (%s, %s, 'open')
                    RETURNING id, started_at
                    """,
                    (exam_id, student["id"]),
                ).fetchone()
                conn.commit()
            except Exception:
                conn.rollback()
                open_attempt = conn.execute(
                    """
                    SELECT id, started_at FROM attempts
                    WHERE exam_id = %s AND student_id = %s AND status = 'open'
                    """,
                    (exam_id, student["id"]),
                ).fetchone()
    return {
        "id": open_attempt["id"],
        "exam_id": exam_id,
        "status": "open",
        "started_at": open_attempt["started_at"].isoformat(),
        "duration_seconds": exam["duration_seconds"],
        "server_now": datetime.now(timezone.utc).isoformat(),
    }


@route("exam", "get", "/attempts/{attempt_id}")
def get_attempt(attempt_id: int, authorization: str | None = Header(default=None)) -> dict:
    user = read_token(authorization)
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        attempt = load_attempt(conn, attempt_id)
        require_owner_or_coach(attempt, user, student["id"])
        if attempt["status"] != "open":
            return {"id": attempt_id, "status": attempt["status"]}
        questions = conn.execute(
            """
            SELECT q.id, q.number, q.chapter, q.prompt,
                   q.choice_a, q.choice_b, q.choice_c, q.choice_d,
                   a.choice
            FROM questions q
            LEFT JOIN answers a
              ON a.question_id = q.id AND a.attempt_id = %s
            WHERE q.exam_id = %s
            ORDER BY q.number
            """,
            (attempt_id, attempt["exam_id"]),
        ).fetchall()
    return {
        "id": attempt_id,
        "status": "open",
        "title": attempt["exam_title"],
        "started_at": attempt["started_at"].isoformat(),
        "duration_seconds": attempt["duration_seconds"],
        "server_now": datetime.now(timezone.utc).isoformat(),
        "questions": questions,
    }


@route("exam", "put", "/attempts/{attempt_id}/answers")
def save_answers(
    attempt_id: int,
    body: AnswersIn,
    authorization: str | None = Header(default=None),
) -> dict:
    user = read_token(authorization)
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        attempt = load_attempt(conn, attempt_id)
        require_owner_or_coach(attempt, user, student["id"])
        if attempt["status"] != "open" or user["role"] != "student":
            raise HTTPException(status_code=409, detail="Sınav zaten bitti.")
        _save_answer_rows(conn, attempt_id, attempt["exam_id"], body.answers)
        conn.commit()
    return {"saved": len(body.answers)}


def _save_answer_rows(conn, attempt_id: int, exam_id: int, answers: list[AnswerIn]) -> None:
    for answer in answers:
        owned = conn.execute(
            "SELECT id FROM questions WHERE id = %s AND exam_id = %s",
            (answer.question_id, exam_id),
        ).fetchone()
        if owned is None:
            raise HTTPException(status_code=400, detail="question is not on this exam")
        conn.execute(
            """
            INSERT INTO answers (attempt_id, question_id, choice)
            VALUES (%s, %s, %s)
            ON CONFLICT (attempt_id, question_id)
            DO UPDATE SET choice = EXCLUDED.choice
            """,
            (attempt_id, answer.question_id, answer.choice),
        )


@route("exam", "post", "/attempts/{attempt_id}/submit")
def submit(
    attempt_id: int,
    body: AnswersIn | None = None,
    authorization: str | None = Header(default=None),
) -> dict:
    user = read_token(authorization)
    payload = None
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        if student["role"] != "student":
            raise HTTPException(status_code=403, detail="student login required")
        locked = conn.execute(
            "SELECT id, exam_id, student_id, status FROM attempts WHERE id = %s FOR UPDATE",
            (attempt_id,),
        ).fetchone()
        if locked is None or locked["student_id"] != student["id"]:
            raise HTTPException(status_code=404, detail="attempt not found")
        if locked["status"] != "open":
            conn.rollback()
            raise HTTPException(status_code=409, detail="Sınav zaten bitti.")
        if body is not None:
            _save_answer_rows(conn, attempt_id, locked["exam_id"], body.answers)
        updated = conn.execute(
            """
            UPDATE attempts a
            SET status = 'submitted',
                submitted_at = now(),
                late = now() > a.started_at + (e.duration_seconds * INTERVAL '1 second')
            FROM exams e
            WHERE a.id = %s AND e.id = a.exam_id
            RETURNING a.late
            """,
            (attempt_id,),
        ).fetchone()
        rows = conn.execute(
            """
            SELECT q.number, q.chapter, q.correct, ans.choice
            FROM questions q
            LEFT JOIN answers ans
              ON ans.question_id = q.id AND ans.attempt_id = %s
            WHERE q.exam_id = %s
            ORDER BY q.number
            """,
            (attempt_id, locked["exam_id"]),
        ).fetchall()
        conn.commit()
        payload = {
            "attempt_id": attempt_id,
            "late": updated["late"],
            "answers": rows,
        }
    publish(payload)
    return {"status": "submitted", "late": payload["late"]}


def _mark_scored(attempt_id: int, result: dict) -> None:
    with pool.connection() as conn:
        conn.execute(
            """
            UPDATE attempts
            SET status = 'scored', score = %s, total = %s, late = %s
            WHERE id = %s AND status = 'submitted'
            """,
            (result["score"], result["total"], result["late"], attempt_id),
        )
        conn.commit()


@route("result", "get", "/results/{attempt_id}")
def result(attempt_id: int, authorization: str | None = Header(default=None)) -> dict:
    user = read_token(authorization)
    with pool.connection() as conn:
        student = user_row(conn, user["username"])
        attempt = load_attempt(conn, attempt_id)
        require_owner_or_coach(attempt, user, student["id"])
        status = attempt["status"]
    if status == "open":
        return {"status": "open"}
    found = read_score(attempt_id)
    if found is None:
        return {"status": "submitted"}
    if status != "scored":
        _mark_scored(attempt_id, found)
    found["status"] = "scored"
    return found


@route("result", "get", "/coach/attempts")
def coach_attempts(authorization: str | None = Header(default=None)) -> list[dict]:
    user = read_token(authorization)
    if user["role"] != "coach":
        raise HTTPException(status_code=403, detail="coach login required")
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT a.id, u.username, e.title, a.status, a.score, a.total, a.late
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            JOIN exams e ON e.id = a.exam_id
            ORDER BY a.id DESC
            LIMIT 100
            """
        ).fetchall()
    return rows
