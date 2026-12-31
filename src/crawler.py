"""M1. Descubrimiento de fichas de Books to Scrape."""

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup


ALLOWED_HOST = "books.toscrape.com"
HOME_URL = f"https://{ALLOWED_HOST}/"
USER_AGENT = "WebScrapping_IR-academic/1.0"
TIMEOUT = (5, 15)
BACKOFF = (2, 4, 8)
MAX_REDIRECTS = 5
MANIFEST_FIELDS = ("doc_id", "source_url", "catalogue_url", "discovered_at")


def utc_timestamp(value: datetime) -> str:
    """Usa el mismo formato UTC para el manifiesto y el resumen."""
    if value.utcoffset() is None:
        raise ValueError("La fecha requiere zona horaria")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_url(base_url: str, href: str | None) -> str | None:
    """Resuelve un enlace respecto a su página. Devuelve None si es inválido."""
    href = (href or "").strip()
    if not href or href.startswith("#"):
        return None

    try:
        # urljoin puede interpretar «https://» sin host como la página actual.
        link = urlsplit(href)
        if (link.scheme in {"http", "https"} or href.startswith("//")) and not link.netloc:
            return None

        parts = urlsplit(urljoin(base_url, href))
        if parts.scheme in {"http", "https"}:
            if not parts.hostname or any(c.isspace() for c in parts.netloc):
                return None
            # Leer port también verifica que el puerto sea numérico y esté en rango.
            _ = parts.port
    except ValueError:
        return None

    # El fragmento identifica una sección dentro de la misma página.
    # La ruta y los parámetros, en cambio, pueden identificar recursos distintos.
    return parts._replace(netloc=parts.netloc.lower(), fragment="").geturl()


