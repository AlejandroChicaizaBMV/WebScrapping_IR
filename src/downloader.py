"""M2 · Downloader: adquisición secuencial, validada y reanudable de HTML."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import re
import stat
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

MANIFEST_COLUMNS: tuple[str, ...] = (
    "doc_id",
    "source_url",
    "catalogue_url",
    "discovered_at",
)

CRAWL_LOG_COLUMNS: tuple[str, ...] = (
    "doc_id",
    "source_url",
    "final_url",
    "status",
    "http_status",
    "fetched_at",
    "elapsed_ms",
    "bytes",
    "html_path",
    "sha256",
    "error",
)

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DIGITS_ONLY_RE = re.compile(r"^[0-9]+$")
_URL_USERINFO_RE = re.compile(r"(?i)((?:[a-z][a-z0-9+.-]*:)?//)[^\s/?#]*@")
_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:api[_-]?key|access[_-]?token|id[_-]?token|refresh[_-]?token|"
    r"token|password|passwd|pwd|secret|client[_-]?secret|auth(?:orization)?|"
    r"session(?:id)?|cookie|set-cookie)=)([^&#\s]+)"
)
HTML_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml"})
REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
RETRYABLE_STATUS_CODES = frozenset({429, 500, 503})
_READ_CHUNK_SIZE = 65536


@dataclass(frozen=True)
class DownloaderConfig:
    allowed_host: str = "books.toscrape.com"
    user_agent: str = "WebScrapping_IR-academic/1.0"
    connect_timeout_s: float = 5.0
    read_timeout_s: float = 15.0
    min_delay_s: float = 1.0
    max_retries: int = 3
    backoff_base_s: float = 2.0
    max_retry_after_s: float = 60.0
    max_consecutive_429: int = 3
    max_consecutive_conn_errors: int = 5
    max_redirects: int = 5
    max_error_length: int = 240
    force: bool = False


@dataclass(frozen=True)
class ManifestRow:
    doc_id: str
    source_url: str
    catalogue_url: str
    discovered_at: str


@dataclass(frozen=True)
class CrawlLogRow:
    doc_id: str
    source_url: str
    final_url: str | None
    status: str
    http_status: int | None
    fetched_at: str
    elapsed_ms: int | None
    bytes: int | None
    html_path: str | None
    sha256: str | None
    error: str | None


@dataclass(frozen=True)
class DownloadSummary:
    total_unique_urls: int
    manifest_duplicates: int
    downloaded_ok: int
    skipped_valid: int
    failed_attempts: int
    failed_unique_docs: int
    valid_docs_total: int
    coverage: float
    stopped_reason: str | None
    exit_code: int


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _redact_sensitive_text(text: str) -> str:
    redacted = _URL_USERINFO_RE.sub(r"\1***@", text)
    return _SENSITIVE_QUERY_RE.sub(r"\1***", redacted)


def _sanitize_url(url: str) -> str:
    return _redact_sensitive_text(url.replace("\r", " ").replace("\n", " ").strip())


def _sanitize_error(message: str, max_length: int) -> str:
    collapsed = " ".join(message.replace("\r", " ").replace("\n", " ").split())
    collapsed = _redact_sensitive_text(collapsed)
    if not collapsed:
        return "Error desconocido"
    if len(collapsed) <= max_length:
        return collapsed
    return collapsed[: max_length - 3].rstrip() + "..."


def _parse_optional_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _format_html_path(
    target_path: Path, output_dir: Path, base_dir: Path | None
) -> str:
    if base_dir is not None:
        return target_path.relative_to(base_dir).as_posix()
    if not output_dir.is_absolute():
        return (output_dir / target_path.name).as_posix()
    return target_path.as_posix()


def is_allowed_url(url: str, allowed_host: str = "books.toscrape.com") -> bool:
    """Valida esquema HTTP(S), ausencia de credenciales/fragmento y host exacto."""
    if not url or any(ch.isspace() for ch in url):
        return False
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
        _ = parts.port
    except ValueError:
        return False
    if parts.scheme.lower() not in {"http", "https"}:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.fragment:
        return False
    if hostname is None:
        return False
    return hostname.lower() == allowed_host.lower()


def is_html_content_type(header_value: str | None) -> bool:
    """Acepta únicamente text/html o application/xhtml+xml."""
    if not header_value:
        return False
    media_type = header_value.split(";", 1)[0].strip().lower()
    return media_type in HTML_CONTENT_TYPES


def parse_retry_after(
    header_value: str | None, now_utc: datetime
) -> float | None:
    """Interpreta Retry-After (delay-seconds o HTTP-date RFC 9110)."""
    if header_value is None:
        return None
    value = header_value.strip()
    if not value:
        return None
    if DIGITS_ONLY_RE.fullmatch(value):
        return float(int(value))

    try:
        target_dt = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None

    if target_dt.tzinfo is None:
        target_dt = target_dt.replace(tzinfo=timezone.utc)
    else:
        target_dt = target_dt.astimezone(timezone.utc)

    now_ref = (
        now_utc.replace(tzinfo=timezone.utc)
        if now_utc.tzinfo is None
        else now_utc.astimezone(timezone.utc)
    )
    delta = (target_dt - now_ref).total_seconds()
    return 0.0 if delta <= 0.0 else delta


def load_manifest(
    manifest_path: Path, allowed_host: str = "books.toscrape.com"
) -> tuple[list[ManifestRow], int]:
    """Lee y valida urls.csv en UTF-8 sin BOM; rechaza manifiestos vacíos y deduplica."""
    if not manifest_path.is_file():
        raise ValueError(f"Manifiesto no encontrado: {manifest_path}")

    try:
        raw = manifest_path.read_bytes()
    except OSError as exc:
        raise ValueError(f"No se pudo leer el manifiesto: {exc}") from exc

    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("El manifiesto debe estar en UTF-8 sin BOM.")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"El manifiesto no es UTF-8 válido: {exc}") from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    fieldnames = reader.fieldnames
    if fieldnames is None:
        raise ValueError("El manifiesto está vacío o no tiene cabecera.")
    missing_cols = [col for col in MANIFEST_COLUMNS if col not in fieldnames]
    if missing_cols:
        raise ValueError(
            f"Faltan columnas obligatorias en el manifiesto: {', '.join(missing_cols)}"
        )

    rows: list[ManifestRow] = []
    seen_doc_ids: set[str] = set()
    duplicates = 0

    for line_num, raw_row in enumerate(reader, start=2):
        if None in raw_row or any(raw_row.get(col) is None for col in MANIFEST_COLUMNS):
            raise ValueError(
                f"Fila {line_num}: número de columnas inconsistente en el manifiesto."
            )

        doc_id = raw_row["doc_id"]
        source_url = raw_row["source_url"]
        catalogue_url = raw_row["catalogue_url"]
        discovered_at = raw_row["discovered_at"]

        if not HEX64_RE.fullmatch(doc_id):
            raise ValueError(
                f"Fila {line_num}: doc_id inválido (se esperan 64 hex en minúsculas)."
            )
        if not is_allowed_url(source_url, allowed_host):
            raise ValueError(
                f"Fila {line_num}: source_url fuera de alcance o inválida: {source_url}"
            )
        expected_doc_id = hashlib.sha256(source_url.encode("utf-8")).hexdigest()
        if doc_id != expected_doc_id:
            raise ValueError(
                f"Fila {line_num}: doc_id no coincide con SHA-256 de source_url."
            )
        if not catalogue_url.strip():
            raise ValueError(f"Fila {line_num}: catalogue_url está vacío.")
        if not discovered_at.strip() or not discovered_at.endswith("Z"):
            raise ValueError(
                f"Fila {line_num}: discovered_at debe ser ISO 8601 UTC con sufijo 'Z'."
            )
        try:
            datetime.fromisoformat(discovered_at)
        except ValueError as exc:
            raise ValueError(
                f"Fila {line_num}: discovered_at no es una fecha ISO 8601 válida."
            ) from exc

        if doc_id in seen_doc_ids:
            duplicates += 1
            continue

        seen_doc_ids.add(doc_id)
        rows.append(
            ManifestRow(
                doc_id=doc_id,
                source_url=source_url,
                catalogue_url=catalogue_url,
                discovered_at=discovered_at,
            )
        )

    if not rows:
        raise ValueError("El manifiesto está vacío (0 filas de datos).")

    return rows, duplicates


def verify_local_file(
    target_path: Path, expected_bytes: int, expected_sha256: str
) -> bool:
    """Comprueba existencia, tipo regular, tamaño > 0 y SHA-256 en disco."""
    if expected_bytes <= 0 or not HEX64_RE.fullmatch(expected_sha256):
        return False
    try:
        st = target_path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size != expected_bytes:
            return False
        hasher = hashlib.sha256()
        actual_bytes = 0
        with target_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(_READ_CHUNK_SIZE), b""):
                actual_bytes += len(chunk)
                hasher.update(chunk)
    except OSError:
        return False
    return actual_bytes == expected_bytes and hasher.hexdigest() == expected_sha256


def load_last_valid_entries(log_path: Path) -> dict[str, CrawlLogRow]:
    """Devuelve la última entrada válida (ok o skipped) por doc_id en crawl_log.csv."""
    if not log_path.is_file():
        return {}

    try:
        raw = log_path.read_bytes()
    except OSError as exc:
        raise ValueError(f"No se pudo leer crawl_log.csv: {exc}") from exc

    if not raw:
        return {}

    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("crawl_log.csv debe estar en UTF-8 sin BOM.")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"crawl_log.csv no es UTF-8 válido: {exc}") from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    fieldnames = reader.fieldnames
    if fieldnames is None:
        return {}
    missing_cols = [col for col in CRAWL_LOG_COLUMNS if col not in fieldnames]
    if missing_cols:
        raise ValueError(
            f"Faltan columnas obligatorias en crawl_log.csv: {', '.join(missing_cols)}"
        )

    last_valid: dict[str, CrawlLogRow] = {}
    for raw_row in reader:
        if None in raw_row or any(raw_row.get(col) is None for col in CRAWL_LOG_COLUMNS):
            continue
        if raw_row["status"] not in {"ok", "skipped"}:
            continue

        doc_id = raw_row["doc_id"]
        sha256_val = raw_row["sha256"] or None
        html_path_val = raw_row["html_path"] or None
        try:
            byte_count = _parse_optional_int(raw_row["bytes"])
            http_status = _parse_optional_int(raw_row["http_status"])
            elapsed_ms = _parse_optional_int(raw_row["elapsed_ms"])
        except ValueError:
            continue

        if (
            not HEX64_RE.fullmatch(doc_id)
            or byte_count is None
            or byte_count <= 0
            or sha256_val is None
            or not HEX64_RE.fullmatch(sha256_val)
            or html_path_val is None
        ):
            continue

        last_valid[doc_id] = CrawlLogRow(
            doc_id=doc_id,
            source_url=raw_row["source_url"],
            final_url=raw_row["final_url"] or None,
            status=raw_row["status"],
            http_status=http_status,
            fetched_at=raw_row["fetched_at"],
            elapsed_ms=elapsed_ms,
            bytes=byte_count,
            html_path=html_path_val,
            sha256=sha256_val,
            error=raw_row["error"] or None,
        )

    return last_valid


def compute_coverage(
    manifest_doc_ids: set[str], log_path: Path, output_dir: Path
) -> tuple[int, int, float]:
    """Calcula (fichas_validas_unicas, total_unicas, cobertura) verificando disco."""
    total_unique = len(manifest_doc_ids)
    if total_unique == 0:
        raise ValueError("Cobertura indefinida: el manifiesto no contiene URLs (0/0).")

    last_valid = load_last_valid_entries(log_path)
    valid_count = 0
    for doc_id in manifest_doc_ids:
        entry = last_valid.get(doc_id)
        if entry is None or entry.bytes is None or entry.sha256 is None:
            continue
        if verify_local_file(output_dir / f"{doc_id}.html", entry.bytes, entry.sha256):
            valid_count += 1

    return valid_count, total_unique, valid_count / total_unique


def _write_html_atomic(target_path: Path, content: bytes) -> None:
    tmp_path = target_path.with_name(f"{target_path.name}.tmp")
    try:
        with tmp_path.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if tmp_path.stat().st_size != len(content):
            raise OSError("El tamaño del archivo temporal no coincide con resp.content.")
        os.replace(tmp_path, target_path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _append_log_row(
    writer: csv.DictWriter[str], handle: io.TextIOBase, row: CrawlLogRow
) -> None:
    writer.writerow(
        {
            "doc_id": row.doc_id,
            "source_url": row.source_url,
            "final_url": "" if row.final_url is None else row.final_url,
            "status": row.status,
            "http_status": "" if row.http_status is None else row.http_status,
            "fetched_at": row.fetched_at,
            "elapsed_ms": "" if row.elapsed_ms is None else row.elapsed_ms,
            "bytes": "" if row.bytes is None else row.bytes,
            "html_path": "" if row.html_path is None else row.html_path,
            "sha256": "" if row.sha256 is None else row.sha256,
            "error": "" if row.error is None else row.error,
        }
    )
    handle.flush()


def download_manifest(
    manifest_path: Path,
    output_dir: Path,
    log_path: Path,
    *,
    config: DownloaderConfig | None = None,
    base_dir: Path | None = None,
    session: requests.Session | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
    now_utc_fn: Callable[[], datetime] = _utc_now,
) -> DownloadSummary:
    """Orquesta validación, reanudación, descargas secuenciales, log 1:N y cobertura."""
    cfg = config if config is not None else DownloaderConfig()
    manifest_rows, manifest_duplicates = load_manifest(manifest_path, cfg.allowed_host)
    manifest_doc_ids = {row.doc_id for row in manifest_rows}

    output_dir.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    last_valid = {} if cfg.force else load_last_valid_entries(log_path)
    owns_session = session is None
    active_session = session if session is not None else requests.Session()

    downloaded_ok = 0
    skipped_valid = 0
    failed_attempts = 0
    failed_docs: set[str] = set()
    stopped_reason: str | None = None
    consecutive_429 = 0
    consecutive_conn_errors = 0
    last_request_end: float | None = None
    last_request_elapsed_ms = 0
    slept_since_last_request = 0.0
    total_attempts = cfg.max_retries + 1

    def record_failure(
        row: ManifestRow,
        final_url: str | None,
        http_status: int | None,
        elapsed_ms: int | None,
        error_text: str,
    ) -> None:
        nonlocal failed_attempts
        failed_row = CrawlLogRow(
            doc_id=row.doc_id,
            source_url=row.source_url,
            final_url=None if final_url is None else _sanitize_url(final_url),
            status="failed",
            http_status=http_status,
            fetched_at=_format_utc(now_utc_fn()),
            elapsed_ms=elapsed_ms,
            bytes=None,
            html_path=None,
            sha256=None,
            error=_sanitize_error(error_text, cfg.max_error_length),
        )
        _append_log_row(writer, log_file, failed_row)
        failed_attempts += 1
        failed_docs.add(row.doc_id)

    def perform_get(url: str) -> tuple[object, int]:
        nonlocal last_request_end, last_request_elapsed_ms, slept_since_last_request
        if last_request_end is not None:
            elapsed_since_last = (
                monotonic_fn() - last_request_end
            ) + slept_since_last_request
            remaining = cfg.min_delay_s - elapsed_since_last
            if remaining > 0.0:
                sleep_fn(remaining)
                slept_since_last_request += remaining

        req_start = monotonic_fn()
        try:
            resp = active_session.get(
                url,
                headers={"User-Agent": cfg.user_agent},
                timeout=(cfg.connect_timeout_s, cfg.read_timeout_s),
                allow_redirects=False,
            )
        except Exception:
            req_end = monotonic_fn()
            last_request_elapsed_ms = max(0, int(round((req_end - req_start) * 1000)))
            last_request_end = req_end
            slept_since_last_request = 0.0
            raise
        req_end = monotonic_fn()
        elapsed_ms = max(0, int(round((req_end - req_start) * 1000)))
        last_request_elapsed_ms = elapsed_ms
        last_request_end = req_end
        slept_since_last_request = 0.0
        return resp, elapsed_ms

    try:
        log_exists = log_path.is_file() and log_path.stat().st_size > 0
        with log_path.open("a", encoding="utf-8", newline="") as log_file:
            writer = csv.DictWriter(
                log_file, fieldnames=CRAWL_LOG_COLUMNS, lineterminator="\r\n"
            )
            if not log_exists:
                writer.writeheader()
                log_file.flush()

            for row in manifest_rows:
                if stopped_reason is not None:
                    break

                target_path = output_dir / f"{row.doc_id}.html"
                html_path_str = _format_html_path(target_path, output_dir, base_dir)

                if not cfg.force:
                    prev = last_valid.get(row.doc_id)
                    if (
                        prev is not None
                        and prev.bytes is not None
                        and prev.sha256 is not None
                        and verify_local_file(target_path, prev.bytes, prev.sha256)
                    ):
                        skipped_row = CrawlLogRow(
                            doc_id=row.doc_id,
                            source_url=row.source_url,
                            final_url=None,
                            status="skipped",
                            http_status=None,
                            fetched_at=_format_utc(now_utc_fn()),
                            elapsed_ms=None,
                            bytes=prev.bytes,
                            html_path=html_path_str,
                            sha256=prev.sha256,
                            error=None,
                        )
                        _append_log_row(writer, log_file, skipped_row)
                        skipped_valid += 1
                        continue

                for attempt_idx in range(total_attempts):
                    attempt_num = attempt_idx + 1
                    current_url = row.source_url
                    visited_in_chain: set[str] = {current_url}
                    redirects_followed = 0
                    resp = None
                    elapsed_ms = 0
                    redirect_failed = False

                    try:
                        while True:
                            resp, elapsed_ms = perform_get(current_url)
                            status_code = int(resp.status_code)
                            if status_code == 429:
                                consecutive_429 += 1
                            else:
                                consecutive_429 = 0
                            consecutive_conn_errors = 0

                            if status_code not in REDIRECT_STATUS_CODES:
                                break

                            location = resp.headers.get("Location")
                            if not location or not location.strip():
                                record_failure(
                                    row,
                                    final_url=current_url,
                                    http_status=status_code,
                                    elapsed_ms=elapsed_ms,
                                    error_text=f"Redirección HTTP {status_code} sin encabezado Location",
                                )
                                redirect_failed = True
                                break

                            raw_location = location.strip()
                            try:
                                next_url = urljoin(current_url, raw_location)
                            except ValueError as exc:
                                record_failure(
                                    row,
                                    final_url=None,
                                    http_status=status_code,
                                    elapsed_ms=elapsed_ms,
                                    error_text=(
                                        f"Redirección HTTP {status_code} con Location "
                                        f"inválido: {raw_location} ({exc})"
                                    ),
                                )
                                redirect_failed = True
                                break

                            if not is_allowed_url(next_url, cfg.allowed_host):
                                record_failure(
                                    row,
                                    final_url=next_url,
                                    http_status=status_code,
                                    elapsed_ms=elapsed_ms,
                                    error_text=f"Redirección fuera de dominio o inválida: {next_url}",
                                )
                                redirect_failed = True
                                break

                            if next_url in visited_in_chain:
                                record_failure(
                                    row,
                                    final_url=next_url,
                                    http_status=status_code,
                                    elapsed_ms=elapsed_ms,
                                    error_text=f"Ciclo de redirección detectado hacia: {next_url}",
                                )
                                redirect_failed = True
                                break

                            if redirects_followed >= cfg.max_redirects:
                                record_failure(
                                    row,
                                    final_url=next_url,
                                    http_status=status_code,
                                    elapsed_ms=elapsed_ms,
                                    error_text=(
                                        f"Límite de {cfg.max_redirects} redirecciones "
                                        f"excedido hacia: {next_url}"
                                    ),
                                )
                                redirect_failed = True
                                break

                            visited_in_chain.add(next_url)
                            redirects_followed += 1
                            current_url = next_url
                    except requests.ConnectTimeout as exc:
                        elapsed_ms = last_request_elapsed_ms
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"Timeout de conexión tras {cfg.connect_timeout_s:g} s "
                                f"(intento {attempt_num}/{total_attempts}): {exc}"
                            ),
                        )
                        if attempt_idx < cfg.max_retries:
                            wait_s = max(
                                cfg.min_delay_s, cfg.backoff_base_s * (2**attempt_idx)
                            )
                            sleep_fn(wait_s)
                            slept_since_last_request += wait_s
                        continue
                    except requests.ReadTimeout as exc:
                        elapsed_ms = last_request_elapsed_ms
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"Timeout de lectura tras {cfg.read_timeout_s:g} s "
                                f"(intento {attempt_num}/{total_attempts}): {exc}"
                            ),
                        )
                        if attempt_idx < cfg.max_retries:
                            wait_s = max(
                                cfg.min_delay_s, cfg.backoff_base_s * (2**attempt_idx)
                            )
                            sleep_fn(wait_s)
                            slept_since_last_request += wait_s
                        continue
                    except requests.Timeout as exc:
                        elapsed_ms = last_request_elapsed_ms
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"Timeout HTTP (intento {attempt_num}/{total_attempts}): {exc}"
                            ),
                        )
                        if attempt_idx < cfg.max_retries:
                            wait_s = max(
                                cfg.min_delay_s, cfg.backoff_base_s * (2**attempt_idx)
                            )
                            sleep_fn(wait_s)
                            slept_since_last_request += wait_s
                        continue
                    except requests.ConnectionError as exc:
                        elapsed_ms = last_request_elapsed_ms
                        consecutive_conn_errors += 1
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"Error de conexión (intento {attempt_num}/{total_attempts}): {exc}"
                            ),
                        )
                        if consecutive_conn_errors >= cfg.max_consecutive_conn_errors:
                            stopped_reason = "consecutive_connection_errors"
                            break
                        if attempt_idx < cfg.max_retries:
                            wait_s = max(
                                cfg.min_delay_s, cfg.backoff_base_s * (2**attempt_idx)
                            )
                            sleep_fn(wait_s)
                            slept_since_last_request += wait_s
                        continue
                    except requests.RequestException as exc:
                        elapsed_ms = last_request_elapsed_ms
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=f"Error de solicitud HTTP: {exc}",
                        )
                        break
                    except ValueError as exc:
                        elapsed_ms = last_request_elapsed_ms
                        consecutive_429 = 0
                        consecutive_conn_errors = 0
                        record_failure(
                            row,
                            final_url=None,
                            http_status=None,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"URL o Location inválido durante la solicitud HTTP: {exc}"
                            ),
                        )
                        break

                    if redirect_failed:
                        consecutive_429 = 0
                        consecutive_conn_errors = 0
                        break

                    assert resp is not None
                    status_code = int(resp.status_code)
                    final_url = str(resp.url) if getattr(resp, "url", None) else current_url
                    reason = (getattr(resp, "reason", None) or "").strip()

                    if status_code == 200:
                        if not is_allowed_url(final_url, cfg.allowed_host):
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text=f"Redirección fuera de dominio o inválida: {final_url}",
                            )
                            break

                        content_type = resp.headers.get("Content-Type")
                        if not is_html_content_type(content_type):
                            label = content_type if content_type else "ausente"
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text=f"Content-Type no válido: {label}",
                            )
                            break

                        content = resp.content
                        if not content:
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text="Respuesta HTML vacía (0 bytes)",
                            )
                            break

                        try:
                            _write_html_atomic(target_path, content)
                        except OSError as exc:
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text=f"Error de escritura en disco: {exc}",
                            )
                            stopped_reason = "write_error"
                            break

                        digest = hashlib.sha256(content).hexdigest()
                        ok_row = CrawlLogRow(
                            doc_id=row.doc_id,
                            source_url=row.source_url,
                            final_url=_sanitize_url(final_url),
                            status="ok",
                            http_status=status_code,
                            fetched_at=_format_utc(now_utc_fn()),
                            elapsed_ms=elapsed_ms,
                            bytes=len(content),
                            html_path=html_path_str,
                            sha256=digest,
                            error=None,
                        )
                        _append_log_row(writer, log_file, ok_row)
                        downloaded_ok += 1
                        failed_docs.discard(row.doc_id)
                        break

                    if status_code == 404:
                        label = f"HTTP 404 {reason}".strip() if reason else "HTTP 404 Not Found"
                        record_failure(
                            row,
                            final_url=final_url,
                            http_status=status_code,
                            elapsed_ms=elapsed_ms,
                            error_text=label,
                        )
                        break

                    if status_code in RETRYABLE_STATUS_CODES:
                        retry_after_s = parse_retry_after(
                            resp.headers.get("Retry-After"), now_utc_fn()
                        )
                        base_label = f"HTTP {status_code} {reason}".strip()
                        if (
                            status_code == 429
                            and consecutive_429 >= cfg.max_consecutive_429
                        ):
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text=(
                                    f"{base_label} (intento {attempt_num}/{total_attempts}; "
                                    f"límite de {cfg.max_consecutive_429} respuestas 429 consecutivas)"
                                ),
                            )
                            stopped_reason = "consecutive_429"
                            break

                        if (
                            retry_after_s is not None
                            and retry_after_s > cfg.max_retry_after_s
                        ):
                            record_failure(
                                row,
                                final_url=final_url,
                                http_status=status_code,
                                elapsed_ms=elapsed_ms,
                                error_text=(
                                    f"{base_label} (intento {attempt_num}/{total_attempts}; "
                                    f"Retry-After={retry_after_s:g} s supera {cfg.max_retry_after_s:g} s)"
                                ),
                            )
                            stopped_reason = "retry_after_exceeded"
                            break

                        ra_note = (
                            f"; Retry-After: {retry_after_s:g} s"
                            if retry_after_s is not None
                            else ""
                        )
                        record_failure(
                            row,
                            final_url=final_url,
                            http_status=status_code,
                            elapsed_ms=elapsed_ms,
                            error_text=(
                                f"{base_label} (intento {attempt_num}/{total_attempts}{ra_note})"
                            ),
                        )
                        if attempt_idx < cfg.max_retries:
                            backoff_s = cfg.backoff_base_s * (2**attempt_idx)
                            wait_s = max(
                                cfg.min_delay_s,
                                backoff_s,
                                retry_after_s if retry_after_s is not None else 0.0,
                            )
                            sleep_fn(wait_s)
                            slept_since_last_request += wait_s
                        continue

                    label = f"HTTP {status_code} {reason}".strip()
                    record_failure(
                        row,
                        final_url=final_url,
                        http_status=status_code,
                        elapsed_ms=elapsed_ms,
                        error_text=label,
                    )
                    break
    finally:
        if owns_session:
            active_session.close()

    valid_docs_total, total_unique_urls, coverage = compute_coverage(
        manifest_doc_ids, log_path, output_dir
    )
    return DownloadSummary(
        total_unique_urls=total_unique_urls,
        manifest_duplicates=manifest_duplicates,
        downloaded_ok=downloaded_ok,
        skipped_valid=skipped_valid,
        failed_attempts=failed_attempts,
        failed_unique_docs=len(failed_docs),
        valid_docs_total=valid_docs_total,
        coverage=coverage,
        stopped_reason=stopped_reason,
        exit_code=1 if stopped_reason is not None else 0,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="M2 · Descarga secuencial y reanudable de fichas HTML desde urls.csv."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/processed/urls.csv"),
        help="Ruta al manifiesto de M1 (por defecto: data/processed/urls.csv).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/raw/books"),
        help="Directorio destino para los HTML (por defecto: data/raw/books).",
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=Path("data/processed/crawl_log.csv"),
        help="Ruta del registro CSV (por defecto: data/processed/crawl_log.csv).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Fuerza la redescarga ignorando entradas válidas previas.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    config = DownloaderConfig(force=args.force)
    try:
        summary = download_manifest(
            manifest_path=args.manifest,
            output_dir=args.output_dir,
            log_path=args.log,
            config=config,
        )
    except ValueError as exc:
        print(f"Error de entrada: {exc}", file=sys.stderr)
        return 2

    print(
        f"URLs únicas: {summary.total_unique_urls} "
        f"(duplicados descartados: {summary.manifest_duplicates}) | "
        f"Descargadas ok: {summary.downloaded_ok} | "
        f"Omitidas (skipped): {summary.skipped_valid} | "
        f"Intentos fallidos: {summary.failed_attempts} | "
        f"Docs fallidos en esta ejecución: {summary.failed_unique_docs} | "
        f"Cobertura: {summary.valid_docs_total}/{summary.total_unique_urls} "
        f"({summary.coverage * 100:.2f}%)"
    )
    if summary.stopped_reason is not None:
        print(f"Ejecución detenida: {summary.stopped_reason}", file=sys.stderr)
    return summary.exit_code


if __name__ == "__main__":
    raise SystemExit(main())