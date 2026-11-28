"""Bounded document extraction and portable quiz exports."""

import csv
import io
from pathlib import Path

from pypdf import PdfReader

from mcqgenerator.models import MAX_SOURCE_CHARS, Quiz

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 50


def read_file(file) -> str:
    """Read UTF-8 TXT or text-based PDF; never silently truncate source material."""
    suffix = Path(getattr(file, "name", "")).suffix.lower()
    if suffix not in {".pdf", ".txt"}:
        raise ValueError("Upload a PDF or UTF-8 TXT file.")
    file.seek(0)
    data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("The file exceeds the 5 MB limit. Upload a shorter document.")
    if not data:
        raise ValueError("The file is empty.")
    if suffix == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError(
                "Save the text file with UTF-8 encoding and upload it again."
            ) from None
    else:
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ValueError(
                    "Password-protected PDFs are not supported. Upload an unlocked copy."
                )
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError("PDFs are limited to 50 pages. Upload a shorter extract.")
            parts = []
            total = 0
            for page in reader.pages:
                part = page.extract_text() or ""
                total += len(part) + 1
                if total > MAX_SOURCE_CHARS:
                    raise ValueError(
                        "The document exceeds 30,000 characters. Upload a shorter extract."
                    )
                parts.append(part)
            text = "\n".join(parts)
        except ValueError:
            raise
        except Exception:
            raise ValueError(
                "This PDF could not be read. Try exporting it again or use TXT."
            ) from None
    text = text.strip()
    if not text:
        raise ValueError("No readable text found. Scanned PDFs need OCR before upload.")
    if len(text) > MAX_SOURCE_CHARS:
        raise ValueError("The document exceeds 30,000 characters. Upload a shorter extract.")
    return text


def _csv_safe(value: str) -> str:
    # Quoting alone does not prevent formulas executing in spreadsheet software.
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def quiz_csv(quiz: Quiz) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["question", "a", "b", "c", "d", "correct", "explanation", "source_quote"])
    for q in quiz.questions:
        writer.writerow(
            [
                _csv_safe(v)
                for v in [
                    q.question,
                    *q.options.model_dump().values(),
                    q.correct,
                    q.explanation,
                    q.source_quote,
                ]
            ]
        )
    return output.getvalue()
