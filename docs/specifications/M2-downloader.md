# Especificación · M2 Downloader

## 1. Propósito, responsable y revisor

### Propósito

Implementar `src/downloader.py` (módulo **M2**) para leer el manifiesto `data/processed/urls.csv` generado por M1, descargar de forma secuencial, respetuosa y reanudable el HTML original de las fichas individuales de `https://books.toscrape.com/`, almacenar los bytes intactos en `data/raw/books/{doc_id}.html`, registrar cada intento en `data/processed/crawl_log.csv` y reportar la cobertura de adquisición.

La descarga se mantiene estrictamente desacoplada de la extracción (M3/M4), no ejecuta navegador ni JavaScript y no descarga imágenes.

### Metadatos y trazabilidad

| Campo | Valor |
|---|---|
| Módulo | `src/downloader.py` (M2 · Downloader) |
| Responsable (Persona B) | Murillo (`ambrosiafr`) |
| Revisor (Persona A) | Chicaiza (`AlejandroChicaizaBMV`) |
| Issue vinculado | [#6 · M2 · Downloader: especificación e implementación de adquisición HTML](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/issues/6) |
| Base de referencia | `main` en `e626e33` (cierre de la Orden 0, PR #5) |
| Fuente de requisitos | `05_web_scrapping.ipynb` (secciones 4, 7 y 15), `docs/architecture.md`, `docs/data_dictionary.md` |
| Entorno y dependencias | Python 3.11 (`3.11.9` local / `3.11.18` CI), `requests==2.34.2` y librería estándar (`argparse`, `csv`, `dataclasses`, `datetime`, `email.utils`, `hashlib`, `os`, `pathlib`, `re`, `time`, `typing`, `urllib.parse`). No se añaden dependencias a `requirements.txt`. |

### Notas de alineación con el cierre de la Orden 0

Esta especificación recoge también tres precisiones operativas pendientes tras el PR #5 (`e626e33`):

1. **Historial 1:N en errores transitorios:** todo intento fallido (incluidos los intermedios de `HTTP 429`, `500`, `503`, timeouts y errores de conexión) se añade como fila `failed` en `crawl_log.csv` aunque queden reintentos pendientes.
2. **Origen de `bytes` en eventos `skipped`:** en una omisión verificada al reanudar, `bytes` proviene del tamaño leído del archivo válido en disco (no de `len(resp.content)`).
3. **Ejemplo hipotético de `skipped`:** incluido en el apartado 4 junto con `ok` y los escenarios de fallo.

---

## 2. Entradas, salidas, tipos e interfaces con otros módulos

### Entradas

1. **Manifiesto de M1 (`data/processed/urls.csv`):** archivo CSV en UTF-8 sin BOM, separador coma (`,`), formato RFC 4180, con las cuatro columnas obligatorias:

| Columna | Tipo | Validación en M2 |
|---|---|---|
| `doc_id` | `str` | Obligatorio; `^[0-9a-f]{64}$` e igual a `sha256(source_url.encode("utf-8")).hexdigest()`. |
| `source_url` | `str` | Obligatorio; URL absoluta con esquema `http` o `https`, host exacto `books.toscrape.com` (minúsculas) y sin fragmento (`#...`). |
| `catalogue_url` | `str` | Obligatorio; no vacío (conservado como procedencia del manifiesto). |
| `discovered_at` | `str` | Obligatorio; no vacío (formato ISO 8601 UTC con sufijo `Z`). |

2. **Registro previo opcional (`data/processed/crawl_log.csv`):** si existe y `force=False`, se lee para localizar la última descarga válida (`ok` o `skipped`) de cada `doc_id` y decidir si se omite la solicitud de red.
3. **Configuración (`DownloaderConfig`):** parámetros de red, pausas, reintentos y frenos de seguridad descritos más abajo.

### Salidas

1. **HTML originales (`data/raw/books/{doc_id}.html`):** bytes exactos devueltos por el servidor (`resp.content`), guardados en modo binario (`"wb"`), sin recodificar texto ni reformatear HTML. No se guardan archivos vacíos, páginas de error ni respuestas no HTML.
2. **Registro de adquisición (`data/processed/crawl_log.csv`):** archivo CSV UTF-8 sin BOM, separador coma, RFC 4180, en modo *append-only* (historial 1:N). Si no existe o tiene tamaño `0`, se escribe la cabecera. Cada fila se confirma con `flush()` tras escribirse para permitir reanudación tras interrupciones.

| Columna | Tipo Python | Nulable en CSV (`""`) | Regla según `status` |
|---|---|---|---|
| `doc_id` | `str` | No | Presente siempre; pertenece a `urls.csv`. |
| `source_url` | `str` | No | Presente siempre; tomada de `urls.csv`. |
| `final_url` | `str \| None` | Sí | URL final (`resp.url`) cuando hubo respuesta HTTP (incluido `404`, `429`, `5xx`, no HTML, redirección inválida o fallo de E/S tras `200`). Vacía en `skipped`, timeout o error de conexión. |
| `status` | `str` | No | Dominio cerrado: `"ok"`, `"failed"` o `"skipped"`. |
| `http_status` | `int \| None` | Sí | Entero `100`–`599` si hubo respuesta HTTP. Vacío en `skipped`, timeout o error de conexión. |
| `fetched_at` | `str` | No | Fin del intento o de la verificación local en UTC ISO 8601 sin microsegundos (`YYYY-MM-DDTHH:MM:SSZ`). |
| `elapsed_ms` | `int \| None` | Sí | Entero `>= 0` con la duración del intento HTTP mediante reloj monotónico (sin incluir pausas de espera ni `Retry-After`). Vacío en `skipped` o si no se envió solicitud. |
| `bytes` | `int \| None` | Sí | Entero `> 0` coincidente con el archivo en disco. En `ok` equivale a `len(resp.content)`; en `skipped`, al tamaño verificado en disco. Vacío en `failed`. |
| `html_path` | `str \| None` | Sí | Ruta con separador `/` para portabilidad Windows/Linux (`data/raw/books/{doc_id}.html` en ejecución estándar). Presente en `ok` y `skipped`; vacía en `failed`. |
| `sha256` | `str \| None` | Sí | 64 dígitos hexadecimales en minúsculas (`^[0-9a-f]{64}$`) calculados sobre los bytes originales del archivo HTML (distinto de `doc_id`). Presente en `ok` y `skipped`; vacía en `failed`. |
| `error` | `str \| None` | Sí | Vacía en `ok` y `skipped`. Obligatoria y no vacía en `failed`, en una sola línea (saltos reemplazados por espacio, máximo `240` caracteres) y sin secretos, cookies ni encabezados sensibles. |

3. **Resumen de ejecución (`DownloadSummary`):** reporte devuelto por la API Python e impreso por consola al finalizar, con conteos exactos y cobertura:

$$\text{Cobertura} = \frac{\text{fichas válidas adquiridas}}{\text{URLs únicas descubiertas}}$$

* **Denominador:** número de `doc_id` únicos válidos en `urls.csv`. Debe ser mayor que `0`: un manifiesto vacío (solo cabecera, `0` filas) produce una cobertura indefinida (`0/0`) y se rechaza como entrada inválida (`ValueError` / `exit_code=2`), distinguiéndolo de `0` fichas válidas sobre `N > 0` URLs (`0.0` / `0.00 %`), en coherencia con `docs/architecture.md`.
* **Numerador:** número de `doc_id` únicos **pertenecientes a `urls.csv`** cuya última entrada válida (`ok` o `skipped`) en `crawl_log.csv` cuenta con archivo existente en `output_dir/{doc_id}.html` de tamaño `> 0`, tamaño coincidente con `bytes` y huella coincidente con `sha256`. Cada `doc_id` se cuenta como máximo una vez aunque tenga filas `ok`, `skipped` y `failed` previas.

### Tipos e interfaces públicas de `src/downloader.py`

```python
@dataclass(frozen=True)
class DownloaderConfig:
    allowed_host: str = "books.toscrape.com"
    user_agent: str = "WebScrapping_IR-academic/1.0"
    connect_timeout_s: float = 5.0
    read_timeout_s: float = 15.0
    min_delay_s: float = 1.0
    max_retries: int = 3  # reintentos adicionales (máximo 4 intentos totales)
    backoff_base_s: float = 2.0  # esperas: 2 s, 4 s, 8 s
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
    status: str  # "ok" | "failed" | "skipped"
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
```

Funciones públicas principales:

| Firma | Responsabilidad |
|---|---|
| `load_manifest(manifest_path: Path, allowed_host: str = "books.toscrape.com") -> tuple[list[ManifestRow], int]` | Lee y valida `urls.csv` en UTF-8 sin BOM, verifica columnas/formatos/SHA-256 de `doc_id`, rechaza manifiestos vacíos (solo cabecera), conserva la primera aparición de cada `doc_id` y devuelve `(filas_unicas, duplicados_descartados)`. |
| `is_allowed_url(url: str, allowed_host: str = "books.toscrape.com") -> bool` | Valida esquema `http`/`https`, ausencia de fragmento y coincidencia exacta de host en minúsculas. |
| `is_html_content_type(header_value: str \| None) -> bool` | Extrae el tipo MIME (antes de `;`, sin espacios, en minúsculas) y acepta solo `text/html` o `application/xhtml+xml`. |
| `parse_retry_after(header_value: str \| None, now_utc: datetime) -> float \| None` | Interpreta `Retry-After` en segundos enteros (`delay-seconds`) o fecha `HTTP-date` (RFC 9110); devuelve `0.0` si la fecha ya expiró y `None` si falta o es inválido. |
| `verify_local_file(target_path: Path, expected_bytes: int, expected_sha256: str) -> bool` | Comprueba existencia, archivo regular, tamaño `> 0` igual a `expected_bytes` y coincidencia SHA-256 sobre sus bytes en disco. |
| `load_last_valid_entries(log_path: Path) -> dict[str, CrawlLogRow]` | Recorre `crawl_log.csv` (si existe) y devuelve la última fila con `status` en `{"ok", "skipped"}` por `doc_id`. |
| `compute_coverage(manifest_doc_ids: set[str], log_path: Path, output_dir: Path) -> tuple[int, int, float]` | Calcula `(validos_unicos, total_unicos, cobertura)` verificando integridad física en `output_dir`; lanza `ValueError` si `manifest_doc_ids` está vacío (cobertura indefinida). |
| `download_manifest(manifest_path: Path, output_dir: Path, log_path: Path, *, config: DownloaderConfig \| None = None, base_dir: Path \| None = None, session: requests.Session \| None = None, sleep_fn: Callable[[float], None] = time.sleep, monotonic_fn: Callable[[], float] = time.monotonic, now_utc_fn: Callable[[], datetime] = ...) -> DownloadSummary` | Orquesta validación, reanudación, descargas secuenciales, escritura atómica, log 1:N, frenos de seguridad y reporte final. |
| `main(argv: list[str] \| None = None) -> int` | Punto de entrada CLI; devuelve el código de salida (`0`, `1` o `2`). |

Regla de `html_path`: si `base_dir` se especifica, se almacena `target_path.relative_to(base_dir).as_posix()`. Si `base_dir` es `None` y `output_dir` es relativo (uso estándar CLI con `data/raw/books`), se almacena `(output_dir / f"{doc_id}.html").as_posix()`. Si `base_dir` es `None` y `output_dir` es absoluto (por ejemplo `tmp_path` en `pytest`), se almacena `target_path.as_posix()`.

### Interfaz de línea de comandos (CLI)

```bash
python -m src.downloader --manifest data/processed/urls.csv --output-dir data/raw/books --log data/processed/crawl_log.csv
```

* `--manifest`: ruta al manifiesto de M1 (por defecto `data/processed/urls.csv`).
* `--output-dir`: directorio destino de los HTML (por defecto `data/raw/books`).
* `--log`: ruta al registro CSV (por defecto `data/processed/crawl_log.csv`).
* `--force`: omite la verificación de `skipped` y fuerza nueva descarga de todas las URLs del manifiesto.

Códigos de salida:
* `0`: se recorrió todo el manifiesto sin activar ningún freno de parada ni fallo de E/S (puede haber fallos individuales registrados, como `HTTP 404` o reintentos agotados).
* `1`: ejecución detenida de forma anticipada por seguridad o error fatal (`Retry-After > 60 s`, `3` `HTTP 429` consecutivos, `5` errores de conexión consecutivos o fallo de escritura en disco).
* `2`: argumentos CLI inválidos o manifiesto inexistente/corrupto (ninguna solicitud de red ejecutada).

### Interfaces con otros módulos

* **M1 (`src/crawler.py`) → M2:** contrato estricto por `data/processed/urls.csv` (4 columnas en UTF-8 sin BOM). M2 no depende de código interno de M1. M2 consume por defecto `data/processed/urls.csv` (manifiesto completo) y nunca lee automáticamente `data/processed/urls.partial.csv` como respaldo.
* **M2 → M3 (`src/classical_scraper.py`) y M4 (`src/llm_scraper.py`):** M3 y M4 deben leer únicamente los `doc_id` presentes en `urls.csv` cuya última entrada válida (`ok` o `skipped`) en `crawl_log.csv` coincida con `data/raw/books/{doc_id}.html` en tamaño y `sha256`.
* **M2 → M6 (`src/corpus.py`):** conserva los HTML originales con su huella para permitir la construcción reproducible del corpus A y auditar la cobertura.

---

## 3. Precondiciones, restricciones y manejo de errores

### Precondiciones

* `data/processed/urls.csv` existe, está codificado en UTF-8 sin BOM y contiene la cabecera con las cuatro columnas exigidas (`doc_id`, `source_url`, `catalogue_url`, `discovered_at`) y al menos una fila de datos.
* La carpeta padre de `output_dir` y de `log_path` tiene permisos de escritura (M2 creará los directorios faltantes con `mkdir(parents=True, exist_ok=True)`).
* Antes de ejecutar M2 contra el catálogo completo remoto, Chicaiza y Murillo coordinarán horario para evitar peticiones simultáneas desde ambos equipos y verificarán previamente `data/processed/crawl_summary.json` (`status == "complete"` y `output_manifest == "data/processed/urls.csv"`), evitando confundir un `urls.csv` antiguo con una última ejecución de M1 en estado `partial`.

### Restricciones operativas y de seguridad

* **Dominio permitido:** únicamente `books.toscrape.com` (coincidencia exacta de host en minúsculas, sin subdominios ajenos ni dominios externos).
* **Secuencialidad y sesión:** un solo hilo, sin paralelismo, reutilizando una única sesión `requests.Session` (cerrada al salir si fue creada por M2) y enviando en cada petición `headers={"User-Agent": "WebScrapping_IR-academic/1.0"}`.
* **Sin descarga de imágenes ni navegador:** solo peticiones `GET` sobre las URLs de fichas listadas en `urls.csv`.
* **Pausa mínima:** antes de cada solicitud HTTP saliente posterior a la primera, garantizar al menos `1.0 s` transcurridos desde el fin de la solicitud anterior (según `monotonic_fn`). No se duerme para filas `skipped`.
* **Timeout separado:** pasar `timeout=(5.0, 15.0)` a `session.get(...)` (5 s de conexión, 15 s entre datos recibidos en lectura; la duración total puede superar 15 s).
* **Validación previa de redirecciones (`allow_redirects=False`):** en cada `GET` se desactivan las redirecciones automáticas para no enviar ninguna solicitud fuera de alcance. Ante un `301`, `302`, `303`, `307` o `308`, se lee `Location`, se resuelve respecto a la URL actual con `urllib.parse.urljoin` y, **antes** de emitir el siguiente salto, se comprueba: (a) `Location` presente y válido, (b) `is_allowed_url(next_url, allowed_host)` (esquema `http`/`https`, sin credenciales ni fragmento y host exacto `books.toscrape.com`), (c) ausencia de ciclos respecto a las URLs ya visitadas en esa cadena y (d) máximo `max_redirects=5` saltos. Cada salto permitido respeta la pausa mínima de `1.0 s`.
* **Orden estricto de validación tras `HTTP`:** comprobar en orden: (1) `http_status == 200`, (2) `is_allowed_url(resp.url, allowed_host)` sobre la URL del salto confirmado, (3) `is_html_content_type(resp.headers.get("Content-Type"))`, (4) `len(resp.content) > 0`, (5) escritura atómica en `{doc_id}.html.tmp`, validación del tamaño escrito y `os.replace()` a `{doc_id}.html`.
* **Integridad y limpieza de temporales:** si ocurre cualquier `OSError` durante escritura, `fsync` o `os.replace`, eliminar `{doc_id}.html.tmp` (`missing_ok=True`), registrar `failed` (sin `bytes`, `html_path` ni `sha256`), y detener la ejecución para evitar perder registros.
* **No eludir bloqueos:** no rotar `User-Agent`, no usar proxies ni reintentar indefinidamente ante señales de limitación.
* **Higiene de pruebas y secretos:** ninguna prueba automatizada (`pytest`) puede hacer solicitudes masivas a Internet; no incluir credenciales, tokens ni encabezados sensibles en `crawl_log.csv`.

### Política de `Retry-After`, espera creciente y contadores de parada

* En reintento `k` (`k = 1, 2, 3`, tras fallar el intento inicial `0`), la espera exponencial base es `backoff_base_s * (2 ** (k - 1))`: **`2 s`**, **`4 s`** y **`8 s`**.
* Si la respuesta incluye `Retry-After`, se parsea con `parse_retry_after`:
  * Si `retry_after_s > 60.0`: **no dormir y no reintentar**; registrar la fila `failed` indicando que `Retry-After` superó `60 s` y detener la ejecución (`stopped_reason="retry_after_exceeded"`, `exit_code=1`).
  * Si `0.0 <= retry_after_s <= 60.0`: esperar `max(min_delay_s, backoff_s, retry_after_s)` antes del siguiente intento.
  * Si `Retry-After` no existe o es inválido: esperar `max(min_delay_s, backoff_s)`.
* **Contador `consecutive_429`:** incrementa en `1` por cada respuesta HTTP `429` recibida (cuentan tanto reintentos de una misma ficha como fichas consecutivas) y se reinicia a `0` al recibir cualquier otro código HTTP. Al alcanzar **`3` respuestas `429` consecutivas**, registrar la fila `failed` de ese intento y detener inmediatamente la ejecución (`stopped_reason="consecutive_429"`, `exit_code=1`) sin agotar reintentos restantes.
* **Contador `consecutive_conn_errors`:** incrementa en `1` por cada `requests.ConnectionError` (excluyendo `ConnectTimeout`, que se captura antes como timeout) y se reinicia a `0` al recibir cualquier respuesta HTTP. Al alcanzar **`5` errores de conexión consecutivos**, registrar la fila `failed` y detener inmediatamente (`stopped_reason="consecutive_connection_errors"`, `exit_code=1`).

### Matriz de manejo de errores

| Escenario | ¿Reintento? | Acción sobre archivo y control | Registro en `crawl_log.csv` |
|---|---|---|---|
| `HTTP 200` + URL válida + HTML + `> 0` bytes + escritura correcta | No | Escribe `.tmp`, verifica tamaño, reemplaza `{doc_id}.html`, calcula `sha256` sobre `resp.content`. Reinicia contadores de fallo. | `status=ok`, `http_status=200`, `final_url`, `elapsed_ms`, `bytes`, `html_path`, `sha256`, `error=""`. |
| `HTTP 404` | No | No guarda archivo. Reinicia contadores `429` y conexión. | `status=failed`, `http_status=404`, `final_url`, `elapsed_ms`, campos de archivo vacíos, `error="HTTP 404 Not Found"`. |
| `HTTP 429` | Sí (hasta 3) | Incrementa `consecutive_429` (reinicia conexión). Si llega a `3` o `Retry-After > 60 s`, detiene la ejecución (`exit_code=1`). Si no, espera `max(1, backoff, retry_after)`. | Una fila `failed` por cada intento con `http_status=429`, `final_url`, `elapsed_ms`, archivos vacíos y detalle en `error`. |
| `HTTP 500` / `HTTP 503` | Sí (hasta 3) | Reinicia `consecutive_429` y conexión. No guarda cuerpo. Respeta `Retry-After` (si supera `60 s`, detiene). | Una fila `failed` por cada intento con `http_status=500`/`503`, `final_url`, `elapsed_ms`, archivos vacíos y detalle en `error`. |
| Otros códigos HTTP (p. ej. `403`, `400`, `502`, `504`) | No | No guarda cuerpo. Reinicia `consecutive_429` y conexión. | Una fila `failed` con `http_status` real, `final_url`, `elapsed_ms`, archivos vacíos y `error`. |
| `ConnectTimeout` (> 5 s) / `ReadTimeout` (> 15 s) | Sí (hasta 3) | Capturado **antes** de `ConnectionError`. No guarda archivo parcial. | Una fila `failed` por intento; `final_url`, `http_status` y archivos vacíos; `elapsed_ms` real; `error` distingue conexión vs. lectura. |
| `requests.ConnectionError` (DNS, socket, TLS) | Sí (hasta 3) | Incrementa `consecutive_conn_errors`. Al llegar a `5`, detiene (`exit_code=1`). | Una fila `failed` por intento; `final_url`, `http_status` y archivos vacíos; `elapsed_ms` real; excepción resumida en `error`. |
| Redirección `301`/`302`/`303`/`307`/`308` inválida (sin `Location`, fuera de `books.toscrape.com`, esquema no `http`/`https`, fragmento, ciclo o `> 5` saltos) | No | **No** envía solicitud al destino rechazado; descarta la respuesta sin guardar archivo. | `status=failed`, `http_status` del `3xx`, `final_url` con la URL destino resuelta (o la URL actual si falta `Location`), `elapsed_ms`, archivos vacíos y motivo en `error`. |
| Contenido no HTML (p. ej. `application/pdf`, `image/jpeg`, sin `Content-Type`) | No | Descarta respuesta sin guardar ni reintentar (incluso con `HTTP 200`). | `status=failed`, `http_status=200`, `final_url`, `elapsed_ms`, archivos vacíos, `error="Content-Type no válido: ..."`. |
| `HTTP 200` + HTML con cuerpo vacío (`0` bytes) | No | No guarda archivo ni reintenta. | `status=failed`, `http_status=200`, `final_url`, `elapsed_ms`, archivos vacíos, `error="Respuesta HTML vacía (0 bytes)"`. |
| Fallo de escritura en disco (`OSError` en `.tmp`, `fsync` o `os.replace`) | No | Elimina `.tmp` (`missing_ok=True`), detiene la ejecución (`stopped_reason="write_error"`, `exit_code=1`). | `status=failed`, `http_status=200`, `final_url`, `elapsed_ms`, archivos vacíos, detalle de E/S en `error`. |
| Ficha válida ya existente (`force=False`) | No | Verifica tamaño y SHA-256 contra la última entrada válida del log; no realiza petición HTTP ni pausa. Si falta o no coincide el hash, procede a descargar. | `status=skipped`, `final_url`/`http_status`/`elapsed_ms`/`error` vacíos, `bytes`/`html_path`/`sha256` verificados en disco. |
| Manifiesto faltante, vacío (solo cabecera, `0` filas), columnas ausentes, `doc_id` mal formado o no coincidente con `source_url` | No | Lanza `ValueError` (en CLI devuelve `exit_code=2`) antes de hacer cualquier solicitud HTTP. | Sin modificaciones en `crawl_log.csv`. |
| `doc_id` duplicado en `urls.csv` | No | Conserva la primera aparición y suma `1` a `manifest_duplicates`. | Solo se procesa la primera fila de ese `doc_id`. |

### Nota sobre duplicidad de `doc_id` y reanudación en disco

* Si `output_dir/{doc_id}.html` existe en disco **sin** entrada válida en `crawl_log.csv`, M2 **no** confía en él (no conoce su huella verificada) y vuelve a descargarlo, reemplazándolo atómicamente si la nueva descarga es válida.
* Si `output_dir/{doc_id}.html` existe con entrada válida en `crawl_log.csv`, pero su tamaño o `sha256` difiere del log, M2 lo trata como corrupto/truncado y vuelve a descargarlo.
* Cuando `force=True`, se ignoran entradas previas para `skipped` y se vuelve a descargar cada URL única, añadiendo las nuevas filas al historial 1:N.

---

## 4. Ejemplos de entrada y salida

> **Aviso de transparencia:** Los siguientes ejemplos CSV son **hipotéticos** y se incluyen únicamente para ilustrar estructura, tipos y manejo de nulos. Los valores de `doc_id` y `sha256` mostrados son cadenas ilustrativas ficticias de 64 dígitos hexadecimales (no corresponden a hashes reales calculados sobre esas URLs ni sobre archivos descargados); en ejecución real, `load_manifest` exigirá `doc_id == sha256(source_url.encode("utf-8")).hexdigest()`.

### Entrada hipotética (`data/processed/urls.csv`)

```csv
doc_id,source_url,catalogue_url,discovered_at
0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,https://books.toscrape.com/,2026-12-30T18:00:00Z
abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,https://books.toscrape.com/,2026-12-30T18:00:01Z
89abcdef0123456789abcdef0123456789abcdef0123456789abcdef01234567,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,https://books.toscrape.com/,2026-12-30T18:00:02Z
00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,https://books.toscrape.com/,2026-12-30T18:00:03Z
```

### Salida hipotética (`data/processed/crawl_log.csv`)

Las filas ilustran: descarga válida (`ok`), omisión verificada en una segunda ejecución reanudada (`skipped`), `HTTP 404` sin reintentos, dos intentos consecutivos de un mismo `doc_id` (`HTTP 429` con `Retry-After: 5 s` seguido de `ReadTimeout` de 15 s) y `HTTP 200` descartado por `Content-Type` no HTML.

```csv
doc_id,source_url,final_url,status,http_status,fetched_at,elapsed_ms,bytes,html_path,sha256,error
0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,ok,200,2026-12-30T18:00:05Z,185,50000,data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html,fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210,
0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,,skipped,,2026-12-30T18:10:00Z,,50000,data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html,fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210,
abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,failed,404,2026-12-30T18:00:07Z,120,,,,HTTP 404 Not Found
89abcdef0123456789abcdef0123456789abcdef0123456789abcdef01234567,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,failed,429,2026-12-30T18:00:09Z,95,,,,HTTP 429 Too Many Requests (intento 1/4; Retry-After: 5 s)
89abcdef0123456789abcdef0123456789abcdef0123456789abcdef01234567,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,,failed,,2026-12-30T18:00:29Z,15000,,,,Timeout de lectura tras 15 s (intento 2/4)
00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,failed,200,2026-12-30T18:01:00Z,140,,,,Content-Type no válido: application/pdf
```

### Cálculo de cobertura sobre el ejemplo anterior

* `URLs únicas descubiertas`: `4` (`01234567...`, `abcdef01...`, `89abcdef...`, `00112233...`).
* `fichas válidas adquiridas`: `1` (solo `01234567...`; aunque aparece como `ok` y luego como `skipped`, se cuenta una única vez).
* `Cobertura`: `1 / 4 = 0.25` (`25.00 %`).

---

## 5. Criterios de aceptación verificables y pruebas previstas

### Criterios de aceptación

1. **Sin red masiva ni dependencias nuevas:** `pytest` ejecuta toda la suite de M2 en modo local con mocks y `tmp_path`, sin acceder a Internet y usando únicamente `requests==2.34.2` y librería estándar.
2. **Validación estricta del manifiesto:** rechaza (`ValueError` / `exit_code=2`) archivos inexistentes, manifiesto vacío (solo cabecera, `0` filas), cabeceras incompletas, URLs fuera de `books.toscrape.com`, fragmentos `#...` o `doc_id` que no coincida con el SHA-256 de `source_url` en UTF-8; deduplica `doc_id` repetidos conservando la primera aparición.
3. **Conservación de bytes originales:** almacena exactamente `resp.content` en modo binario (p. ej. bytes UTF-8 con `£`, `nôtre` y `’` intactos aunque el encabezado HTTP omita `charset`).
4. **Política HTTP verificable:** envía `User-Agent: WebScrapping_IR-academic/1.0`, pasa `timeout=(5.0, 15.0)`, usa `allow_redirects=False` validando `Location` antes de cada salto (relativas con `urljoin`, esquema/host exacto, ciclos y máximo `5` saltos), mantiene pausa mínima de `1.0 s` entre solicitudes salientes consecutivas (incluidos saltos) y respeta `max(1.0, backoff, retry_after)` con `2/4/8 s` y hasta `3` reintentos adicionales (`4` intentos totales).
5. **Frenos de seguridad:** detiene la ejecución con `exit_code=1` ante `Retry-After > 60 s`, `3` respuestas `HTTP 429` consecutivas, `5` errores de conexión consecutivos o fallo de escritura en disco.
6. **Validación y limpieza atómica:** no acepta como válidas respuestas no `200`, redirecciones fuera de dominio, `Content-Type` no HTML ni cuerpos vacíos; ante `OSError` en escritura, elimina `{doc_id}.html.tmp` y nunca deja un archivo parcial ni una fila `ok`.
7. **Reanudación e historial 1:N:** conserva todos los intentos previos sin sobrescribir `crawl_log.csv`, emite `skipped` sin petición HTTP cuando el archivo local coincide en tamaño y `sha256`, redescarga si falta o está corrupto y omite `skipped` cuando `--force` está activo.
8. **Cobertura exacta:** reporta `valid_docs_total / total_unique_urls` contando cada `doc_id` del manifiesto una sola vez (`0` válidas de `N > 0` da `0.0` / `0.00 %`); ante un manifiesto vacío (`0/0`, indefinida), lanza `ValueError` / `exit_code=2` sin peticiones HTTP ni cambios en `crawl_log.csv`.
9. **Esquema CSV conforme:** `crawl_log.csv` se genera en UTF-8 sin BOM, coma, RFC 4180, con las 11 columnas exactas, nulos vacíos (`""`), fechas UTC con sufijo `Z` y `elapsed_ms` excluyendo esperas.
10. **Alineación con M1 (fase de integración):** tras integrar M1 y M2, validar en local con un manifiesto pequeño real producido por M1 antes de coordinar la captura de las 1.000 fichas.

### Pruebas previstas en `tests/test_downloader.py`

> **Nota sobre `tests/conftest.py`:** el *fixture* `fake_http_response` existente no incluye `.content`, `.url`, `.reason` ni cabeceras arbitrarias (como `Retry-After` o `application/pdf`). Para no alterar pruebas previas, `tests/test_downloader.py` definirá un *helper* local `make_response(...)` con esos atributos y usará sesiones falsas inyectadas (`FakeSession`). Para pruebas ejecutables reutilizables, una vez integrado el PR #8 en `main`, se recomienda tomar como entrada `tests/fixtures/catalogue/expected_urls.csv` (cuyos tres SHA-256 ya están verificados).

| Grupo | Caso de prueba | Comportamiento verificado |
|---|---|---|
| Respuesta válida | `test_download_valid_html_preserves_bytes` | `HTTP 200` sin `charset` con bytes UTF-8 (`£`, `nôtre`, `’`): archivo idéntico byte a byte, `sha256`, `bytes`, `html_path`, `User-Agent`, `timeout=(5.0, 15.0)` y `error=""`. |
| Errores sin reintento | `test_http_404_no_retry` | Exactamente `1` petición, `status=failed`, `http_status=404`, sin archivo en disco. |
| Errores sin reintento | `test_non_html_content_type_200_rejected` | `HTTP 200` con `application/pdf` y `text/plain` (y cabecera ausente): `1` petición, `failed`, sin archivo. |
| Errores sin reintento | `test_empty_html_body_200_rejected` | `HTTP 200` `text/html` con `b""`: `failed`, sin archivo, sin reintentos. |
| Redirecciones | `test_redirect_outside_domain_rejected` | Respuesta `302` con `Location` hacia otro host o subdominio ajeno usando `allow_redirects=False`: exactamente `1` solicitud (sin contactar al destino externo), `status=failed`, sin archivo. |
| Redirecciones | `test_redirect_relative_cycle_and_limit` | Resuelve `Location` relativa dentro del host respetando la pausa mínima de `1.0 s`; rechaza `Location` ausente, ciclos y cadenas mayores a `5` saltos sin seguir destinos inválidos. |
| Errores transitorios | `test_http_429_retries_with_backoff_and_succeeds` | `429` → `429` → `200`: `3` intentos registrados (2 `failed` + 1 `ok`), esperas `[2.0, 4.0]`, cobertura `1.0`. |
| `Retry-After` | `test_retry_after_seconds_and_http_date` | Prevalece `max(1.0, backoff, retry_after)` tanto para segundos enteros como para fecha HTTP-date (y fecha pasada usa `max(1.0, backoff)`). |
| Freno `Retry-After` | `test_retry_after_above_cap_stops_run` | `Retry-After: 120`: no duerme, registra `failed`, detiene con `stopped_reason="retry_after_exceeded"` y `exit_code=1`. |
| Freno `429` | `test_three_consecutive_429_stops_run` | `3` respuestas `429` seguidas (entre reintentos o URLs distintas): detiene con `stopped_reason="consecutive_429"` y `exit_code=1`. |
| `HTTP 500` / `503` | `test_http_500_503_exhaust_three_retries` | `4` intentos totales (`1 + 3`), esperas `[2.0, 4.0, 8.0]`, `4` filas `failed` en `crawl_log.csv`. |
| Timeouts | `test_connect_and_read_timeout_retries` | `ConnectTimeout` (no confundido con `ConnectionError`) y `ReadTimeout`: `final_url` y `http_status` vacíos, mensajes distintos, `4` intentos. |
| Error de conexión | `test_five_consecutive_connection_errors_stops_run` | `5` `ConnectionError` seguidos: detiene con `stopped_reason="consecutive_connection_errors"` y `exit_code=1`. |
| Reanudación | `test_resume_skips_valid_file_without_http` | `0` llamadas HTTP, fila `skipped` con `bytes`/`html_path`/`sha256` del disco y `final_url`/`http_status`/`elapsed_ms`/`error` vacíos. |
| Reanudación | `test_resume_redownloads_missing_or_corrupt_file` | Si se elimina el HTML o se altera un byte, vuelve a descargar y añade nueva fila `ok`. |
| Actualización | `test_force_flag_redownloads_valid_file` | Con `force=True`, hace nueva solicitud HTTP y conserva el historial 1:N previo. |
| Escritura atómica | `test_write_failure_cleans_tmp_and_stops` | Simula `OSError` al escribir o en `os.replace`: elimina `.tmp`, no crea `{doc_id}.html`, registra `failed` y devuelve `exit_code=1`. |
| Manifiesto y duplicados | `test_manifest_deduplicates_and_rejects_bad_doc_id` | Conserva primera aparición de `doc_id` duplicado y lanza `ValueError` si el hash o el host no es válido. |
| Manifiesto vacío | `test_empty_manifest_rejected_as_invalid` | CSV con solo cabecera (`0` filas): lanza `ValueError`, CLI devuelve `exit_code=2`, `0` peticiones HTTP y `crawl_log.csv` no se crea ni se modifica. |
| Cobertura y pausa | `test_coverage_counts_unique_valid_docs_and_min_delay` | Mezcla `ok`, `skipped`, `failed` y `404`; cobertura exacta sobre `doc_id` únicos (incluido `0/N = 0.0` sin confundirlo con `0/0`) y pausa mínima `>= 1.0 s` entre peticiones HTTP reales. |
| CLI | `test_cli_exit_codes` | Verifica `exit_code=2` ante manifiesto inexistente y `0` al completar un manifiesto válido simulado. |

### Pruebas independientes previstas para el revisor (Chicaiza)

Durante el PR de implementación de M2, el revisor podrá aportar pruebas independientes verificando, como mínimo: `Content-Type` con mayúsculas y parámetros (`TEXT/HTML; Charset=UTF-8`), `Retry-After` inválido/negativo que caiga al *backoff*, un `429` mezclado entre dos URLs que active el freno al tercero consecutivo, archivo HTML con tamaño igual pero contenido alterado (hash distinto), y consistencia del CSV generado con `csv.DictReader` en UTF-8 sin BOM.