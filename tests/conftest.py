from pathlib import Path
from types import SimpleNamespace

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_book_html():
    return (FIXTURES_DIR / "sample_book.html").read_text(encoding="utf-8")


@pytest.fixture
def fake_http_response():
    def _build(status_code=200, text=""):
        return SimpleNamespace(
            status_code=status_code,
            text=text,
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    return _build


@pytest.fixture
def fake_llm_response():
    return {
        "book_id": "000123456789abcd",
        "title": "Sample Book",
    }