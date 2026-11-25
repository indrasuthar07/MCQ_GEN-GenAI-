"""Streamlit entry point. Run with: python -m streamlit run App.py."""

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from mcqgenerator.demo import load_demo
from mcqgenerator.MCQGenerator import GenerationError, generate_quiz
from mcqgenerator.models import GenerationRequest, score_quiz
from mcqgenerator.utils import quiz_csv, read_file

load_dotenv(Path(__file__).with_name(".env"))
st.set_page_config(page_title="MCQ Studio | Study from your notes", page_icon="📖", layout="wide")


def reset_attempt():
    for key in list(st.session_state):
        if key.startswith("answer_"):
            del st.session_state[key]
    st.session_state.answers = {}
    st.session_state.submitted = False


def set_quiz(quiz, source, label):
    reset_attempt()
    st.session_state.quiz = quiz
    st.session_state.source = source
    st.session_state.quiz_label = label


for key, value in {
    "quiz": None,
    "answers": {},
    "submitted": False,
    "source": "",
    "quiz_label": "",
}.items():
    st.session_state.setdefault(key, value)

with st.sidebar:
    st.title("MCQ Studio")
    st.caption("Turn reading into practice.")
    st.divider()
    st.markdown("**Try it first**")
    st.write("Explore a five-question biology quiz without an API key.")
    if st.button("Load demo quiz", use_container_width=True):
        quiz, source = load_demo()
        set_quiz(quiz, source, "Biology · prewritten demo")
    st.caption("The demo is a saved example, not a live AI response.")
    st.divider()
    st.markdown("**Document limits**")
    st.caption("PDF or UTF-8 TXT · 5 MB · 50 PDF pages · 30,000 characters")
    st.caption("Scanned PDFs require OCR before upload.")

st.title("Make your notes a practice quiz")
st.write(
    "Upload a reading, choose your level, and test what you remember. Review each answer with an explanation and a quote from your notes."
)

with st.expander("Create a quiz", expanded=st.session_state.quiz is None):
    st.info(
        "Live generation sends extracted document text to OpenAI and may incur API charges. Only upload material you are comfortable sharing with the provider."
    )
    with st.form("generation_form"):
        uploaded = st.file_uploader("Study material", type=["pdf", "txt"])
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
        if uploaded is None:
            st.error("Choose a PDF or TXT file first.")
        else:
            try:
                source = read_file(uploaded)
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
    st.subheader("A short path from reading to recall")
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
        "AI-generated answers can be wrong. Source quotes help you check them; they do not guarantee correctness."
    )
    with st.expander("Read the source material"):
        st.text(st.session_state.source)
    if not st.session_state.submitted:
        with st.form("quiz_form"):
            for i, question in enumerate(quiz.questions):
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
        for i, question in enumerate(quiz.questions):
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
                st.write(f"Correct answer: {question.correct.upper()}. {choices[question.correct]}")
                st.write(question.explanation)
                st.caption("Supporting quote")
                st.text(question.source_quote)
        st.button("Try again", on_click=reset_attempt)
    with st.expander("Download quiz and answer key"):
        st.caption("Both exports include correct answers, explanations and supporting quotes.")
        a, b = st.columns(2)
        a.download_button(
            "Download JSON", quiz.model_dump_json(indent=2), "quiz.json", "application/json"
        )
        b.download_button(
            "Download CSV", quiz_csv(quiz).encode("utf-8-sig"), "quiz.csv", "text/csv"
        )

st.divider()
st.caption(
    "Built for personal study. Quizzes live in this browser session; download a copy to keep them."
)
