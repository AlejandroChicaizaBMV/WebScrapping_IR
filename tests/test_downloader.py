"""Pruebas unitarias aisladas (sin red real) para M2 · src/downloader.py."""

from __future__ import annotations

import csv
import hashlib
import os
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import downloader
from downloader import (
    CRAWL_LOG_COLUMNS,
    DownloaderConfig,
    compute_coverage,
    download_manifest,
    is_html_content_type,
    load_manifest,
    main,
    parse_retry_after,
)

BASE_NOW = datetime(2026, 12, 30, 18, 0, 0, tzinfo=timezone.utc)
BOOK_URL_1 = "https://books.toscrape.com/catalogue/soumission_998/index.html"
BOOK_URL_2 = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"


def make_doc_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def write_manifest(
    path: Path,
    entries: list[tuple[str, str, str, str]],
    *,
    header: tuple[str, ...] = ("doc_id", "source_url", "catalogue_url", "discovered_at"),
    bom: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(
        "w", encoding="utf-8-sig" if bom else "utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(entries)
    return path


def make_response(
    *,
    status_code: int = 200,
    content: bytes = b"<html><body>OK</body></html>",
    url: str = BOOK_URL_1,
    headers: dict[str, str] | None = None,
    reason: str = "OK",
) -> SimpleNamespace:
    return SimpleNamespace(
        status_code=status_code,
        content=content,
        url=url,
        headers=headers if headers is not None else {"Content-Type": "text/html"},
        reason=reason,
    )


class FakeSession:
    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, object]] = []
        self.closed = False

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str],
        timeout: tuple[float, float],
        allow_redirects: bool,
    ) -> object:
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )
        if not self._outcomes:
            raise AssertionError(f"Solicitud inesperada para {url}")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def close(self) -> None:
        self.closed = True


class FakeClock:
    def __init__(self, step_s: float = 0.1) -> None:
        self.current = 0.0
        self.step_s = step_s

    def monotonic(self) -> float:
        value = self.current
        self.current += self.step_s
        return value


def read_log_rows(log_path: Path) -> list[dict[str, str]]:
    raw = log_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    assert raw.count(b"\r\n") == raw.count(b"\n") == raw.count(b"\r")
    with log_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames or ()) == CRAWL_LOG_COLUMNS
        return list(reader)


def test_download_valid_html_preserves_bytes(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    sample_bytes = (
        "<html><body><h1>Soumission</h1><p>£51.77 — nôtre s’engage…</p></body></html>"
    ).encode("utf-8")
    session = FakeSession(
        [make_response(content=sample_bytes, headers={"Content-Type": "text/html"})]
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    sleeps: list[float] = []

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    saved = output_dir / f"{doc_id}.html"
    assert saved.read_bytes() == sample_bytes
    assert len(session.calls) == 1
    assert session.calls[0]["headers"] == {"User-Agent": "WebScrapping_IR-academic/1.0"}
    assert session.calls[0]["timeout"] == (5.0, 15.0)
    assert session.calls[0]["allow_redirects"] is False
    assert sleeps == []
    assert session.closed is False

    rows = read_log_rows(log_path)
    assert len(rows) == 1
    row = rows[0]
    assert row["doc_id"] == doc_id
    assert row["status"] == "ok"
    assert row["http_status"] == "200"
    assert row["bytes"] == str(len(sample_bytes))
    assert row["sha256"] == hashlib.sha256(sample_bytes).hexdigest()
    assert row["html_path"] == saved.as_posix()
    assert row["fetched_at"] == "2026-12-30T18:00:00Z"
    assert row["error"] == ""

    assert summary.downloaded_ok == 1
    assert summary.coverage == 1.0
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_http_404_no_retry(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [make_response(status_code=404, content=b"Not Found", reason="Not Found")]
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    sleeps: list[float] = []

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 1
    assert sleeps == []
    assert not (output_dir / f"{doc_id}.html").exists()
    rows = read_log_rows(log_path)
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["http_status"] == "404"
    assert rows[0]["bytes"] == ""
    assert rows[0]["html_path"] == ""
    assert rows[0]["sha256"] == ""
    assert "404" in rows[0]["error"]
    assert summary.coverage == 0.0
    assert summary.exit_code == 0


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "application/pdf"},
        {"Content-Type": "text/plain; charset=utf-8"},
        {},
    ],
)
def test_non_html_content_type_200_rejected(
    tmp_path: Path, headers: dict[str, str]
) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession([make_response(status_code=200, content=b"%PDF", headers=headers)])
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 1
    assert not (output_dir / f"{doc_id}.html").exists()
    rows = read_log_rows(log_path)
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["http_status"] == "200"
    assert "Content-Type" in rows[0]["error"]
    assert summary.coverage == 0.0


