"""Streamlit entry point. Run with: python -m streamlit run App.py."""

import os
import time
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from mcqgenerator.demo import load_demo
from mcqgenerator.library import LibraryError, QuizLibrary
from mcqgenerator.MCQGenerator import GenerationError, generate_quiz
from mcqgenerator.models import GenerationRequest, score_quiz
from mcqgenerator.study import StudyPack, import_pack, missed_quiz, printable_quiz
from mcqgenerator.utils import quiz_csv, read_file

load_dotenv(Path(__file__).with_name(".env"))
st.set_page_config(page_title="MCQ Studio | Study from your notes", page_icon="📖", layout="wide")
st.markdown(
    "<style>"
    + files("mcqgenerator").joinpath("assets/style.css").read_text(encoding="utf-8")
    + "</style>",
    unsafe_allow_html=True,
)


def reset_attempt():
    for key in list(st.session_state):
        if key.startswith("answer_"):
            del st.session_state[key]
    st.session_state.answers = {}
    st.session_state.submitted = False
    st.session_state.started_at = time.monotonic()
    st.session_state.attempt_id = str(uuid4())
    st.session_state.elapsed = 0
    st.session_state.persistence_error = None
    st.session_state.pop("review_filter", None)


def set_quiz(quiz, source, label, library_id=None):
    reset_attempt()
    st.session_state.quiz = quiz
    st.session_state.source = source
    st.session_state.quiz_label = label
    st.session_state.library_id = library_id
    st.session_state.full_pack = None


for key, value in {
    "quiz": None,
    "answers": {},
    "submitted": False,
    "source": "",
    "quiz_label": "",
    "library_id": None,
    "full_pack": None,
    "persistence_error": None,
}.items():
    st.session_state.setdefault(key, value)

library_path = os.getenv("MCQ_LIBRARY_PATH", "").strip()
library = QuizLibrary(
    Path(library_path) if library_path else Path(__file__).parent / ".local" / "mcq-studio.sqlite3"
)


def persist_attempt():
    if st.session_state.library_id and st.session_state.submitted:
        try:
            library.record_attempt(
                st.session_state.library_id,
                st.session_state.attempt_id,
                st.session_state.answers,
                st.session_state.elapsed,
            )
            st.session_state.persistence_error = None
        except (LibraryError, ValueError) as exc:
            st.session_state.persistence_error = str(exc)


with st.sidebar:
    st.title("MCQ Studio")
    st.caption("A quieter place to study.")
    st.divider()
    st.markdown("**Start with a sample**")
    if st.button("Load demo quiz", use_container_width=True, type="primary"):
        quiz, source = load_demo()
        set_quiz(quiz, source, "Biology · prewritten demo")
    st.caption(
        "5 biology questions · No API key needed\n\nPrewritten sample, not a live AI response."
    )
    st.divider()
    with st.expander("My library"):
        st.caption(
            "Saved on this computer. The library is shared by users of this app instance; use it on a trusted personal installation."
        )
        try:
            saved = library.list_quizzes()
            if not saved:
                st.write("No saved quizzes yet. Open a quiz and select Save to library.")
            else:
                names = {item["id"]: item["title"] for item in saved}
                selected = st.selectbox("Saved quiz", list(names), format_func=names.get)
                row = next(item for item in saved if item["id"] == selected)
                st.caption(f"{row['attempts']} recorded attempts")
                if st.button("Open saved quiz"):
                    pack = library.load(selected)
                    set_quiz(pack.quiz, pack.source, pack.title, selected)
                confirm = st.checkbox("Delete this quiz and its attempt history")
                if st.button("Delete saved quiz", disabled=not confirm):
                    library.delete(selected)
                    if st.session_state.library_id == selected:
                        st.session_state.library_id = None
                    st.rerun()
        except LibraryError as exc:
            st.error(str(exc))
    with st.expander("Import a study pack"):
        imported_file = st.file_uploader("Study pack JSON", type=["json"], key="pack_upload")
        st.caption("Use the Study pack download to carry a quiz and its source between sessions.")
        if st.button("Open study pack"):
            if imported_file is None:
                st.error("Choose a study pack first.")
            else:
                try:
                    imported_file.seek(0)
                    pack = import_pack(imported_file.read(1_000_001))
                    set_quiz(pack.quiz, pack.source, pack.title)
                except ValueError as exc:
                    st.error(str(exc))


st.caption("MCQ STUDIO / PERSONAL STUDY")
if st.session_state.quiz is None:
    st.title("From notes to practice.")
    st.write("Bring your notes. Take a quiz. Revisit what you missed.")
elif st.session_state.submitted:
    st.title("Review your answers.")
    st.write("Check your reasoning, then give the tricky questions another try.")
