"""Pruebas locales de M1. No requieren conexión a Books to Scrape."""

import csv
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from crawler import Catalogue, document_id, is_book_url, next_catalogue_url, normalize_url


HOME = "https://books.toscrape.com/"
PAGE_2 = HOME + "catalogue/page-2.html"
BOOK = HOME + "catalogue/soumission_998/index.html"
FIXTURES = Path(__file__).parent / "fixtures" / "catalogue"
NOW = datetime.fromisoformat("2026-12-30T13:00:00-05:00")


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


def test_two_pages_match_expected_manifest():
    catalogue = Catalogue()
    first = BeautifulSoup((FIXTURES / "index.html").read_bytes(), "html.parser")
    second = BeautifulSoup((FIXTURES / "page-2.html").read_bytes(), "html.parser")

    catalogue.collect_books(first, HOME, NOW)
    assert next_catalogue_url(first, HOME) == PAGE_2
    catalogue.collect_books(second, PAGE_2, NOW)
    assert next_catalogue_url(second, PAGE_2) is None

    with (FIXTURES / "expected_urls.csv").open(encoding="utf-8", newline="") as file:
        assert list(catalogue.rows.values()) == list(csv.DictReader(file))
    assert catalogue.raw_urls == 4
    assert catalogue.duplicates_discarded == 1
    assert catalogue.errors == []


def test_duplicate_keeps_original_timestamp_and_page():
    catalogue = Catalogue()
    page = BeautifulSoup((FIXTURES / "index.html").read_bytes(), "html.parser")
    catalogue.collect_books(page, HOME, NOW)
    repeated = BeautifulSoup((FIXTURES / "page-2.html").read_bytes(), "html.parser")
    catalogue.collect_books(repeated, PAGE_2, NOW + timedelta(minutes=1))
    assert catalogue.rows[BOOK]["discovered_at"] == "2026-12-30T18:00:00Z"
    assert catalogue.rows[BOOK]["catalogue_url"] == HOME
    assert list(catalogue.rows.values())[-1]["discovered_at"] == "2026-12-30T18:01:00Z"


@pytest.mark.parametrize("bad_link", ["", "<a>title</a>", '<a href=""></a>', '<a href="#only"></a>'])
def test_each_card_is_counted_once(bad_link):
    catalogue = Catalogue()
    first = BeautifulSoup((FIXTURES / "index.html").read_bytes(), "html.parser")
    catalogue.collect_books(first, HOME, NOW)
    extra = f"""
        <article class="product_pod"><h3>{bad_link}</h3></article>
        <article class="product_pod"><h3><a href="https://example.org/book">External</a></h3></article>
        <li class="next"><a href="https://example.org/next">next</a></li>
    """
    second = (FIXTURES / "page-2.html").read_text(encoding="utf-8")
    catalogue.collect_books(BeautifulSoup(second + extra, "html.parser"), PAGE_2, NOW)
    assert catalogue.raw_urls == 6
    assert len(catalogue.rows) == 3
    assert catalogue.duplicates_discarded == catalogue.invalid_links == catalogue.out_of_scope == 1
    assert catalogue.errors[0]["url"] == PAGE_2
    assert "Tarjeta 3" in catalogue.errors[0]["reason"]


@pytest.mark.parametrize(
    "label, next_link, reason",
    [
        ("Page 1 of 2", "", "prematuro"),
        ("Page 2 of 2", '<li class="next"><a href="/">next</a></li>', "última"),
        ("Page 1 of 2", '<li class="next"><a href="https://example.org/">next</a></li>', "fuera"),
        ("Page 1 of 2", '<li class="next"><a>next</a></li>', "inválido"),
        ("Page 3 of 2", "", "contradictoria"),
        ("", "", "indicador"),
    ],
)
def test_unreliable_pagination_raises_error(label, next_link, reason):
    page = BeautifulSoup(f'<li class="current">{label}</li>{next_link}', "html.parser")
    with pytest.raises(ValueError, match=reason):
        next_catalogue_url(page, HOME)


def test_page_without_cards_is_not_a_valid_catalogue():
    with pytest.raises(ValueError, match="tarjetas"):
        Catalogue().collect_books(BeautifulSoup("<html></html>", "html.parser"), HOME, NOW)
