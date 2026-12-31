"""Pruebas locales de M1. No requieren conexión a Books to Scrape."""

import csv
from datetime import datetime, timedelta
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import requests
from bs4 import BeautifulSoup

from crawler import (
    Catalogue, CatalogueClient, FetchError, crawl_catalogue, document_id, is_book_url,
    next_catalogue_url, normalize_url,
)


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


# HTTP: Session.get es un doble de prueba. Las respuestas sí usan la clase de Requests.
def response(status=200, *, url=HOME, body=None, mime="text/html", location=None, retry=None):
    result = requests.Response()
    result.url = url
    result.status_code = status
    if mime is not None:
        result.headers["Content-Type"] = mime
    if location is not None:
        result.headers["Location"] = location
    if retry is not None:
        result.headers["Retry-After"] = retry
    result.raw = BytesIO((FIXTURES / "index.html").read_bytes() if body is None else body)
    return result


@pytest.fixture
def client():
    return CatalogueClient(Mock(spec=requests.Session), sleep=Mock(), now=lambda: NOW)


def test_http_two_pages_with_real_parser(client):
    first = (FIXTURES / "index.html").read_bytes()
    second = (FIXTURES / "page-2.html").read_bytes()
    client.session.get.side_effect = [
        response(body=first, mime="TEXT/HTML; charset=UTF-8"),
        response(url=PAGE_2, body=second),
    ]
    catalogue = Catalogue()
    page = client.fetch(HOME)
    assert page.content == first
    catalogue.collect_books(page.soup, page.url, NOW)
    page = client.fetch(next_catalogue_url(page.soup, page.url))
    assert page.content == second
    catalogue.collect_books(page.soup, page.url, NOW)
    assert next_catalogue_url(page.soup, page.url) is None
    assert len(catalogue.rows) == 3
    assert client.errors == []
    client.sleep.assert_called_once_with(1)
    for request, url in zip(client.session.get.call_args_list, [HOME, PAGE_2], strict=True):
        assert request == call(url, headers={"User-Agent": "WebScrapping_IR-academic/1.0"},
                               timeout=(5, 15), allow_redirects=False, stream=True)


@pytest.mark.parametrize("url", [BOOK, "https://example.org/", "ftp://books.toscrape.com/", "/"])
def test_http_rejects_non_catalogue_before_request(client, url):
    with pytest.raises(FetchError):
        client.fetch(url)
    client.session.get.assert_not_called()


@pytest.mark.parametrize("options, reason", [
    ({"status": 404}, "404"),
    ({"mime": "application/pdf"}, "no HTML"),
    ({"mime": None}, "no HTML"),
    ({"body": b"   "}, "vacía"),
    ({"body": b"<h1>Something went wrong</h1>"}, "tarjetas"),
])
def test_http_permanent_error(client, options, reason):
    client.session.get.return_value = response(**options)
    with pytest.raises(FetchError, match=reason):
        client.fetch(HOME)
    assert client.session.get.call_count == 1
    client.sleep.assert_not_called()
    assert not client.errors[0]["recovered"]


@pytest.mark.parametrize("code", [500, 503])
def test_http_recovers_after_three_retries(client, code):
    client.session.get.side_effect = [response(code) for _ in range(3)] + [response()]
    assert client.fetch(HOME).url == HOME
    assert client.sleep.call_args_list == [call(2), call(4), call(8)]
    assert len(client.errors) == 3
    assert all(e["recovered"] and e["http_status"] == code for e in client.errors)


@pytest.mark.parametrize("exception", [requests.ConnectTimeout, requests.ReadTimeout,
                                       requests.ConnectionError, requests.exceptions.ChunkedEncodingError])
def test_http_stops_after_four_attempts(client, exception):
    client.session.get.side_effect = exception()
    with pytest.raises(FetchError):
        client.fetch(HOME)
    assert client.session.get.call_count == len(client.errors) == 4
    assert client.sleep.call_args_list == [call(2), call(4), call(8)]
    assert client.connection_errors == (4 if exception is requests.ConnectionError else 0)


