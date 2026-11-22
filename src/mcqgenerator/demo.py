"""Bundled, prewritten demo; loading it never calls an API."""

from importlib.resources import files

from mcqgenerator.models import Quiz


def load_demo() -> tuple[Quiz, str]:
    data = files("mcqgenerator").joinpath("data")
    source = data.joinpath("biology.txt").read_text(encoding="utf-8")
    quiz = Quiz.model_validate_json(data.joinpath("demo.json").read_text(encoding="utf-8"))
    quiz.validate_source(source, 5)
    return quiz, source