def is_book_url(url: str) -> bool:
    """Comprueba si una URL normalizada corresponde a una ficha individual."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or parts.netloc != ALLOWED_HOST:
        return False

    # La ficha observada tiene un único directorio entre catalogue e index.html.
    # No se presupone que los identificadores de los libros sean consecutivos.
    return re.fullmatch(r"/catalogue/(?!category/)[^/\s]+/index\.html", parts.path) is not None


def document_id(source_url: str) -> str:
    """Genera el identificador estable de una URL de ficha ya normalizada."""
    return hashlib.sha256(source_url.encode("utf-8")).hexdigest()


@dataclass
class Catalogue:
    """Resultados acumulados en una ejecución, en orden de descubrimiento."""

    rows: dict[str, dict[str, str]] = field(default_factory=dict)
    raw_urls: int = 0
    duplicates_discarded: int = 0
    invalid_links: int = 0
    out_of_scope: int = 0
    errors: list[dict] = field(default_factory=list)

    def collect_books(
        self, page: BeautifulSoup, catalogue_url: str, discovered_at: datetime
    ) -> None:
        """Clasifica cada tarjeta y conserva únicamente la primera aparición."""
        cards = page.select("article.product_pod")
        if not cards:
            raise ValueError("No se encontraron tarjetas de libros")
        timestamp = utc_timestamp(discovered_at)

        for position, card in enumerate(cards, start=1):
            self.raw_urls += 1
            anchor = card.select_one("h3 a")
            href = anchor.get("href") if anchor else None
            url = normalize_url(catalogue_url, href)
            if url is None:
                self.invalid_links += 1
                self.errors.append({
                    "url": catalogue_url,
                    "reason": f"Tarjeta {position} sin enlace válido",
                    "recovered": False,
                })
            elif not is_book_url(url):
                self.out_of_scope += 1
            elif url in self.rows:
                self.duplicates_discarded += 1
            else:
                self.rows[url] = {
                    "doc_id": document_id(url),
                    "source_url": url,
                    "catalogue_url": catalogue_url,
                    "discovered_at": timestamp,
                }


def page_position(page: BeautifulSoup) -> tuple[int, int]:
    """Lee el indicador del sitio sin deducir números de los enlaces."""
    current = page.select_one("li.current")
    label = current.get_text(" ", strip=True) if current else ""
    match = re.fullmatch(r"Page\s+(\d+)\s+of\s+(\d+)", label)
    if not match:
        raise ValueError("Falta el indicador de paginación o cambió su formato")
    number, total = map(int, match.groups())
    if not 1 <= number <= total:
        raise ValueError("Numeración de página contradictoria")
    return number, total


class PaginationCycle(ValueError):
    """La paginación conduce a una página que ya se procesó."""


def next_catalogue_url(
    page: BeautifulSoup,
    catalogue_url: str,
    *,
    visited: set[str] | None = None,
    position: tuple[int, int] | None = None,
) -> str | None:
    """Devuelve la página siguiente o None solo si se confirma el final."""
    number, total = position or page_position(page)

    following = page.select_one("li.next")
    if following is None:
        if number == total:
            return None
        raise ValueError("Fin prematuro del catálogo")
    anchor = following.select_one("a")
    url = normalize_url(catalogue_url, anchor.get("href") if anchor else None)
    if url is None:
        raise ValueError("Enlace de paginación inválido")
    if not is_catalogue_url(url):
        raise ValueError("Paginación fuera del catálogo")
    if visited is not None and url in visited:
        raise PaginationCycle(f"Ciclo de paginación hacia {url}")
    if number == total:
        raise ValueError("La última página contiene un enlace siguiente")
    return url


def is_catalogue_url(url: str) -> bool:
    """Solo la portada y la paginación del catálogo pueden recibir GET de M1."""
    parts = urlsplit(url)
    return (
        parts.scheme in {"http", "https"}
        and parts.netloc == ALLOWED_HOST
        and re.fullmatch(r"/|/catalogue/(?:page-\d+|index)\.html", parts.path) is not None
    )


def retry_after_seconds(value: str | None, now: datetime) -> float:
    """Convierte Retry-After en segundos. Sin un valor válido rige la espera local."""
    if not value:
        return 0
    value = value.strip()
    if re.fullmatch(r"[0-9]+", value):
        return float(value)
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        return max(0, (deadline - now).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0


class FetchError(Exception):
    """La página requerida no pudo obtenerse. El recorrido debe quedar parcial."""


class RedirectCycle(FetchError):
    """Se evitó volver a solicitar una URL por redirección."""


@dataclass(frozen=True)
class CataloguePage:
    url: str
    content: bytes
    soup: BeautifulSoup


def parse_catalogue(response: requests.Response) -> CataloguePage:
    """Valida el HTML antes de entregarlo al extractor o al almacenamiento."""
    mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if mime not in {"text/html", "application/xhtml+xml"}:
        raise FetchError("Contenido no HTML")
    content = response.content
    if not content.strip():
        raise FetchError("Respuesta HTML vacía")
    soup = BeautifulSoup(content, "html.parser")
    if soup.select_one("article.product_pod") is None:
        raise FetchError("El HTML recibido no contiene tarjetas de catálogo")
    return CataloguePage(response.url, content, soup)


class CatalogueClient:
    """Una instancia por recorrido. La sesión pertenece a quien crea el cliente."""

    def __init__(
        self,
        session: requests.Session,
        *,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ):
        self.session = session
        self.sleep = sleep
        self.now = now
        self.errors: list[dict] = []
        self.consecutive_429 = 0
        self.connection_errors = 0
        self._sent_request = False
        self._stopped = False

    def _request(self, url: str, delay: float) -> requests.Response:
        """Centraliza la pausa entre páginas, reintentos y redirecciones."""
        if self._sent_request:
            self.sleep(max(1, delay))
        self._sent_request = True
        return self.session.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
            allow_redirects=False,
            stream=True,
        )

    def _check_limits(self, status: int) -> None:
        """Actualiza los contadores con cada respuesta, incluidas las redirecciones."""
        self.connection_errors = 0
        self.consecutive_429 = self.consecutive_429 + 1 if status == 429 else 0
        if self.consecutive_429 >= 3:
            raise FetchError("Tres respuestas HTTP 429 consecutivas")

    def _retry_delay(self, response: requests.Response) -> float:
        """Limita la espera de reintentos y redirecciones permitidas."""
        delay = retry_after_seconds(response.headers.get("Retry-After"), self.now())
        if delay > 60:
            raise FetchError("Retry-After superior a 60 segundos")
        return delay

    def fetch(self, url: str, *, visited: set[str] | None = None) -> CataloguePage:
        """Obtiene una página o registra el fallo y detiene la adquisición."""
        if self._stopped:
            raise FetchError("Adquisición detenida tras un fallo anterior")
        normalized = normalize_url("", url)
        if not normalized or not is_catalogue_url(normalized):
            self._stopped = True
            reason = "URL inicial fuera del catálogo"
            self.errors.append({"url": url, "reason": reason, "http_status": None, "recovered": False})
            raise FetchError(reason)
        url = normalized

        first_error = len(self.errors)
        redirects = {url}
        retries = 0
        delay = 0
        while True:
            status = None
            retry_after = 0
            fatal = False
            try:
                with self._request(url, delay) as response:
                    status = response.status_code
                    self._check_limits(status)

                    if status in {301, 302, 303, 307, 308}:
                        target = normalize_url(url, response.headers.get("Location"))
                        if not target or not is_catalogue_url(target):
                            raise FetchError("Redirección inválida o fuera del catálogo")
                        if target in redirects or (visited is not None and target in visited):
                            raise RedirectCycle("Ciclo de redirecciones")
                        if len(redirects) > MAX_REDIRECTS:
                            raise FetchError("Límite de redirecciones excedido")
                        delay = self._retry_delay(response)
                        redirects.add(target)
                        if visited is not None:
                            visited.add(target)
                        url = target
                        continue

                    if status == 200:
                        page = parse_catalogue(response)
                        for error in self.errors[first_error:]:
                            error["recovered"] = True
                        return page

                    reason = f"HTTP {status}"
                    fatal = status not in {429, 500, 503}
                    if not fatal:
                        retry_after = self._retry_delay(response)
            except requests.Timeout as exc:
                # ConnectTimeout también hereda de ConnectionError.
                reason = type(exc).__name__
            except requests.ConnectionError as exc:
                self.connection_errors += 1
                reason = type(exc).__name__
                if self.connection_errors >= 5:
                    reason = "Cinco errores de conexión consecutivos"
                    fatal = True
            except requests.exceptions.ChunkedEncodingError:
                reason = "Transferencia HTML interrumpida"
            except requests.RequestException as exc:
                reason = type(exc).__name__
                fatal = True
            except FetchError as exc:
                self.errors.append({
                    "url": url, "reason": str(exc), "http_status": status, "recovered": False,
                })
                self._stopped = True
                raise

            self.errors.append({
                "url": url, "reason": reason, "http_status": status, "recovered": False,
            })
            if fatal or retries == len(BACKOFF):
                self._stopped = True
                raise FetchError(reason)
            delay = max(BACKOFF[retries], retry_after)
            retries += 1


@dataclass
class CrawlResult:
    """Resultado en memoria. Los HTML mantienen el orden de visita."""

    started_at: datetime
    finished_at: datetime | None = None
    status: str = "partial"
    catalogue: Catalogue = field(default_factory=Catalogue)
    pages: dict[str, bytes] = field(default_factory=dict)
    pages_visited: int = 0
    pages_failed: int = 0
    cycles_avoided: int = 0
    interrupted: bool = False

    @property
    def unique_urls(self) -> int:
        return len(self.catalogue.rows)

    @property
    def count_note(self) -> str | None:
        """El recuento anunciado es una referencia, no una condición de parada."""
        if self.unique_urls == 1000:
            return None
        return (
            f"Se identificaron {self.unique_urls} fichas únicas frente a las 1000 anunciadas. "
            f"Páginas obtenidas: {len(self.pages)}. Duplicados: {self.catalogue.duplicates_discarded}. "
            f"Enlaces inválidos: {self.catalogue.invalid_links}. "
            f"Fuera del alcance: {self.catalogue.out_of_scope}. Estado del recorrido: {self.status}."
        )


def crawl_catalogue(
    client: CatalogueClient, *, progress: Callable[[int, int, int], None] | None = None
) -> CrawlResult:
    """Recorre los enlaces reales desde la portada sin solicitar las fichas."""
    result = CrawlResult(started_at=client.now())
    catalogue = result.catalogue
    pending = deque([HOME_URL])
    visited: set[str] = set()
    expected_total = None

    while pending:
        url = pending.popleft()
        visited.add(url)
        result.pages_visited += 1

        # Los saltos HTTP y los reintentos pertenecen a una sola visita lógica.
        first_error = len(client.errors)
        try:
            page = client.fetch(url, visited=visited)
        except KeyboardInterrupt:
            # La espera entre peticiones también ocurre dentro de fetch.
            result.interrupted = True
            result.pages_failed += 1
            catalogue.errors.append({
                "url": url, "reason": "Recorrido interrumpido con Ctrl+C", "recovered": False,
            })
            break
        except FetchError as exc:
            result.pages_failed += 1
            if isinstance(exc, RedirectCycle):
                result.cycles_avoided += 1
            if len(client.errors) == first_error:
                catalogue.errors.append({"url": url, "reason": str(exc), "recovered": False})
            break
        finally:
            catalogue.errors.extend(client.errors[first_error:])

        # Conservar las fichas obtenidas aunque falle el enlace a la próxima página.
        visited.add(page.url)
        result.pages[page.url] = page.content
        catalogue.collect_books(page.soup, page.url, client.now())
        try:
            number, total = page_position(page.soup)
            if expected_total is None:
                expected_total = total
            if number != result.pages_visited or total != expected_total:
                raise ValueError(
                    f"Paginación inconsistente: se esperaba {result.pages_visited} de "
                    f"{expected_total} y se recibió {number} de {total}"
                )
            following = next_catalogue_url(
                page.soup, page.url, visited=visited, position=(number, total)
            )
        except ValueError as exc:
            if isinstance(exc, PaginationCycle):
                result.cycles_avoided += 1
            catalogue.errors.append({"url": page.url, "reason": str(exc), "recovered": False})
            break

        if progress is not None:
            progress(number, total, result.unique_urls)
        if following is None:
            result.status = "complete"
            break
        if following not in pending:
            pending.append(following)

    classified = (
        result.unique_urls + catalogue.duplicates_discarded
        + catalogue.invalid_links + catalogue.out_of_scope
    )
    if classified != catalogue.raw_urls:
        raise RuntimeError("Los contadores de tarjetas no coinciden")
    result.finished_at = client.now()
    return result


@contextmanager
def atomic_output(destination: Path) -> Iterator[Path]:
    """Sustituye el destino solo si la escritura y la validación terminan bien."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=destination.parent, prefix=destination.name + ".", suffix=".tmp", delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        # En Windows hay que cerrar el archivo antes de renombrarlo.
        yield temporary
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def validate_manifest(path: Path, catalogue: Catalogue) -> None:
    """Contrasta el CSV cerrado con el registro de primeras apariciones."""
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != list(MANIFEST_FIELDS):
            raise ValueError("Cabecera del manifiesto incorrecta")
        seen_ids = set()
        for url, expected in catalogue.rows.items():
            row = next(reader, None)
            if row != expected or row["source_url"] != url or not all(row.values()):
                raise ValueError(f"Fila ausente o incorrecta para {url}")
            if not is_book_url(url) or not is_catalogue_url(row["catalogue_url"]):
                raise ValueError(f"Dirección fuera del alcance para {url}")
            datetime.strptime(row["discovered_at"], "%Y-%m-%dT%H:%M:%SZ")
            if row["doc_id"] != document_id(url) or row["doc_id"] in seen_ids:
                raise ValueError(f"Identificador incorrecto o repetido para {url}")
            seen_ids.add(row["doc_id"])
        if next(reader, None) is not None:
            raise ValueError("El manifiesto contiene filas adicionales")