def test_http_global_connection_limit(client):
    client.connection_errors = 4  # Estado aislado, el límite de una página es cuatro.
    client.session.get.side_effect = requests.ConnectionError()
    with pytest.raises(FetchError, match="Cinco errores"):
        client.fetch(HOME)
    assert client.session.get.call_count == 1
    client.sleep.assert_not_called()


def test_http_response_resets_connection_counter(client):
    client.session.get.side_effect = [requests.ConnectionError(), response()]
    client.fetch(HOME)
    assert client.connection_errors == 0


def test_http_429_stops_before_fourth_attempt(client):
    client.session.get.side_effect = [response(429) for _ in range(3)]
    with pytest.raises(FetchError, match="Tres respuestas"):
        client.fetch(HOME)
    with pytest.raises(FetchError, match="detenida"):
        client.fetch(PAGE_2)
    assert client.session.get.call_count == 3
    assert client.sleep.call_args_list == [call(2), call(4)]


def test_http_503_resets_429_counter(client):
    client.session.get.side_effect = [response(n) for n in (429, 503, 429, 200)]
    client.fetch(HOME)
    assert client.consecutive_429 == 0


@pytest.mark.parametrize("seconds", [10, 60, 61])
@pytest.mark.parametrize("as_date", [False, True])
def test_http_retry_after_limits(client, seconds, as_date):
    header = format_datetime(NOW + timedelta(seconds=seconds)) if as_date else str(seconds)
    client.session.get.side_effect = [response(429, retry=header), response()]
    if seconds > 60:
        with pytest.raises(FetchError, match="Retry-After"):
            client.fetch(HOME)
        client.sleep.assert_not_called()
        assert client.session.get.call_count == 1
    else:
        client.fetch(HOME)
        client.sleep.assert_called_once_with(seconds)


@pytest.mark.parametrize("header", ["bad date", "-1", "0", "1", format_datetime(NOW - timedelta(days=1))])
def test_http_retry_after_cannot_shorten_backoff(client, header):
    client.session.get.side_effect = [response(503, retry=header), response()]
    client.fetch(HOME)
    client.sleep.assert_called_once_with(2)


@pytest.mark.parametrize("location", [None, HOME, BOOK, "https://other.example/", "//evil.example/"])
def test_http_rejected_redirect_is_never_requested(client, location):
    client.session.get.return_value = response(302, location=location)
    with pytest.raises(FetchError):
        client.fetch(HOME)
    assert client.session.get.call_count == 1
    client.sleep.assert_not_called()


def test_http_relative_redirect_and_pause(client):
    client.session.get.side_effect = [
        response(301, location="catalogue/page-2.html"),
        response(url=PAGE_2),
    ]
    assert client.fetch(HOME).url == PAGE_2
    assert client.session.get.call_args.args == (PAGE_2,)
    client.sleep.assert_called_once_with(1)


def test_http_redirect_limit(client):
    client.session.get.side_effect = [
        response(302, location=f"/catalogue/page-{i}.html") for i in range(2, 8)
    ]
    with pytest.raises(FetchError, match="Límite"):
        client.fetch(HOME)
    assert client.session.get.call_count == 6  # Petición original y cinco saltos.


def test_http_requests_session_does_not_follow_external_redirect():
    # Se ejecuta la lógica real de Session.get, sin permitir transporte de red.
    with requests.Session() as session:
        session.trust_env = False
        adapter = Mock(spec=requests.adapters.HTTPAdapter)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        redirect = response(302, location="https://example.org/other")
        redirect.request = requests.Request("GET", HOME).prepare()
        adapter.send.side_effect = [redirect]
        with pytest.raises(FetchError, match="Redirección"):
            CatalogueClient(session, sleep=Mock()).fetch(HOME)
        adapter.send.assert_called_once()
        request = adapter.send.call_args.args[0]
        assert request.url == HOME
        assert request.headers["User-Agent"] == "WebScrapping_IR-academic/1.0"