else:
    st.title("Your practice quiz.")
    st.write("Take your time. Choose one answer for each question.")

with st.expander("Create a quiz", expanded=st.session_state.quiz is None):
    st.caption(
        "Generation sends your notes to OpenAI and uses your API credit. Share only material you’re comfortable sending."
    )
    input_mode = st.selectbox("Source format", ["Upload file", "Paste notes"])
    with st.form("generation_form", border=False):
        uploaded = None
        pasted = ""
        if input_mode == "Upload file":
            uploaded = st.file_uploader("Study material", type=["pdf", "txt"])
        else:
            pasted = st.text_area(
                "Your notes",
                height=180,
                max_chars=30000,
                placeholder="Paste at least 100 characters of study material…",
            )
        st.caption(
            "PDF or UTF-8 TXT · 5 MB · 50 pages · 30,000 characters. Scanned PDFs need OCR first."
        )
        left, right = st.columns(2)
        subject = left.text_input("Subject", value="General", max_chars=100)
        number = right.number_input("Questions", min_value=1, max_value=20, value=5)
        difficulty = left.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
        tone = right.selectbox("Tone", ["Simple", "Formal", "Casual"])
        has_key = bool(os.getenv("OPENAI_API_KEY", "").strip())
        if not has_key:
            st.caption(
                "To generate your own quiz, set OPENAI_API_KEY in .env. The demo works without it."
            )
        generate = st.form_submit_button("Generate quiz", type="primary", disabled=not has_key)
    if generate:
        if input_mode == "Upload file" and uploaded is None:
            st.error("Choose a PDF or TXT file first.")
        else:
            try:
                source = read_file(uploaded) if input_mode == "Upload file" else pasted.strip()
                request = GenerationRequest(
                    text=source,
                    number=int(number),
                    subject=subject,
                    difficulty=difficulty,
                    tone=tone,
                )
                with st.spinner("Reading your material and checking the questions…"):
                    quiz = generate_quiz(request)
                set_quiz(
                    quiz, source, f"{subject} · {difficulty} · {len(quiz.questions)} questions"
                )
                st.success("Your quiz is ready.")
            except ValidationError:
                st.error(
                    "Enter a subject and provide between 100 and 30,000 characters of source text."
                )
            except (ValueError, GenerationError) as exc:
                st.error(str(exc))

quiz = st.session_state.quiz
if quiz is None:
    st.subheader("How it works")
    a, b, c = st.columns(3)
    a.markdown("**1. Bring your material**\n\nUse a text-based PDF or a plain-text set of notes.")
    b.markdown(
        "**2. Take the quiz**\n\nChoose one answer per question. You can leave questions unanswered."
    )
    c.markdown(
        "**3. Check your reasoning**\n\nReview explanations, revisit the source and try again."
    )
