"""Shared validation and scoring, independent of Streamlit and the model client."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_SOURCE_CHARS = 30_000
MAX_QUESTIONS = 20
OptionKey = Literal["a", "b", "c", "d"]


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GenerationRequest(StrictModel):
    text: str = Field(min_length=100, max_length=MAX_SOURCE_CHARS)
    number: int = Field(default=5, ge=1, le=MAX_QUESTIONS, strict=True)
    subject: str = Field(default="General", min_length=1, max_length=100)
    tone: Literal["Simple", "Formal", "Casual"] = "Simple"
    difficulty: Literal["Easy", "Medium", "Hard"] = "Medium"


class Options(StrictModel):
    a: str
    b: str
    c: str
    d: str

    @model_validator(mode="after")
    def distinct_choices(self):
        choices = [normalize(value) for value in self.model_dump().values()]
        if not all(choices) or len(set(choices)) != 4:
            raise ValueError("Options must be nonempty and distinct.")
        return self


class Question(StrictModel):
    question: str
    options: Options
    correct: OptionKey
    explanation: str
    source_quote: str

    @field_validator("question", "explanation", "source_quote")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question, explanation and source quote cannot be empty.")
        return value


class Quiz(StrictModel):
    questions: list[Question]

    @model_validator(mode="after")
    def valid_questions(self):
        if not 1 <= len(self.questions) <= MAX_QUESTIONS:
            raise ValueError("Quiz must contain 1 to 20 questions.")
        texts = [re.sub(r"\W+", "", q.question.casefold()) for q in self.questions]
        if len(set(texts)) != len(texts):
            raise ValueError("Repeated questions are not allowed.")
        return self

    def validate_source(self, source: str, expected_count: int) -> None:
        if len(self.questions) != expected_count:
            raise ValueError("Question count does not match the request.")
        for question in self.questions:
            if normalize(question.source_quote) not in normalize(source):
                raise ValueError("Supporting quotation is not present in the source.")


@dataclass(frozen=True)
class Score:
    correct: int
    incorrect: int
    unanswered: int
    total: int

    @property
    def percentage(self) -> float:
        return 100 * self.correct / self.total if self.total else 0.0


def score_quiz(quiz: Quiz, answers: dict[int, str | None]) -> Score:
    correct = sum(answers.get(i) == q.correct for i, q in enumerate(quiz.questions))
    unanswered = sum(answers.get(i) is None for i in range(len(quiz.questions)))
    total = len(quiz.questions)
    return Score(correct, total - correct - unanswered, unanswered, total)