def test_http_recovered_events_are_scoped_to_their_page(client):
    client.session.get.side_effect = [
        response(503), response(), response(404, url=PAGE_2),
    ]
    client.fetch(HOME)
    with pytest.raises(FetchError, match="404"):
        client.fetch(PAGE_2)
    assert [(e["url"], e["recovered"]) for e in client.errors] == [(HOME, True), (PAGE_2, False)]
    assert client.sleep.call_args_list == [call(2), call(1)]


# Recorrido completo con red simulada y el analizador real de M1.
FIRST = (FIXTURES / "index.html").read_bytes()
SECOND = (FIXTURES / "page-2.html").read_bytes()


def test_crawl_complete_matches_manifest_and_keeps_original_bytes(client):
    client.session.get.side_effect = [response(), response(url=PAGE_2, body=SECOND)]
    result = crawl_catalogue(client)

    assert [request.args[0] for request in client.session.get.call_args_list] == [HOME, PAGE_2]
    assert result.status == "complete"
    assert result.started_at == result.finished_at == NOW
    assert result.pages_visited == 2
    assert result.pages_failed == result.cycles_avoided == 0
    assert list(result.pages.items()) == [(HOME, FIRST), (PAGE_2, SECOND)]
    assert result.catalogue.raw_urls == 4
    assert result.unique_urls == 3
    assert result.catalogue.duplicates_discarded == 1
    assert result.catalogue.errors == []
    assert "3 fichas" in result.count_note
    with (FIXTURES / "expected_urls.csv").open(encoding="utf-8", newline="") as file:
        assert list(result.catalogue.rows.values()) == list(csv.DictReader(file))


@pytest.mark.parametrize("target", ["/", "/#top", "page-2.html#top"])
def test_crawl_stops_pagination_cycle_before_new_request(client, target):
    link = f'<li class="next"><a href="{target}">next</a></li>'.encode()
    cyclic = SECOND.replace(b"</ul>", link + b"</ul>")
    client.session.get.side_effect = [response(), response(url=PAGE_2, body=cyclic)]
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert result.cycles_avoided == 1
    assert result.pages_visited == client.session.get.call_count == 2
    assert result.unique_urls == 3
    assert "Ciclo" in result.catalogue.errors[-1]["reason"]


def test_crawl_stops_redirect_to_visited_page(client):
    client.session.get.side_effect = [response(), response(302, url=PAGE_2, location="/")]
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert client.session.get.call_count == 2
    assert result.cycles_avoided == result.pages_failed == 1
    assert result.unique_urls == 2
    assert len(result.catalogue.errors) == 1


def test_crawl_retries_do_not_count_as_new_visits(client):
    client.session.get.side_effect = [
        response(503), response(), response(url=PAGE_2, body=SECOND),
    ]
    result = crawl_catalogue(client)
    assert result.status == "complete"
    assert result.pages_visited == 2
    assert result.pages_failed == 0
    assert client.session.get.call_count == 3
    assert result.catalogue.errors == [
        {"url": HOME, "reason": "HTTP 503", "http_status": 503, "recovered": True}
    ]


def test_crawl_failed_home_is_partial_and_empty(client):
    client.session.get.return_value = response(404)
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert result.pages_visited == result.pages_failed == 1
    assert result.unique_urls == 0
    assert result.pages == {}
    assert result.catalogue.errors[0]["http_status"] == 404


@pytest.mark.parametrize("code, attempts", [(404, 1), (429, 3), (503, 4)])
def test_crawl_keeps_previous_page_on_http_failure(client, code, attempts):
    client.session.get.side_effect = [response()] + [
        response(code, url=PAGE_2) for _ in range(attempts)
    ]
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert result.pages_visited == 2
    assert result.pages_failed == 1
    assert result.pages == {HOME: FIRST}
    assert result.unique_urls == result.catalogue.raw_urls == 2
    assert len(result.catalogue.errors) == attempts
    assert client.session.get.call_count == attempts + 1


