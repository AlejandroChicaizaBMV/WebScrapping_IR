"""M1. Descubrimiento de fichas de Books to Scrape."""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


ALLOWED_HOST = "books.toscrape.com"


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
    parts = urlsplit(url)
    if (
        parts.scheme not in {"http", "https"}
        or parts.netloc != ALLOWED_HOST
        or not re.fullmatch(r"/|/catalogue/(?:page-\d+|index)\.html", parts.path)
    ):
        raise ValueError("Paginación fuera del catálogo")
    return url