def write_manifest(destination: Path, catalogue: Catalogue) -> None:
    """Publica las cuatro columnas acordadas con M2 en orden de descubrimiento."""
    with atomic_output(destination) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(catalogue.rows.values())
        validate_manifest(temporary, catalogue)


def write_summary(destination: Path, summary: dict) -> None:
    """Si falta el resumen, el llamador debe detener la entrega a M2."""
    try:
        with atomic_output(destination) as temporary:
            text = json.dumps(summary, ensure_ascii=False, indent=2)
            temporary.write_text(text + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"No se pudo guardar {destination}: {exc}", file=sys.stderr)
        raise


def save_crawl_result(result: CrawlResult, root: Path = Path(".")) -> dict:
    """Guarda una ejecución finalizada y devuelve el resumen de lo publicado."""
    if result.finished_at is None:
        raise ValueError("El recorrido todavía no ha terminado")
    processed = root / "data/processed"
    complete = processed / "urls.csv"
    summary_path = processed / "crawl_summary.json"
    catalogue = result.catalogue
    summary = {
        "status": "partial",
        "started_at": utc_timestamp(result.started_at),
        "finished_at": utc_timestamp(result.finished_at),
        "output_manifest": None,
        "previous_complete_preserved": False,
        "pages_visited": result.pages_visited,
        "pages_failed": result.pages_failed,
        "raw_urls": catalogue.raw_urls,
        "unique_urls": result.unique_urls,
        "duplicates_discarded": catalogue.duplicates_discarded,
        "invalid_links": catalogue.invalid_links,
        "out_of_scope": catalogue.out_of_scope,
        "cycles_avoided": result.cycles_avoided,
        "errors": catalogue.errors.copy(),
        "catalogue_pages": [],
        "count_note": result.count_note,
    }
    # Si se interrumpe el guardado, un resumen anterior no debe autorizar la entrega.
    write_summary(summary_path, summary)
    status = result.status
    for number, (url, content) in enumerate(result.pages.items(), start=1):
        page = root / "data/raw/catalogue" / f"page-{number:03d}.html"
        try:
            with atomic_output(page) as temporary:
                temporary.write_bytes(content)
        except OSError as exc:
            status = "partial"
            summary["errors"].append({
                "url": url, "reason": f"{page.relative_to(root).as_posix()}: {exc}",
                "recovered": False,
            })
        else:
            summary["catalogue_pages"].append({"file": page.name, "catalogue_url": url})

    manifest = complete if status == "complete" else processed / "urls.partial.csv"
    relative_path = manifest.relative_to(root).as_posix()
    try:
        write_manifest(manifest, catalogue)
    except (OSError, ValueError, csv.Error) as exc:
        summary["errors"].append({
            "url": HOME_URL, "reason": f"{relative_path}: {exc}", "recovered": False,
        })
    else:
        summary["output_manifest"] = relative_path
        summary["status"] = status
    if summary["status"] == "partial":
        summary["previous_complete_preserved"] = complete.is_file()
    write_summary(summary_path, summary)
    return summary


