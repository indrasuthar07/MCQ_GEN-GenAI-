import csv
import io
from unittest.mock import Mock, patch

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from mcqgenerator.demo import load_demo
from mcqgenerator.utils import MAX_FILE_BYTES, quiz_csv, read_file


def upload(data, name="notes.txt"):
    file = io.BytesIO(data)
    file.name = name
    return file


def test_utf8_bom_and_rewind():
    file = upload("\ufeffCafé notes".encode("utf-8"))
    file.read()
    assert read_file(file) == "Café notes"


def test_actual_pdf_text_extraction():
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (Cells are the basic units of life.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    assert (
        read_file(upload(output.getvalue(), "source.pdf")) == "Cells are the basic units of life."
    )


@pytest.mark.parametrize(
    "data,name,message",
    [
        (b"", "a.txt", "empty"),
        (b"abc", "a.docx", "PDF or"),
        (b"\xff", "a.txt", "UTF-8"),
        (b"x" * (MAX_FILE_BYTES + 1), "a.txt", "5 MB"),
        (b"x" * 30001, "a.txt", "30,000"),
        (b"broken", "a.pdf", "could not be read"),
    ],
)
def test_invalid_files(data, name, message):
    with pytest.raises(ValueError, match=message):
        read_file(upload(data, name))


def test_blank_and_encrypted_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(ValueError, match="OCR"):
        read_file(upload(buf.getvalue(), "blank.pdf"))
    writer.encrypt("password")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(ValueError, match="Password"):
        read_file(upload(buf.getvalue(), "locked.pdf"))


def test_pdf_text_and_page_limit():
    with patch("mcqgenerator.utils.PdfReader") as reader:
        reader.return_value.is_encrypted = False
        reader.return_value.pages = [
            Mock(extract_text=lambda: "First page"),
            Mock(extract_text=lambda: "Second page"),
        ]
        assert read_file(upload(b"pdf", "a.PDF")) == "First page\nSecond page"
        reader.return_value.pages *= 26
        with pytest.raises(ValueError, match="50 pages"):
            read_file(upload(b"pdf", "a.pdf"))


def test_exports_preserve_questions_and_escape_formulas():
    quiz, _ = load_demo()
    quiz.questions[0].question = '=HYPERLINK("evil")'
    rows = list(csv.DictReader(io.StringIO(quiz_csv(quiz))))
    assert len(rows) == 5
    assert rows[0]["question"].startswith("'=")
    assert rows[1]["correct"] == "b"
    assert rows[0]["source_quote"] == quiz.questions[0].source_quote
