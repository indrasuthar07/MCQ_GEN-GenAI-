from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "App.py")


def button(app, label):
    return next(item for item in app.button if item.label == label)


def test_demo_submit_retry_and_new_quiz(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    app = AppTest.from_file(APP, default_timeout=20).run()
    assert not app.exception
    assert button(app, "Generate quiz").disabled
    button(app, "Load demo quiz").click().run()
    assert len(app.radio) == 5
    assert all(item.value is None for item in app.radio)
    app.radio[0].set_value("a")
    app.radio[1].set_value("a")
    button(app, "Check answers").click().run()
    assert not app.exception
    assert [item.value for item in app.metric] == ["20%", "1", "1", "3"]
    button(app, "Try again").click().run()
    assert all(item.value is None for item in app.radio)
    app.radio[0].set_value("b").run()
    button(app, "Load demo quiz").click().run()
    assert all(item.value is None for item in app.radio)
    assert not app.exception


def test_all_correct_and_unanswered():
    app = AppTest.from_file(APP, default_timeout=20).run()
    button(app, "Load demo quiz").click().run()
    for radio, answer in zip(app.radio, "abcda"):
        radio.set_value(answer)
    button(app, "Check answers").click().run()
    assert [item.value for item in app.metric] == ["100%", "5", "0", "0"]
    button(app, "Try again").click().run()
    button(app, "Check answers").click().run()
    assert [item.value for item in app.metric] == ["0%", "0", "0", "5"]
    assert not app.exception


def test_generation_success_then_failure_preserves_quiz(monkeypatch):
    import io
    from unittest.mock import patch

    from mcqgenerator.demo import load_demo
    from mcqgenerator.MCQGenerator import GenerationError

    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    quiz, source = load_demo()
    upload = io.BytesIO(source.encode("utf-8"))
    upload.name = "biology.txt"
    with (
        patch("streamlit.file_uploader", return_value=upload),
        patch("mcqgenerator.MCQGenerator.generate_quiz", return_value=quiz) as generator,
    ):
        app = AppTest.from_file(APP, default_timeout=20).run()
        button(app, "Generate quiz").click().run()
        assert generator.call_count == 1
        assert len(app.radio) == 5
        assert not app.exception
        generator.side_effect = GenerationError("Test provider failure")
        button(app, "Generate quiz").click().run()
        assert app.error[0].value == "Test provider failure"
        assert len(app.radio) == 5
        assert not app.exception


def test_generation_requires_file(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    app = AppTest.from_file(APP, default_timeout=20).run()
    button(app, "Generate quiz").click().run()
    assert app.error[0].value == "Choose a PDF or TXT file first."
    assert not app.exception