def check_output_dirs(root: Path) -> None:
    """Comprueba la escritura antes de hacer la primera solicitud HTTP."""
    for directory in (root / "data/raw/catalogue", root / "data/processed"):
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=directory, suffix=".tmp") as probe:
            probe.write(b"M1")


def show_progress(number: int, total: int, unique: int) -> None:
    """Informa de las páginas procesadas sin contar de nuevo los reintentos."""
    print(f"Página {number}/{total} | Fichas únicas: {unique}", flush=True)


def main(argv: list[str] | None = None) -> int:
    """Ejecuta M1 y comunica a la terminal si la entrega a M2 está lista."""
    parser = argparse.ArgumentParser(
        prog="python -m src.crawler",
        description="M1: recorre Books to Scrape y guarda el catálogo y el manifiesto.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--check", action="store_true",
        help="Comprueba la escritura en las carpetas de salida sin usar la red.",
    )
    parser.add_argument(
        "--output-root", type=Path, default=Path.cwd(), metavar="RUTA",
        help="Directorio donde se crea data/ (por defecto, el directorio actual).",
    )
    args = parser.parse_args(argv)
    root = args.output_root
    try:
        check_output_dirs(root)
        if args.check:
            print(f"Escritura comprobada en {root / 'data'}. Sin solicitudes HTTP.")
            return 0

        print(f"M1 | Inicio del recorrido de {HOME_URL}", flush=True)
        with requests.Session() as session:
            result = crawl_catalogue(CatalogueClient(session), progress=show_progress)
        summary = save_crawl_result(result, root)
    except KeyboardInterrupt:
        print("Ejecución interrumpida. No entregar a M2.", file=sys.stderr)
        return 130
    except OSError as exc:
        print(f"Error de almacenamiento en {root}: {exc}. No entregar a M2.", file=sys.stderr)
        return 1

    print(
        f"Estado: {summary['status']} | Visitas: {summary['pages_visited']} | "
        f"Fallidas: {summary['pages_failed']} | Fichas únicas: {summary['unique_urls']} | "
        f"Duplicados: {summary['duplicates_discarded']}"
    )
    print(f"Resumen: {root / 'data/processed/crawl_summary.json'}")
    manifest = summary["output_manifest"]
    if manifest:
        print(f"Manifiesto: {root / manifest}")
    if summary["count_note"]:
        print(summary["count_note"])
    if summary["status"] == "complete" and manifest == "data/processed/urls.csv":
        print("Manifiesto listo para M2.")
        return 0

    for error in summary["errors"]:
        if not error["recovered"]:
            print(f"{error['url']}: {error['reason']}", file=sys.stderr)
    if summary["previous_complete_preserved"]:
        print("Se conserva el urls.csv anterior.", file=sys.stderr)
    print("Ejecución incompleta. No entregar a M2.", file=sys.stderr)
    return 130 if result.interrupted else 1


if __name__ == "__main__":
    raise SystemExit(main())