else:
    st.divider()
    st.subheader(st.session_state.quiz_label)
    st.caption(
        f"{len(quiz.questions)} questions · Explanations and source quotes included. Review AI answers before relying on them."
    )
    pack = StudyPack(title=st.session_state.quiz_label, source=st.session_state.source, quiz=quiz)
    toolbar = st.columns([1, 3])
    if toolbar[0].button("Save to library", disabled=bool(st.session_state.library_id)):
        try:
            st.session_state.library_id = library.save(pack)
            persist_attempt()
            st.rerun()
        except (LibraryError, ValueError) as exc:
            st.error(str(exc))
    toolbar[1].caption(
        "Saved in your local library. New attempts are recorded automatically."
        if st.session_state.library_id
        else "Keep this quiz and your attempts on this computer. Saving is optional."
    )
    if st.session_state.full_pack:
        if st.button("Return to full quiz"):
            original, original_id = st.session_state.full_pack
            set_quiz(original.quiz, original.source, original.title, original_id)
            st.rerun()
    with st.expander("Read the source material"):
        st.caption(
            f"{len(st.session_state.source):,} characters · {len(st.session_state.source.split()):,} words"
        )
        st.text(st.session_state.source)
    if not st.session_state.submitted:
        with st.form("quiz_form", border=False):
            for i, question in enumerate(quiz.questions):
                with st.container(border=True):
                    st.markdown(f"**{i + 1}. {question.question}**")
                    choices = question.options.model_dump()
                    st.radio(
                        f"Answer to question {i + 1}",
                        list(choices),
                        index=None,
                        key=f"answer_{i}",
                        label_visibility="collapsed",
                        format_func=lambda key, choices=choices: f"{key.upper()}. {choices[key]}",
                    )
            submit = st.form_submit_button("Check answers", type="primary")
        if submit:
            st.session_state.answers = {
                i: st.session_state.get(f"answer_{i}") for i in range(len(quiz.questions))
            }
            st.session_state.submitted = True
            st.session_state.elapsed = max(0, int(time.monotonic() - st.session_state.started_at))
            persist_attempt()
            st.rerun()
    else:
        score = score_quiz(quiz, st.session_state.answers)
        st.subheader("Your results")
        cols = st.columns(4)
        for col, label, value in zip(
            cols,
            ["Score", "Correct", "Incorrect", "Unanswered"],
            [f"{score.percentage:.0f}%", score.correct, score.incorrect, score.unanswered],
        ):
            col.metric(label, value)
        st.caption(
            f"Completed in {st.session_state.elapsed // 60}m {st.session_state.elapsed % 60}s · Time includes pauses while the quiz is open."
        )
        retry_col, focus_col = st.columns(2)
        retry_col.button("Try again", on_click=reset_attempt)
        focused = missed_quiz(quiz, st.session_state.answers)
        if focus_col.button("Practice missed questions", disabled=focused is None):
            original = st.session_state.full_pack or (pack, st.session_state.library_id)
            set_quiz(focused, pack.source, "Focused practice")
            st.session_state.full_pack = original
            st.rerun()
        review_filter = st.selectbox(
            "Review questions",
            ["All questions", "Needs practice", "Correct answers"],
            key="review_filter",
        )
        for i, question in enumerate(quiz.questions):
            is_correct = st.session_state.answers.get(i) == question.correct
            if review_filter == "Needs practice" and is_correct:
                continue
            if review_filter == "Correct answers" and not is_correct:
                continue
            with st.container(border=True):
                st.markdown(f"**{i + 1}. {question.question}**")
                answer = st.session_state.answers.get(i)
                choices = question.options.model_dump()
                if answer is None:
                    st.warning("Unanswered")
                elif answer == question.correct:
                    st.success(f"Correct: {answer.upper()}. {choices[answer]}")
                else:
                    st.error(f"Your answer: {answer.upper()}. {choices[answer]}")
                if answer != question.correct:
                    st.write(
                        f"Correct answer: {question.correct.upper()}. {choices[question.correct]}"
                    )
                st.write(question.explanation)
                st.caption("Supporting quote")
                st.text(question.source_quote)
    if st.session_state.persistence_error:
        st.warning(st.session_state.persistence_error)
        st.button("Retry saving attempt", on_click=persist_attempt)
    if st.session_state.library_id:
        with st.expander("Attempt history"):
            try:
                history = library.attempts(st.session_state.library_id)
                if history:
                    table = [
                        {
                            "Completed (UTC)": row["created_at"],
                            "Score (%)": row["score"],
                            "Correct": row["correct"],
                            "Incorrect": row["incorrect"],
                            "Unanswered": row["unanswered"],
                            "Questions": row["total"],
                            "Time (seconds)": row["seconds"],
                        }
                        for row in history
                    ]
                    st.dataframe(table, hide_index=True, use_container_width=True)
                    st.caption(
                        "Scores compare attempts on this saved quiz. Dates are UTC; times include pauses."
                    )
                    if len(history) > 1:
                        st.line_chart(
                            {
                                "Attempt": list(range(1, len(history) + 1)),
                                "Score (%)": [row["score"] for row in reversed(history)],
                            },
                            x="Attempt",
                            y="Score (%)",
                        )
                else:
                    st.write("Complete this quiz to record your first attempt.")
            except LibraryError as exc:
                st.error(str(exc))
    with st.expander("Download quiz and answer key"):
        st.caption("Both exports include correct answers, explanations and supporting quotes.")
        a, b = st.columns(2)
        a.download_button(
            "Download JSON", quiz.model_dump_json(indent=2), "quiz.json", "application/json"
        )
        b.download_button(
            "Download CSV", quiz_csv(quiz).encode("utf-8-sig"), "quiz.csv", "text/csv"
        )
        st.download_button(
            "Download study pack",
            pack.model_dump_json(indent=2),
            "study-pack.json",
            "application/json",
        )
        st.caption(
            "Study packs include the source text and can be imported back into the app. Plain quiz JSON is for other tools."
        )
    with st.expander("Print a worksheet"):
        st.caption(
            "Download and open in a browser, then print or Save as PDF. The student worksheet contains no answer key."
        )
        a, b = st.columns(2)
        a.download_button("Student worksheet", printable_quiz(pack), "worksheet.html", "text/html")
        b.download_button(
            "Teacher answer key",
            printable_quiz(pack, answer_key=True),
            "answer-key.html",
            "text/html",
        )

st.divider()
st.caption(
    "Built for personal study. Save to your local library or download a study pack to continue later."
)
