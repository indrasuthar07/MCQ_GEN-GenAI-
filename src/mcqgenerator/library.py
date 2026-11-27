"""Local SQLite persistence. No database is created until a quiz is explicitly saved."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from mcqgenerator.models import score_quiz
from mcqgenerator.study import StudyPack


class LibraryError(RuntimeError):
    """Safe user-facing persistence failure."""


class QuizLibrary:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def _connection(self):
        db = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=5)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS quizzes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, pack TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attempts (
                    id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL, answers TEXT NOT NULL,
                    correct INTEGER NOT NULL, incorrect INTEGER NOT NULL,
                    unanswered INTEGER NOT NULL, total INTEGER NOT NULL,
                    seconds INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS attempts_quiz ON attempts(quiz_id, created_at);
            """)
            with db:
                yield db
        except (sqlite3.Error, OSError):
            raise LibraryError(
                "The local library could not be accessed. Check its location and permissions."
            ) from None
        finally:
            if db is not None:
                db.close()

    def save(self, pack: StudyPack) -> str:
        # Revalidate mutable Pydantic objects at the persistence boundary.
        pack = StudyPack.model_validate(pack.model_dump())
        payload = pack.model_dump_json()
        identifier = hashlib.sha256(payload.encode()).hexdigest()
        with self._connection() as db:
            db.execute(
                "INSERT OR IGNORE INTO quizzes VALUES (?, ?, ?, ?)",
                (identifier, pack.title, payload, datetime.now(timezone.utc).isoformat()),
            )
        return identifier

    def list_quizzes(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self._connection() as db:
            return [
                dict(row)
                for row in db.execute("""
                SELECT q.id, q.title, q.created_at, COUNT(a.id) AS attempts,
                       MAX(100.0 * a.correct / a.total) AS best_score
                FROM quizzes q LEFT JOIN attempts a ON a.quiz_id = q.id
                GROUP BY q.id ORDER BY q.created_at DESC LIMIT 100
            """)
            ]

    def load(self, identifier: str) -> StudyPack:
        with self._connection() as db:
            row = db.execute("SELECT pack FROM quizzes WHERE id = ?", (identifier,)).fetchone()
        if row is None:
            raise LibraryError("This quiz is no longer in the library.")
        try:
            return StudyPack.model_validate_json(row["pack"])
        except ValueError:
            raise LibraryError("This saved quiz is invalid and cannot be opened.") from None

    def record_attempt(
        self, identifier: str, attempt_id: str, answers: dict[int, str | None], seconds: int
    ) -> None:
        pack = self.load(identifier)
        if (
            seconds < 0
            or not attempt_id
            or any(
                type(i) is not int
                or not 0 <= i < len(pack.quiz.questions)
                or choice not in (None, "a", "b", "c", "d")
                for i, choice in answers.items()
            )
        ):
            raise ValueError("Invalid attempt data.")
        score = score_quiz(pack.quiz, answers)
        with self._connection() as db:
            db.execute(
                "INSERT OR IGNORE INTO attempts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    attempt_id,
                    identifier,
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(answers),
                    score.correct,
                    score.incorrect,
                    score.unanswered,
                    score.total,
                    seconds,
                ),
            )

    def attempts(self, identifier: str) -> list[dict]:
        if not self.path.exists():
            return []
        with self._connection() as db:
            return [
                dict(row)
                for row in db.execute(
                    """
                SELECT created_at, correct, incorrect, unanswered, total, seconds,
                       100.0 * correct / total AS score
                FROM attempts WHERE quiz_id = ? ORDER BY created_at DESC LIMIT 100
            """,
                    (identifier,),
                )
            ]

    def delete(self, identifier: str) -> None:
        if self.path.exists():
            with self._connection() as db:
                db.execute("DELETE FROM quizzes WHERE id = ?", (identifier,))
