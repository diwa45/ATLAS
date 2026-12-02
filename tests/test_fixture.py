"""Validate the bundled synthetic PDF without calling any external APIs."""
from pathlib import Path

from pypdf import PdfReader

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "atlas_test.pdf"


def test_benchmark_pdf_is_single_page_and_text_based():
    reader = PdfReader(FIXTURE)
    assert len(reader.pages) == 1
    text = " ".join(reader.pages[0].extract_text().split())
    assert 0 < len(text.split()) <= 120
    for expected in ("ORION-7842", "12 engineers", "B-407", "two administrators",
                     "45 minutes", "BLUE PHOENIX", "$87,500 CAD", "December 15, 2026"):
        assert expected in text


def test_benchmark_pdf_does_not_contain_director():
    text = PdfReader(FIXTURE).pages[0].extract_text().casefold()
    assert "director" not in text
