# MCQ Studio

Turn PDF or text notes into a practice quiz, review your mistakes against the source material, and return to the questions you still need to learn.

I built this project to make revision more active: instead of rereading a document, a student can generate questions from it and check what they remember. The app uses Streamlit for the interface, LangChain and OpenAI for generation, and Pydantic to validate the response before showing it.

## See it in action

No deployment or API key is needed to view this walkthrough. These are screenshots of the running app using its **prewritten biology demo**. They show the actual quiz, scoring and revision flow; they do not represent a live OpenAI generation.

**Review your answers.** Each result includes your score, an explanation and a supporting quote from the notes. This example has three correct answers, one incorrect answer and one unanswered question.

![Quiz results with a 60 percent score, answer explanations and supporting source quotes](docs/demo/03-results.jpg)

<details>
<summary><strong>View setup, quiz and focused-practice screens</strong></summary>

### 1. Choose your material

Upload a PDF or text file, or paste notes. Choose the subject, question count and difficulty. The sidebar demo works without an API key; generating new questions requires one.

![Quiz setup with source upload, subject, question count, difficulty and tone](docs/demo/01-create.jpg)

### 2. Take the quiz

Questions appear in separate cards with four choices. Answers and explanations are shown after submission.

![The biology demo quiz with question cards and answer choices](docs/demo/02-quiz.jpg)

### 3. Revisit what you missed

Focused practice keeps only incorrect and unanswered questions. In this example, the five-question quiz becomes a two-question revision session.

![Focused practice with two questions and an option to return to the full quiz](docs/demo/04-focused-practice.jpg)

</details>

To try it yourself, follow [Run locally](#run-locally), then select **Load demo quiz**. No API key is needed for the sample, scoring, focused practice or downloads.

## What it does

- Reads text-based PDFs and UTF-8 text files, or accepts pasted notes.
- Generates 1–20 questions with a chosen subject, difficulty and tone.
- Checks that every question has four distinct options, a valid answer key, an explanation and a supporting quote found in the source.
- Scores an attempt with separate totals for correct, incorrect and unanswered questions.
- Shows explanations and source quotes after submission, with a clean retry option.
- Exports questions and answer keys as JSON or CSV.
- Includes a prewritten biology demo that works without an API key or network connection after installation.
- Saves quizzes and attempt history in a local SQLite library when you explicitly choose to save.
- Builds focused practice sessions from incorrect and unanswered questions.
- Imports and exports validated study packs containing a quiz and its source text.
- Produces printable student worksheets and separate teacher answer keys.

## A two-minute walkthrough

1. Select **Load demo quiz**. No API key is needed.
2. Answer a few questions and select **Check answers**. Review the score, explanations and quotes.
3. Select **Practice missed questions** to focus on incorrect or unanswered questions. **Return to full quiz** restores the original set with fresh answers.
4. Choose **Save to library** to keep the quiz. The current completed attempt, if any, and subsequent attempts are recorded automatically.
5. Open **Attempt history** to compare scores and elapsed times. Saved quizzes remain available after restarting the app.
6. Download a **study pack** to reopen elsewhere, or a **student worksheet** to print without answers.

Generation needs an API key; practice, history, imports and exports work offline after installation.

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
Session quiz → scoring → explanations → focused practice
   │
   ├── Explicit save → SQLite library → attempt history
   └── Study pack / CSV / JSON / printable worksheet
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
    library.py                 SQLite quiz and attempt persistence
    study.py                   Study packs, focused practice and printable HTML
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
