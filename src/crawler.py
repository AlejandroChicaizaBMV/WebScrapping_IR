"""M1. Descubrimiento de fichas de Books to Scrape."""

import hashlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup


ALLOWED_HOST = "books.toscrape.com"
USER_AGENT = "WebScrapping_IR-academic/1.0"
TIMEOUT = (5, 15)
BACKOFF = (2, 4, 8)
MAX_REDIRECTS = 5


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
        if discovered_at.utcoffset() is None:
            raise ValueError("La fecha de descubrimiento requiere zona horaria")
        timestamp = discovered_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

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


def next_catalogue_url(page: BeautifulSoup, catalogue_url: str) -> str | None:
    """Devuelve la página siguiente o None solo si se confirma el final."""
    current = page.select_one("li.current")
    label = current.get_text(" ", strip=True) if current else ""
    match = re.fullmatch(r"Page\s+(\d+)\s+of\s+(\d+)", label)
    if not match:
        raise ValueError("Falta el indicador de paginación o cambió su formato")
    number, total = map(int, match.groups())
    if not 1 <= number <= total:
        raise ValueError("Numeración de página contradictoria")

    following = page.select_one("li.next")
    if following is None:
        if number == total:
            return None
        raise ValueError("Fin prematuro del catálogo")
    if number == total:
        raise ValueError("La última página contiene un enlace siguiente")

    anchor = following.select_one("a")
    url = normalize_url(catalogue_url, anchor.get("href") if anchor else None)
    if url is None:
        raise ValueError("Enlace de paginación inválido")
    if not is_catalogue_url(url):
        raise ValueError("Paginación fuera del catálogo")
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

    def _check_limits(self, status: int, retry_after: float) -> None:
        """Evalúa los límites globales antes de esperar o volver a solicitar."""
        self.connection_errors = 0
        self.consecutive_429 = self.consecutive_429 + 1 if status == 429 else 0
        if retry_after > 60:
            raise FetchError("Retry-After superior a 60 segundos")
        if self.consecutive_429 >= 3:
            raise FetchError("Tres respuestas HTTP 429 consecutivas")

    def fetch(self, url: str) -> CataloguePage:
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
                    retry_after = retry_after_seconds(response.headers.get("Retry-After"), self.now())
                    self._check_limits(status, retry_after)

                    if status in {301, 302, 303, 307, 308}:
                        target = normalize_url(url, response.headers.get("Location"))
                        if not target or not is_catalogue_url(target):
                            raise FetchError("Redirección inválida o fuera del catálogo")
                        if target in redirects:
                            raise FetchError("Ciclo de redirecciones")
                        if len(redirects) > MAX_REDIRECTS:
                            raise FetchError("Límite de redirecciones excedido")
                        redirects.add(target)
                        url = target
                        delay = retry_after
                        continue

                    if status == 200:
                        page = parse_catalogue(response)
                        for error in self.errors[first_error:]:
                            error["recovered"] = True
                        return page

                    reason = f"HTTP {status}"
                    fatal = status not in {429, 500, 503}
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
                reason = str(exc)
                fatal = True

            self.errors.append({
                "url": url, "reason": reason, "http_status": status, "recovered": False,
            })
            if fatal or retries == len(BACKOFF):
                self._stopped = True
                raise FetchError(reason)
            delay = max(BACKOFF[retries], retry_after)
            retries += 1