def test_html_content_type_variants() -> None:
    assert is_html_content_type("TEXT/HTML; Charset=UTF-8") is True
    assert is_html_content_type("application/xhtml+xml") is True
    assert is_html_content_type("application/pdf") is False
    assert is_html_content_type(None) is False


def test_empty_html_body_200_rejected(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession([make_response(status_code=200, content=b"")])
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 1
    assert not (output_dir / f"{doc_id}.html").exists()
    rows = read_log_rows(log_path)
    assert rows[0]["status"] == "failed"
    assert "0 bytes" in rows[0]["error"]
    assert summary.coverage == 0.0


@pytest.mark.parametrize(
    "redirect_url",
    [
        "https://example.com/catalogue/libro/index.html",
        "https://evil.books.toscrape.com/catalogue/libro/index.html",
    ],
)
def test_redirect_outside_domain_rejected(tmp_path: Path, redirect_url: str) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [
            make_response(
                status_code=302,
                content=b"",
                url=BOOK_URL_1,
                headers={"Location": redirect_url},
                reason="Found",
            )
        ]
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 1
    assert session.calls[0]["allow_redirects"] is False
    assert not (output_dir / f"{doc_id}.html").exists()
    rows = read_log_rows(log_path)
    assert rows[0]["status"] == "failed"
    assert rows[0]["http_status"] == "302"
    assert rows[0]["final_url"] == redirect_url
    assert summary.coverage == 0.0


def test_redirect_relative_cycle_and_limit(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    # 1) Redirección relativa válida respetando pausa >= 1.0 s
    sleeps: list[float] = []
    rel_session = FakeSession(
        [
            make_response(
                status_code=302,
                url=BOOK_URL_1,
                headers={"Location": "../a-light-in-the-attic_1000/index.html"},
                reason="Found",
            ),
            make_response(status_code=200, url=BOOK_URL_2, content=b"<html>ok</html>"),
        ]
    )
    ok_summary = download_manifest(
        manifest,
        tmp_path / "books_ok",
        tmp_path / "log_ok.csv",
        session=rel_session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock(step_s=0.1).monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert ok_summary.downloaded_ok == 1
    assert len(rel_session.calls) == 2
    assert rel_session.calls[1]["url"] == BOOK_URL_2
    assert len(sleeps) == 1 and sleeps[0] == pytest.approx(0.9)

    # 2) Location ausente
    missing_loc_session = FakeSession(
        [make_response(status_code=302, url=BOOK_URL_1, headers={}, reason="Found")]
    )
    missing_loc = download_manifest(
        manifest,
        tmp_path / "books_noloc",
        tmp_path / "log_noloc.csv",
        session=missing_loc_session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(missing_loc_session.calls) == 1
    assert missing_loc.coverage == 0.0
    assert "Location" in read_log_rows(tmp_path / "log_noloc.csv")[0]["error"]

    # 3) Ciclo de redirección
    cycle_session = FakeSession(
        [
            make_response(
                status_code=301,
                url=BOOK_URL_1,
                headers={"Location": BOOK_URL_2},
                reason="Moved",
            ),
            make_response(
                status_code=302,
                url=BOOK_URL_2,
                headers={"Location": BOOK_URL_1},
                reason="Found",
            ),
        ]
    )
    cycle = download_manifest(
        manifest,
        tmp_path / "books_cycle",
        tmp_path / "log_cycle.csv",
        session=cycle_session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(cycle_session.calls) == 2
    assert cycle.coverage == 0.0
    assert "Ciclo" in read_log_rows(tmp_path / "log_cycle.csv")[0]["error"]

    # 4) Límite de 5 saltos excedido
    chain_outcomes = [
        make_response(
            status_code=302,
            url=f"https://books.toscrape.com/catalogue/step_{i}/index.html",
            headers={"Location": f"https://books.toscrape.com/catalogue/step_{i + 1}/index.html"},
            reason="Found",
        )
        for i in range(6)
    ]
    limit_session = FakeSession(chain_outcomes)
    limited = download_manifest(
        manifest,
        tmp_path / "books_limit",
        tmp_path / "log_limit.csv",
        session=limit_session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(limit_session.calls) == 6
    assert limited.coverage == 0.0
    assert "5 redirecciones" in read_log_rows(tmp_path / "log_limit.csv")[0]["error"]


def test_http_429_retries_with_backoff_and_succeeds(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(status_code=200, content=b"<html>ok</html>"),
        ]
    )
    sleeps: list[float] = []
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert sleeps == [2.0, 4.0]
    rows = read_log_rows(log_path)
    assert [r["status"] for r in rows] == ["failed", "failed", "ok"]
    assert summary.downloaded_ok == 1
    assert summary.failed_attempts == 2
    assert summary.failed_unique_docs == 0
    assert summary.coverage == 1.0
    assert summary.exit_code == 0


def test_retry_after_seconds_and_http_date(tmp_path: Path) -> None:
    future_hdr = format_datetime(BASE_NOW + timedelta(seconds=7), usegmt=True)
    past_hdr = format_datetime(BASE_NOW - timedelta(seconds=10), usegmt=True)

    assert parse_retry_after("5", BASE_NOW) == 5.0
    assert parse_retry_after(future_hdr, BASE_NOW) == 7.0
    assert parse_retry_after(past_hdr, BASE_NOW) == 0.0
    assert parse_retry_after("-5", BASE_NOW) is None
    assert parse_retry_after("invalido", BASE_NOW) is None
    assert parse_retry_after(None, BASE_NOW) is None

    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [
            make_response(
                status_code=429,
                reason="Too Many Requests",
                headers={"Retry-After": "5"},
            ),
            make_response(
                status_code=429,
                reason="Too Many Requests",
                headers={"Retry-After": future_hdr},
            ),
            make_response(
                status_code=503,
                reason="Service Unavailable",
                headers={"Retry-After": past_hdr},
            ),
            make_response(status_code=200, content=b"<html>ok</html>"),
        ]
    )
    sleeps: list[float] = []

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        tmp_path / "crawl_log.csv",
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert sleeps == [5.0, 7.0, 8.0]
    assert summary.downloaded_ok == 1
    assert summary.failed_attempts == 3
    assert summary.coverage == 1.0


def test_retry_after_above_cap_stops_run(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [
            make_response(
                status_code=429,
                reason="Too Many Requests",
                headers={"Retry-After": "120"},
            )
        ]
    )
    sleeps: list[float] = []
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert sleeps == []
    assert len(session.calls) == 1
    assert summary.stopped_reason == "retry_after_exceeded"
    assert summary.exit_code == 1
    assert "Retry-After=120" in read_log_rows(log_path)[0]["error"]


def test_three_consecutive_429_stops_run(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    session = FakeSession(
        [
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(status_code=429, reason="Too Many Requests"),
        ]
    )
    sleeps: list[float] = []

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        tmp_path / "crawl_log.csv",
        config=DownloaderConfig(max_retries=1),
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 3
    assert summary.stopped_reason == "consecutive_429"
    assert summary.exit_code == 1
    assert summary.failed_attempts == 3
    assert summary.failed_unique_docs == 2


@pytest.mark.parametrize("status_code", [500, 503])
def test_http_500_503_exhaust_three_retries(tmp_path: Path, status_code: int) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [make_response(status_code=status_code, reason="Server Error") for _ in range(4)]
    )
    sleeps: list[float] = []
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 4
    assert sleeps == [2.0, 4.0, 8.0]
    rows = read_log_rows(log_path)
    assert len(rows) == 4
    assert all(r["status"] == "failed" and r["http_status"] == str(status_code) for r in rows)
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


@pytest.mark.parametrize(
    ("exc", "expected_fragment"),
    [
        (requests.ConnectTimeout("connect boom"), "conexión"),
        (requests.ReadTimeout("read boom"), "lectura"),
    ],
)
def test_connect_and_read_timeout_retries(
    tmp_path: Path, exc: requests.Timeout, expected_fragment: str
) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession([exc for _ in range(4)])
    sleeps: list[float] = []
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 4
    assert sleeps == [2.0, 4.0, 8.0]
    rows = read_log_rows(log_path)
    assert len(rows) == 4
    assert all(
        r["final_url"] == ""
        and r["http_status"] == ""
        and expected_fragment in r["error"]
        for r in rows
    )
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_five_consecutive_connection_errors_stops_run(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    session = FakeSession([requests.ConnectionError("dns fail") for _ in range(5)])
    log_path = tmp_path / "crawl_log.csv"

    summary = download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert len(session.calls) == 5
    assert len(read_log_rows(log_path)) == 5
    assert summary.stopped_reason == "consecutive_connection_errors"
    assert summary.exit_code == 1


def test_resume_skips_valid_file_without_http(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    payload = b"<html><body>libro</body></html>"

    download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession([make_response(content=payload)]),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    second_session = FakeSession([])
    sleeps: list[float] = []
    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=second_session,
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW + timedelta(minutes=5),
    )

    assert second_session.calls == []
    assert sleeps == []
    rows = read_log_rows(log_path)
    assert [r["status"] for r in rows] == ["ok", "skipped"]
    skipped = rows[1]
    assert skipped["final_url"] == ""
    assert skipped["http_status"] == ""
    assert skipped["elapsed_ms"] == ""
    assert skipped["error"] == ""
    assert skipped["bytes"] == str(len(payload))
    assert skipped["sha256"] == hashlib.sha256(payload).hexdigest()
    assert summary.skipped_valid == 1
    assert summary.coverage == 1.0


@pytest.mark.parametrize("mode", ["missing", "corrupt_same_size"])
def test_resume_redownloads_missing_or_corrupt_file(tmp_path: Path, mode: str) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    payload = b"<html><body>original</body></html>"

    download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession([make_response(content=payload)]),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    target = output_dir / f"{doc_id}.html"
    if mode == "missing":
        target.unlink()
    else:
        target.write_bytes(b"X" + payload[1:])

    second_session = FakeSession([make_response(content=payload)])
    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=second_session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW + timedelta(minutes=2),
    )

    assert len(second_session.calls) == 1
    assert target.read_bytes() == payload
    assert [r["status"] for r in read_log_rows(log_path)] == ["ok", "ok"]
    assert summary.downloaded_ok == 1
    assert summary.skipped_valid == 0


def test_force_flag_redownloads_valid_file(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    payload = b"<html>v1</html>"

    download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession([make_response(content=payload)]),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    second_session = FakeSession([make_response(content=payload)])
    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        config=DownloaderConfig(force=True),
        session=second_session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW + timedelta(minutes=1),
    )

    assert len(second_session.calls) == 1
    assert [r["status"] for r in read_log_rows(log_path)] == ["ok", "ok"]
    assert summary.downloaded_ok == 1
    assert summary.skipped_valid == 0


def test_write_failure_cleans_tmp_and_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"

    def fail_replace(_src: Path, _dst: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    summary = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession([make_response(content=b"<html>ok</html>")]),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )

    assert not (output_dir / f"{doc_id}.html").exists()
    assert not (output_dir / f"{doc_id}.html.tmp").exists()
    rows = read_log_rows(log_path)
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["http_status"] == "200"
    assert rows[0]["bytes"] == ""
    assert rows[0]["html_path"] == ""
    assert rows[0]["sha256"] == ""
    assert "disk full" in rows[0]["error"]
    assert summary.stopped_reason == "write_error"
    assert summary.exit_code == 1


def test_manifest_deduplicates_and_rejects_bad_doc_id(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    dup_manifest = write_manifest(
        tmp_path / "dup.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id1, BOOK_URL_1, "https://books.toscrape.com/catalogue/page-2.html", "2026-12-30T18:00:05Z"),
        ],
    )
    rows, duplicates = load_manifest(dup_manifest)
    assert len(rows) == 1
    assert duplicates == 1
    assert rows[0].catalogue_url == "https://books.toscrape.com/"

    bad_hash_manifest = write_manifest(
        tmp_path / "bad_hash.csv",
        [("0" * 64, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    with pytest.raises(ValueError):
        load_manifest(bad_hash_manifest)

    ext_url = "https://example.com/book/index.html"
    ext_manifest = write_manifest(
        tmp_path / "ext.csv",
        [(make_doc_id(ext_url), ext_url, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    with pytest.raises(ValueError):
        load_manifest(ext_manifest)

    frag_url = f"{BOOK_URL_1}#section"
    frag_manifest = write_manifest(
        tmp_path / "frag.csv",
        [(make_doc_id(frag_url), frag_url, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    with pytest.raises(ValueError):
        load_manifest(frag_manifest)

    bom_manifest = write_manifest(
        tmp_path / "bom.csv",
        [(id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
        bom=True,
    )
    with pytest.raises(ValueError):
        load_manifest(bom_manifest)

    with pytest.raises(ValueError):
        load_manifest(tmp_path / "missing.csv")


def test_empty_manifest_rejected_as_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty_manifest = write_manifest(tmp_path / "empty.csv", [])
    log_path = tmp_path / "crawl_log.csv"
    session = FakeSession([])

    with pytest.raises(ValueError):
        load_manifest(empty_manifest)

    with pytest.raises(ValueError):
        compute_coverage(set(), log_path, tmp_path / "books")

    with pytest.raises(ValueError):
        download_manifest(
            empty_manifest,
            tmp_path / "books",
            log_path,
            session=session,
            sleep_fn=lambda _: None,
        )

    assert session.calls == []
    assert not log_path.exists()

    exit_code = main(
        [
            "--manifest",
            str(empty_manifest),
            "--output-dir",
            str(tmp_path / "books"),
            "--log",
            str(log_path),
        ]
    )
    assert exit_code == 2
    assert not log_path.exists()
    assert "Error de entrada" in capsys.readouterr().err


def test_coverage_counts_unique_valid_docs_and_min_delay(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    output_dir = tmp_path / "books"
    log_path = tmp_path / "crawl_log.csv"
    sleeps: list[float] = []

    summary_1 = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession(
            [
                make_response(content=b"<html>1</html>", url=BOOK_URL_1),
                make_response(status_code=404, url=BOOK_URL_2, reason="Not Found"),
            ]
        ),
        sleep_fn=sleeps.append,
        monotonic_fn=FakeClock(step_s=0.1).monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(0.9)
    assert summary_1.valid_docs_total == 1
    assert summary_1.coverage == 0.5

    summary_2 = download_manifest(
        manifest,
        output_dir,
        log_path,
        session=FakeSession(
            [make_response(status_code=404, url=BOOK_URL_2, reason="Not Found")]
        ),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW + timedelta(minutes=1),
    )
    assert summary_2.skipped_valid == 1
    assert summary_2.valid_docs_total == 1
    assert summary_2.coverage == 0.5


def test_cli_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing_code = main(["--manifest", str(tmp_path / "no_existe.csv")])
    assert missing_code == 2
    assert "Error de entrada" in capsys.readouterr().err

    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    fake_session = FakeSession([make_response(content=b"<html>cli</html>")])
    monkeypatch.setattr(downloader.requests, "Session", lambda: fake_session)

    ok_code = main(
        [
            "--manifest",
            str(manifest),
            "--output-dir",
            str(tmp_path / "books"),
            "--log",
            str(tmp_path / "crawl_log.csv"),
        ]
    )
    captured = capsys.readouterr()
    assert ok_code == 0
    assert fake_session.closed is True
    assert "Cobertura: 1/1 (100.00%)" in captured.out
def test_redirect_resets_consecutive_429_counter(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    session = FakeSession(
        [
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(status_code=429, reason="Too Many Requests"),
            make_response(
                status_code=302,
                url=BOOK_URL_1,
                headers={"Location": BOOK_URL_2},
                reason="Found",
            ),
            make_response(status_code=429, url=BOOK_URL_2, reason="Too Many Requests"),
            make_response(status_code=200, url=BOOK_URL_1, content=b"<html>ok</html>"),
        ]
    )
    summary = download_manifest(
        manifest,
        tmp_path / "books",
        tmp_path / "crawl_log.csv",
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(session.calls) == 5
    assert summary.downloaded_ok == 1
    assert summary.failed_attempts == 3
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_redirect_resets_consecutive_connection_errors(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    target = "https://books.toscrape.com/catalogue/destino_1/index.html"
    session = FakeSession(
        [
            requests.ConnectionError("err 1"),
            requests.ConnectionError("err 2"),
            requests.ConnectionError("err 3"),
            requests.ConnectionError("err 4"),
            make_response(
                status_code=302,
                url=BOOK_URL_2,
                headers={"Location": target},
                reason="Found",
            ),
            requests.ConnectionError("err tras 302"),
            make_response(status_code=200, url=BOOK_URL_2, content=b"<html>ok</html>"),
        ]
    )
    summary = download_manifest(
        manifest,
        tmp_path / "books",
        tmp_path / "crawl_log.csv",
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(session.calls) == 7
    assert summary.downloaded_ok == 1
    assert summary.valid_docs_total == 1
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_malformed_redirect_location_fails_and_continues(tmp_path: Path) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    session = FakeSession(
        [
            make_response(
                status_code=302,
                url=BOOK_URL_1,
                headers={"Location": "https://["},
                reason="Found",
            ),
            make_response(status_code=200, url=BOOK_URL_2, content=b"<html>ok2</html>"),
        ]
    )
    log_path = tmp_path / "crawl_log.csv"
    summary = download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(session.calls) == 2
    rows = read_log_rows(log_path)
    assert [r["status"] for r in rows] == ["failed", "ok"]
    assert rows[0]["http_status"] == "302"
    assert rows[0]["final_url"] == ""
    assert "Location inválido" in rows[0]["error"]
    assert summary.valid_docs_total == 1
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_exception_elapsed_ms_excludes_courtesy_and_backoff_sleeps(
    tmp_path: Path,
) -> None:
    id1 = make_doc_id(BOOK_URL_1)
    id2 = make_doc_id(BOOK_URL_2)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (id1, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (id2, BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
        ],
    )
    now = {"t": 0.0}

    def mono() -> float:
        return now["t"]

    def fake_sleep(seconds: float) -> None:
        now["t"] += seconds

    class TimedSession:
        def __init__(self) -> None:
            self.steps = [
                (0.10, make_response(status_code=404, url=BOOK_URL_1, reason="Not Found")),
                (0.10, requests.ReadTimeout("slow read")),
                (0.15, requests.ConnectTimeout("slow connect")),
            ]

        def get(self, _url: str, **_kwargs: object) -> object:
            dur, outcome = self.steps.pop(0)
            now["t"] += dur
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

    log_path = tmp_path / "crawl_log.csv"
    download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        config=DownloaderConfig(max_retries=1),
        session=TimedSession(),
        sleep_fn=fake_sleep,
        monotonic_fn=mono,
        now_utc_fn=lambda: BASE_NOW,
    )
    rows = read_log_rows(log_path)
    assert [r["elapsed_ms"] for r in rows] == ["100", "100", "150"]


@pytest.mark.parametrize(
    "bad_location",
    [
        "https://usuario_prueba:secreto_prueba@example.com/libro",
        "https://usuario_prueba:secreto_prueba@[",
        "https://usuario_prueba:secreto_prueba@books.toscrape.com/catalogue/x/index.html",
        "https://example.com/libro?token=tok_secreto_123",
    ],
)
def test_redirect_sensitive_data_redacted_in_crawl_log(
    tmp_path: Path, bad_location: str
) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    log_path = tmp_path / "crawl_log.csv"
    session = FakeSession(
        [
            make_response(
                status_code=302,
                url=BOOK_URL_1,
                headers={"Location": bad_location},
                reason="Found",
            )
        ]
    )
    download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=session,
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    assert len(session.calls) == 1
    raw_text = log_path.read_text(encoding="utf-8")
    assert "usuario_prueba" not in raw_text
    assert "secreto_prueba" not in raw_text
    assert "tok_secreto_123" not in raw_text
    assert "***" in raw_text
    rows = read_log_rows(log_path)
    assert rows[0]["status"] == "failed"
    assert rows[0]["http_status"] == "302"


def test_crawl_log_uses_rfc4180_crlf(tmp_path: Path) -> None:
    doc_id = make_doc_id(BOOK_URL_1)
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(doc_id, BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    log_path = tmp_path / "crawl_log.csv"
    download_manifest(
        manifest,
        tmp_path / "books",
        log_path,
        session=FakeSession([make_response(content=b"<html>crlf</html>")]),
        sleep_fn=lambda _: None,
        monotonic_fn=FakeClock().monotonic,
        now_utc_fn=lambda: BASE_NOW,
    )
    raw = log_path.read_bytes()
    assert raw.startswith(
        b"doc_id,source_url,final_url,status,http_status,fetched_at,"
        b"elapsed_ms,bytes,html_path,sha256,error\r\n"
    )
    assert raw.endswith(b"\r\n")
    assert raw.count(b"\r\n") == raw.count(b"\n") == raw.count(b"\r") == 2
def test_session_malformed_redirect_location_fails_and_continues(tmp_path: Path) -> None:
    from requests.adapters import BaseAdapter

    book_url_3 = "https://books.toscrape.com/catalogue/tercer_libro_3/index.html"
    manifest = write_manifest(
        tmp_path / "urls.csv",
        [
            (make_doc_id(BOOK_URL_1), BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z"),
            (make_doc_id(BOOK_URL_2), BOOK_URL_2, "https://books.toscrape.com/", "2026-12-30T18:00:01Z"),
            (make_doc_id(book_url_3), book_url_3, "https://books.toscrape.com/", "2026-12-30T18:00:02Z"),
        ],
    )

    class LocalAdapter(BaseAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.responses = [
                (302, {"Location": "https://["}, b""),
                (200, {"Content-Type": "text/html"}, b"<html>ok2</html>"),
                (200, {"Content-Type": "text/html"}, b"<html>ok3</html>"),
            ]
            self.urls: list[str] = []

        def send(
            self, request: requests.PreparedRequest, **_kwargs: object
        ) -> requests.Response:
            self.urls.append(request.url or "")
            status_code, headers, content = self.responses.pop(0)
            resp = requests.Response()
            resp.status_code = status_code
            resp.url = request.url or ""
            resp.headers.update(headers)
            resp._content = content
            resp.request = request
            return resp

        def close(self) -> None:
            return None

    adapter = LocalAdapter()
    log_path = tmp_path / "crawl_log.csv"
    with requests.Session() as session:
        session.mount("https://", adapter)
        summary = download_manifest(
            manifest,
            tmp_path / "books",
            log_path,
            session=session,
            sleep_fn=lambda _: None,
            monotonic_fn=FakeClock().monotonic,
            now_utc_fn=lambda: BASE_NOW,
        )

    assert adapter.urls == [BOOK_URL_1, BOOK_URL_2, book_url_3]
    rows = read_log_rows(log_path)
    assert [r["status"] for r in rows] == ["failed", "ok", "ok"]
    assert rows[0]["final_url"] == ""
    assert rows[0]["http_status"] == ""
    assert "Invalid IPv6 URL" in rows[0]["error"]
    assert summary.failed_attempts == 1
    assert summary.valid_docs_total == 2
    assert summary.stopped_reason is None
    assert summary.exit_code == 0


def test_ok_row_sanitizes_sensitive_query_in_final_url(tmp_path: Path) -> None:
    from requests.adapters import BaseAdapter

    manifest = write_manifest(
        tmp_path / "urls.csv",
        [(make_doc_id(BOOK_URL_1), BOOK_URL_1, "https://books.toscrape.com/", "2026-12-30T18:00:00Z")],
    )
    redirect_target = (
        "https://books.toscrape.com/catalogue/destino_ok/index.html"
        "?token=dummy_value&lang=es"
    )

    class RedirectOkAdapter(BaseAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.responses = [
                (302, {"Location": redirect_target}, b""),
                (200, {"Content-Type": "text/html; charset=utf-8"}, b"<html>ok</html>"),
            ]
            self.urls: list[str] = []

        def send(
            self, request: requests.PreparedRequest, **_kwargs: object
        ) -> requests.Response:
            self.urls.append(request.url or "")
            status_code, headers, content = self.responses.pop(0)
            resp = requests.Response()
            resp.status_code = status_code
            resp.url = request.url or ""
            resp.headers.update(headers)
            resp._content = content
            resp.request = request
            return resp

        def close(self) -> None:
            return None

    adapter = RedirectOkAdapter()
    log_path = tmp_path / "crawl_log.csv"
    with requests.Session() as session:
        session.mount("https://", adapter)
        summary = download_manifest(
            manifest,
            tmp_path / "books",
            log_path,
            session=session,
            sleep_fn=lambda _: None,
            monotonic_fn=FakeClock().monotonic,
            now_utc_fn=lambda: BASE_NOW,
        )

    assert adapter.urls == [BOOK_URL_1, redirect_target]
    raw_text = log_path.read_text(encoding="utf-8")
    assert "dummy_value" not in raw_text
    rows = read_log_rows(log_path)
    assert len(rows) == 1
    assert rows[0]["status"] == "ok"
    assert rows[0]["http_status"] == "200"
    assert rows[0]["final_url"] == (
        "https://books.toscrape.com/catalogue/destino_ok/index.html"
        "?token=***&lang=es"
    )
    assert summary.downloaded_ok == 1
    assert summary.exit_code == 0
