"""Pruebas locales de M1. No requieren conexión a Books to Scrape."""

import csv
from pathlib import Path

import pytest

from crawler import document_id, is_book_url, normalize_url


HOME = "https://books.toscrape.com/"
PAGE_2 = HOME + "catalogue/page-2.html"
BOOK = HOME + "catalogue/soumission_998/index.html"
FIXTURES = Path(__file__).parent / "fixtures" / "catalogue"


@pytest.mark.parametrize(
    "base, href, expected",
    [
        (HOME, "catalogue/page-2.html", PAGE_2),
        (PAGE_2, "page-3.html", HOME + "catalogue/page-3.html"),
        (HOME, "catalogue/soumission_998/index.html", BOOK),
        (PAGE_2, "soumission_998/index.html#product_description", BOOK),
        (HOME, "  //BOOKS.TOSCRAPE.COM/Libro/?id=7&lang=ES#intro  ",
         HOME + "Libro/?id=7&lang=ES"),
    ],
)
def test_normalize_url(base, href, expected):
    assert normalize_url(base, href) == expected


@pytest.mark.parametrize("href", [None, "", "  ", "#intro", "https://[", "https://"])
def test_invalid_href_does_not_become_current_page(href):
    assert normalize_url(PAGE_2, href) is None


@pytest.mark.parametrize(
    "href",
    [
        HOME,
        PAGE_2,
        HOME + "catalogue/category/index.html",
        HOME + "catalogue/category/books/poetry_23/index.html",
        HOME + "media/cache/cover.jpg",
        "https://other.example/catalogue/book_1/index.html",
        "https://sub.books.toscrape.com/catalogue/book_1/index.html",
        "https://books.toscrape.com.example/catalogue/book_1/index.html",
        "https://user@books.toscrape.com/catalogue/book_1/index.html",
        "ftp://books.toscrape.com/catalogue/book_1/index.html",
    ],
)
def test_valid_address_outside_book_scope(href):
    url = normalize_url(HOME, href)
    assert url is not None  # Es un destino interpretable, aunque quede fuera del alcance.
    assert not is_book_url(url)


def test_document_ids_match_manifest_agreed_with_m2():
    with (FIXTURES / "expected_urls.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 3
    for row in rows:
        assert is_book_url(row["source_url"])
        assert document_id(row["source_url"]) == row["doc_id"]


def test_identity_ignores_fragment_but_preserves_query():
    first = normalize_url(HOME, "catalogue/soumission_998/index.html")
    repeated = normalize_url(PAGE_2, "soumission_998/index.html#product_description")
    assert document_id(first) == document_id(repeated)
    assert document_id(BOOK + "?edition=1") != document_id(BOOK + "?edition=2")
