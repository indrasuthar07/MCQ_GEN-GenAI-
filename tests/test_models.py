import pytest
from pydantic import ValidationError

from mcqgenerator.demo import load_demo
from mcqgenerator.models import GenerationRequest, Quiz, score_quiz


def test_demo_source_and_score():
    quiz, source = load_demo()
    quiz.validate_source(source, 5)
    score = score_quiz(quiz, {0: "a", 1: "a"})
    assert (score.correct, score.incorrect, score.unanswered, score.percentage) == (1, 1, 3, 20)


@pytest.mark.parametrize(
    "updates",
    [
        {"text": "short"},
        {"text": " " * 101},
        {"text": "a" * 30001},
        {"number": 0},
        {"number": 21},
        {"number": True},
        {"subject": " "},
        {"tone": "unknown"},
    ],
)
def test_invalid_request(updates):
    _, source = load_demo()
    with pytest.raises(ValidationError):
        GenerationRequest(**({"text": source} | updates))


@pytest.mark.parametrize(
    "field,value", [("correct", "e"), ("question", " "), ("explanation", ""), ("source_quote", " ")]
)
def test_invalid_question(field, value):
    quiz, _ = load_demo()
    data = quiz.model_dump()
    data["questions"][0][field] = value
    with pytest.raises(ValidationError):
        Quiz.model_validate(data)


def test_duplicate_options():
    quiz, _ = load_demo()
    data = quiz.model_dump()
    data["questions"][0]["options"]["b"] = " cells "
    with pytest.raises(ValidationError):
        Quiz.model_validate(data)


def test_duplicate_questions():
    quiz, _ = load_demo()
    with pytest.raises(ValidationError):
        Quiz(questions=[quiz.questions[0], quiz.questions[0]])


def test_wrong_count_and_unsupported_quote():
    quiz, source = load_demo()
    with pytest.raises(ValueError, match="count"):
        quiz.validate_source(source, 3)
    with pytest.raises(ValueError, match="quotation"):
        quiz.validate_source("Unrelated source", 5)


def test_whitespace_normalization():
    quiz, source = load_demo()
    quiz.validate_source(source.replace(" ", "\n"), 5)
