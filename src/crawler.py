"""M1. Descubrimiento de fichas de Books to Scrape."""

import hashlib
import re
from urllib.parse import urljoin, urlsplit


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