@pytest.mark.parametrize("next_tag", [
    b"",
    b'<li class="next"><a href="https://example.org/">next</a></li>',
    b'<li class="next"><a href="catalogue/category/books/">next</a></li>',
])
def test_crawl_cannot_finish_early_or_leave_scope(client, next_tag):
    link = b'<li class="next"><a href="catalogue/page-2.html">next</a></li>'
    client.session.get.return_value = response(body=FIRST.replace(link, next_tag))
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert result.unique_urls == 2
    assert result.catalogue.out_of_scope == 0
    assert result.catalogue.errors
    assert client.session.get.call_count == 1


@pytest.mark.parametrize("indicator", [b"Page 3 of 3", b"Page 1 of 2", b"Page 2 of 5"])
def test_crawl_detects_inconsistent_page_sequence(client, indicator):
    changed = SECOND.replace(b"Page 2 of 2", indicator)
    client.session.get.side_effect = [response(), response(url=PAGE_2, body=changed)]
    result = crawl_catalogue(client)
    assert result.status == "partial"
    assert "inconsistente" in result.catalogue.errors[-1]["reason"]


def test_crawl_follows_discovered_url_instead_of_generating_it(client):
    target = PAGE_2 + "?lang=ES"
    first = FIRST.replace(b'page-2.html"', b'page-2.html?lang=ES#top"')
    client.session.get.side_effect = [response(body=first), response(url=target, body=SECOND)]
    result = crawl_catalogue(client)
    assert result.status == "complete"
    assert client.session.get.call_args.args == (target,)
    assert list(result.catalogue.rows.values())[-1]["catalogue_url"] == target


def test_crawl_uses_redirected_url_as_base(client):
    index = HOME + "catalogue/index.html"
    # En /catalogue/ los enlaces relativos ya no necesitan el prefijo catalogue/.
    first = FIRST.replace(b'href="catalogue/', b'href="')
    client.session.get.side_effect = [
        response(302, location=index),
        response(url=index, body=first),
        response(url=PAGE_2, body=SECOND),
    ]
    result = crawl_catalogue(client)
    assert [req.args[0] for req in client.session.get.call_args_list] == [HOME, index, PAGE_2]
    assert result.pages_visited == 2
    assert list(result.pages) == [index, PAGE_2]
    assert result.catalogue.rows[BOOK]["catalogue_url"] == index
    assert result.unique_urls == 3
    assert result.status == "complete"


def test_crawl_simulated_fifty_pages(client):
    # Solo el servidor simulado conoce las rutas de las siguientes páginas.
    urls = [HOME] + [HOME + f"catalogue/page-{n}.html" for n in range(2, 51)]
    replies = []
    for number, url in enumerate(urls, start=1):
        cards = "".join(
            f'<article class="product_pod"><h3><a href="/catalogue/sample-{number}-{i}/index.html">'
            f"Libro {number}-{i}</a></h3></article>"
            for i in range(20)
        )
        pager = f'<li class="current">Page {number} of 50</li>'
        if number < len(urls):
            pager += f'<li class="next"><a href="{urls[number]}">next</a></li>'
        replies.append(response(url=url, body=(cards + pager).encode()))
    client.session.get.side_effect = replies

    result = crawl_catalogue(client)
    assert [req.args[0] for req in client.session.get.call_args_list] == urls
    assert client.sleep.call_count == 49
    assert result.status == "complete"
    assert result.pages_visited == len(result.pages) == 50
    assert result.unique_urls == result.catalogue.raw_urls == 1000
    assert len({row["doc_id"] for row in result.catalogue.rows.values()}) == 1000
    assert result.count_note is None
    assert result.catalogue.errors == []
