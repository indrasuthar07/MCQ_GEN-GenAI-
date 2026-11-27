"""Portable study packs, focused practice and printable handouts."""

from html import escape
from typing import Literal

from pydantic import Field, model_validator

from mcqgenerator.models import MAX_SOURCE_CHARS, Quiz, StrictModel

MAX_PACK_BYTES = 1_000_000


class StudyPack(StrictModel):
    version: Literal[1] = 1
    title: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=MAX_SOURCE_CHARS)
    quiz: Quiz

    @model_validator(mode="after")
    def check_evidence(self):
        self.quiz.validate_source(self.source, len(self.quiz.questions))
        return self


def import_pack(data: bytes) -> StudyPack:
    if len(data) > MAX_PACK_BYTES:
        raise ValueError("Study packs must be smaller than 1 MB.")
    try:
        return StudyPack.model_validate_json(data)
    except ValueError:
        raise ValueError(
            "Invalid study pack. Import a Study pack JSON exported by MCQ Studio. "
            "Its questions and source quotes must pass validation."
        ) from None


def missed_quiz(quiz: Quiz, answers: dict[int, str | None]) -> Quiz | None:
    questions = [
        q.model_copy(deep=True) for i, q in enumerate(quiz.questions) if answers.get(i) != q.correct
    ]
    return Quiz(questions=questions) if questions else None


def printable_quiz(pack: StudyPack, *, answer_key: bool = False) -> str:
    """Standalone, escaped HTML. Question-only downloads contain no hidden answers."""
    sections = []
    for i, q in enumerate(pack.quiz.questions, 1):
        choices = "".join(f"<li>{escape(text)}</li>" for text in q.options.model_dump().values())
        detail = ""
        if answer_key:
            detail = (
                f"<p><strong>Answer: {q.correct.upper()}</strong> — {escape(q.explanation)}</p>"
                f"<blockquote>{escape(q.source_quote)}</blockquote>"
            )
        sections.append(
            f"<section><h2>{i}. {escape(q.question)}</h2><ol type='A'>{choices}</ol>{detail}</section>"
        )
    return (
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>"""
        + escape(pack.title)
        + """</title><style>
body{font:16px/1.6 system-ui,sans-serif;color:#172033;max-width:850px;margin:40px auto;padding:0 24px}
h1{color:#0f766e}h2{font-size:18px}section{break-inside:avoid;border-bottom:1px solid #ddd;padding:16px 0}
blockquote{border-left:3px solid #0f766e;margin-left:0;padding-left:16px;color:#475569}
@media print{body{margin:0;max-width:none}section{break-inside:avoid}}
</style></head><body><h1>"""
        + escape(pack.title)
        + "</h1><p>"
        + (
            "Answer key · Verify answers against the source before use."
            if answer_key
            else "Practice worksheet · Name: ____________________   Date: __________"
        )
        + "</p>"
        + "".join(sections)
        + "</body></html>"
    )
