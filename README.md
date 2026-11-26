# MCQ Studio

Turn PDF or text notes into a practice quiz, answer the questions, and review your mistakes against the source material.

I built this project to make revision more active: instead of rereading a document, a student can generate questions from it and check what they remember. The app uses Streamlit for the interface, LangChain and OpenAI for generation, and Pydantic to validate the response before showing it.

## What it does

- Reads text-based PDFs and UTF-8 text files.
- Generates 1–20 questions with a chosen subject, difficulty and tone.
- Checks that every question has four distinct options, a valid answer key, an explanation and a supporting quote found in the source.
- Scores an attempt with separate totals for correct, incorrect and unanswered questions.
- Shows explanations and source quotes after submission, with a clean retry option.
- Exports questions and answer keys as JSON or CSV.
- Includes a prewritten biology demo that works without an API key or network connection after installation.

## Run locally

Use Python 3.11 or newer. Run the commands below from the repository root.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m streamlit run App.py
```

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m streamlit run App.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`. Choose **Load demo quiz** in the sidebar to try the full answer-and-review flow. The demo always contains the same five questions; it does not use the generation settings.

For a runtime-only installation, use `python -m pip install -r requirements.txt` inside the virtual environment. Dependencies are defined in `pyproject.toml`; `requirements.txt` installs that same package.

### Enable live generation

Copy `.env.example` to `.env` and add your own OpenAI API key:

```dotenv
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4o-mini
```

Restart the app, upload a document, choose your settings and select **Generate quiz**. `Data.txt` is a small sample input. An API key with available API credit and access to the configured model is required. A different model must support structured output through OpenAI's JSON schema interface.

The app reads `.env` next to `App.py`. Existing environment variables take precedence. Never commit `.env` or API keys.

## How it works

```text
PDF / TXT
   │
   ▼
Bounded text extraction → request validation
   │
   ▼
LangChain → OpenAI structured output
   │
   ▼
Pydantic schema + question count + duplicate + source quote checks
   │
   ▼
Session quiz → scoring → explanations → JSON / CSV download
```

Generation uses a single model request. Instructions are supplied as a system message; study material is supplied separately as untrusted content. The model must return the `Quiz` schema, and local checks reject malformed answers, repeated question text, a wrong question count or quotes absent from the document. A rejected response is not displayed as a valid quiz.

The old free-form review call has been replaced by per-question explanations and supporting quotes. This makes the review available where students need it and avoids a second model call that did not correct the questions.

The client uses a 60-second request timeout and at most two transport retries. A failed validation does not trigger a hidden regeneration loop. Authentication, quota, connection and model failures produce actionable messages without displaying provider payloads.

## Project structure

```text
App.py                         Streamlit interface and session lifecycle
src/mcqgenerator/
    MCQGenerator.py            Model request and error handling
    models.py                  Request/quiz schemas and scoring
    utils.py                   PDF/TXT extraction and CSV export
    demo.py                    Offline demo loader
    data/                      Packaged demo quiz and source
    logger.py                  Optional console logging setup
src/experiment/mcq.ipynb        Notebook using the same application modules
src/experiment/machinelearning.csv  Historical prototype output
tests/                        Validation, extraction, API-boundary and UI tests
.github/workflows/ci.yml        Lint, formatting, tests and package build
```

The notebook runs its saved demo without an API request. Its final cell calls the model only when `RUN_LIVE = True`. Install Jupyter separately if you want to run it; Jupyter is not an application dependency.






## Technical references

- [LangChain structured output API](https://reference.langchain.com/python/langchain-openai/langchain_openai/chat_models/base/ChatOpenAI/with_structured_output)
- [Streamlit application testing](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)
