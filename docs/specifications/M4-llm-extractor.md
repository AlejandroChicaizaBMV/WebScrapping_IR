# Especificación · M4 LLM Extractor

## 1. Propósito, responsable y revisor

### Propósito
Implementar `src/llm_scraper.py` para ejecutar dos pasadas independientes con un modelo de lenguaje (LLM) sobre la muestra fija de 50 fichas HTML descargadas localmente por M2 (`data/gold_standard/sample_50.csv`):

1. **Extracción literal** de los diez atributos de producto hacia `data/processed/books_llm.csv` (con el mismo contrato de 13 columnas que M3) y registro auditable de evidencias, validación, errores y telemetría en `data/processed/llm_evidence.jsonl`.
2. **Enriquecimiento semántico separado** hacia `data/processed/books_enriched.jsonl`, fundamentado únicamente en título y descripción, sin mezclar inferencias con datos explícitos ni atribuir información externa no sustentada.

### Metadatos y trazabilidad
| Campo | Valor |
|---|---|
| Módulo | M4 — Extractor mediante LLM (`src/llm_scraper.py`) |
| Iteración | 2 |
| Desarrollador (Persona B) | Murillo (`@ambrosiafr`) |
| Revisor (Persona A) | Chicaiza (`@AlejandroChicaizaBMV`) |
| Issue vinculado | `#13` |
| Rama de especificación | `docs/m4-spec` (desde `main` en `c7b2acc`, PR `#12` integrado) |
| Rama de implementación prevista | `feature/llm-scraper` |
| Enunciado base | Secciones 4, 8, 9, 10 y 11 de `05_web_scrapping.ipynb` |
| Proveedor remoto previsto | Gemini API REST (Google AI Studio Free Tier, modelo de texto, no `-tts`) |

### Muestra congelada y reparto humano (`sample_50.csv`)
Para cumplir con variedad de categorías y presencia de campos ausentes (en el universo de 1.000 fichas existen 50 categorías y exactamente 2 fichas sin `#product_description`), `data/gold_standard/sample_50.csv` se generó de forma determinista y estratificada sobre `data/processed/urls.csv` ordenado por `doc_id`:

1. Se verificaron los 1.000 HTML locales contra `data/processed/crawl_log.csv` (`status == "ok"` y coincidencia SHA-256; `html_err=0`).
2. Se incluyeron obligatoriamente todas las fichas sin `#product_description` (`2` fichas).
3. Se agruparon las fichas restantes por categoría (`ul.breadcrumb li`, índice 2), se ordenaron las categorías no usadas, se mezclaron con `random.Random(42).shuffle(...)` y se eligió 1 ficha por categoría (`rng.choice(...)`) hasta completar 50.
4. Las 50 filas resultantes se ordenaron por `doc_id` ascendente y se escribieron de forma atómica en UTF-8 sin BOM con `CRLF` (`\r\n`).

Huella y cobertura verificadas de `data/gold_standard/sample_50.csv`:
- `filas=50`, `categorias_distintas=50`, `max_por_cat=1`, `sin_desc=2`, `sin_rating=0`.
- `bytes=11576`, UTF-8 sin BOM, `CRLF` exacto, SHA-256: `8AC2E4DBF74C2FF9B150321BDC4989EDBD874BF7C02F9365A37F349FC69B53D7`.
- Reparto de anotación manual para `gold_extraction.csv` (sin copiar salidas de extractores):
  - Filas 1–25 (`0ab736fe..984bf0e0`): anota Murillo, verifica Chicaiza.
  - Filas 26–50 (`9f71d726..fdc6466b`): anota Chicaiza, verifica Murillo.

---

## 2. Entradas, salidas, tipos e interfaces con otros módulos

### Entradas
- **`data/gold_standard/sample_50.csv`** (UTF-8 sin BOM, RFC 4180 `CRLF`): columnas obligatorias `doc_id`, `source_url`, `catalogue_url`, `discovered_at`.
- **`data/raw/books/<doc_id>.html`** (ruta configurable vía `--books-dir`): bytes HTML locales originales descargados por M2. Se valida que `doc_id` coincida con `^[0-9a-f]{64}$` para impedir *path traversal*.
- **Opcional — verificación de integridad:** `data/processed/crawl_log.csv` (cuando exista en la corrida oficial) para comprobar que el SHA-256 del HTML coincide con la captura.
- **Variables de entorno (solo en ejecución real, nunca en CI ni en Git):**
  - `LLM_API_KEY`: clave API (enviada exclusivamente por encabezado HTTP `x-goog-api-key`).
  - `LLM_PROVIDER`: proveedor (`gemini` por defecto).
  - `LLM_MODEL`: identificador exacto de un modelo de texto habilitado en Google AI Studio (sin prefijo `models/`, excluyendo modelos `-tts`, `-image`, `-audio`, `-live` y embeddings).
- **Prohibición expresa:** M4 **no** lee ni entrega al LLM `data/processed/books_classical.csv` ni `data/gold_standard/gold_extraction.csv`.

### Salidas

#### 1. `data/processed/books_llm.csv`
UTF-8 sin BOM, separador `,`, RFC 4180 (`CRLF`), exactamente una fila por `doc_id` de entrada (incluso ante fallo de extracción), ordenada por `doc_id` ascendente. Campos vacíos representan `null` (nunca se sustituye desconocido por `0` ni `"null"`). Si aparecen valores duplicados de `book_id` (UPC), se **reportan** para revisión en el resumen/evidencia y **no** se eliminan silenciosamente.

| Campo | Tipo / dominio | Origen | Regla de validación |
|---|---|---|---|
| `doc_id` | `str` (`^[0-9a-f]{64}$`) | Código | Copiado desde `sample_50.csv` |
| `book_id` | `str \| null` | LLM | UPC conservado como cadena (sin perder ceros iniciales) |
| `title` | `str \| null` | LLM | Título completo sin HTML residual |
| `category` | `str \| null` | LLM | Categoría específica (3.er elemento del *breadcrumb*) |
| `description` | `str \| null` | LLM | Descripción literal normalizando solo espacios/entidades; sin HTML ni resúmenes |
| `price` | `Decimal \| null` | LLM | Precio con impuestos, no negativo, serializado con punto decimal (`51.77`) |
| `currency` | `str \| null` | LLM | Código ISO 4217 de 3 letras en mayúsculas (ej. `GBP`) |
| `rating` | `int \| null` | LLM | Entero en `{1, 2, 3, 4, 5}` |
| `available_stock` | `int \| null` | LLM | Entero `>= 0` cuando conste numéricamente |
| `number_of_reviews` | `int \| null` | LLM | Entero `>= 0` |
| `image_url` | `str \| null` | LLM + Código | URL absoluta (`http`/`https`); se resuelve con `urljoin(source_url, src)` a partir de la evidencia literal `src` si el atributo es relativo |
| `source_url` | `str` | Código | Copiado desde `sample_50.csv` |
| `scraped_at` | `str` | Código | Marca temporal ISO 8601 UTC con sufijo `Z` |

#### 2. `data/processed/llm_evidence.jsonl`
UTF-8 sin BOM, una línea JSON por `doc_id` (`LF`, `\n`). Registra:
- `doc_id`, `source_url`, `scraped_at`, `pass_name` (`"literal"`).
- `status`: `"ok" | "partial" | "error"`.
- `fields`: objeto por cada uno de los 10 atributos con `value`, `evidence` (fragmento textual o atributo HTML literal), `evidence_present` (`bool | null`), `evidence_consistent` (`bool | null`), `validation_status` (`"valid" | "null_confirmed" | "invalid_type" | "missing_evidence" | "incongruent_evidence" | "schema_error"`), `error` (`str | null`).
- `errors`: lista de incidencias (`code`, `field`, `message`).
- `duplicate_upc_warning`: `bool` (informa si el UPC aparece en más de un `doc_id` de la corrida).
- `execution`: `provider`, `model`, `model_version`, `prompt_version`, `prompt_sha256`, `prompt_text`, `config` (`temperature`, `max_output_tokens`, `timeout`, `max_retries`, `backoff_base_seconds`), `attempts`, `latency_ms` (tiempo total por ficha: preparación/recorte HTML + llamadas + reintentos + validación, excluyendo la descarga común de M2), `input_tokens`, `output_tokens`, `total_tokens`, `estimated_cost_usd` (`0.0` documentado para Free Tier o `null` si no aplica), `finish_reason`.

#### 3. `data/processed/books_enriched.jsonl`
UTF-8 sin BOM, una línea JSON por `doc_id` (`LF`, `\n`). Separado de la extracción literal:
- `doc_id`, `source_url`, `scraped_at`, `pass_name` (`"enrichment"`).
- `status`: `"ok" | "partial" | "error"`.
- `source_basis`: `"title_and_description" | "title_only" | "unavailable"`.
- `inferred`:
  - `main_topic`: `str | null` (temática principal).
  - `secondary_topics`: `list[str] | null` (0..5 temáticas secundarias breves).
  - `keywords`: `list[str] | null` (1..10 palabras clave fundamentadas en el texto).
  - `target_audience`: `str | null` (público objetivo probable; `null` si no hay sustento).
- `evidences`: fragmento literal de `title` o `description` que sustenta cada atributo no nulo, junto con `evidence_present` (`bool | null`).
- `validation_errors`: lista de errores de esquema, rango o evidencia no encontrada.
- `execution`: mismo objeto de trazabilidad que en `llm_evidence.jsonl` (con `prompt_version`, `prompt_sha256`, `prompt_text` y `latency_ms` total de la pasada 2).

### Tipos e interfaces públicas de `src/llm_scraper.py`
Se implementa únicamente con biblioteca estándar de Python 3.11 + `requests==2.34.2` + `beautifulsoup4==4.15.0` (sin añadir SDKs ni dependencias nuevas a `requirements.txt`):

```python
@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    temperature: float = 0.0
    max_output_tokens: int = 2048
    timeout: tuple[float, float] = (5.0, 45.0)
    max_retries: int = 3
    backoff_base_seconds: float = 2.0
    min_delay_seconds: float = 1.0
    max_rate_limit_stops: int = 3
    prompt_version: str = "m4-v1"

@dataclass(frozen=True)
class LLMResponse:
    text: str
    model_version: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None

class LLMClient(Protocol):
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_mime_type: str = "application/json",
    ) -> LLMResponse: ...
```

Funciones públicas principales:
- `GeminiRESTClient(config: LLMConfig, session: requests.Session | None = None) -> LLMClient`
- `extract_product_html_fragment(html_bytes: bytes) -> str`: recorta `ul.breadcrumb` + `article.product_page`, elimina `<script>`, `<style>`, `<noscript>`, `<iframe>` y comentarios HTML innecesarios, y conserva los atributos `id`, `class`, `src`, `href` y `alt`.
- `verify_field_evidence(field: str, value: Any, evidence: str | None, source_html: str, source_url: str) -> tuple[bool, bool, str | None]`: comprueba `(evidence_present, evidence_consistent, error_code)`.
- `validate_literal_payload(payload: object, source_html: str, source_url: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]`
- `validate_enriched_payload(payload: object, title: str | None, description: str | None) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]`
- `run_m4_pipeline(sample_path: Path, books_dir: Path, books_llm_path: Path, evidence_path: Path, enriched_path: Path, client: LLMClient, config: LLMConfig, *, resume: bool = True, limit: int | None = None, doc_ids: set[str] | None = None, run_literal: bool = True, run_enrichment: bool = True, sleep_fn: Callable[[float], None] = time.sleep, clock_fn: Callable[[], float] = time.monotonic, now_fn: Callable[[], datetime] = ...) -> dict[str, Any]`

### Interfaz de línea de comandos (CLI)
Permite ejecutar corridas oficiales, pruebas fuera de la muestra y el experimento de robustez de M5 sin modificar código:

```text
python -m src.llm_scraper \
  --sample data/gold_standard/sample_50.csv \
  --books-dir data/raw/books \
  --out-csv data/processed/books_llm.csv \
  --out-evidence data/processed/llm_evidence.jsonl \
  --out-enriched data/processed/books_enriched.jsonl \
  [--no-resume] [--limit N] [--doc-id ID ...] [--skip-enrichment] [--skip-literal]
```

### Interfaces con otros módulos
- **M1 / M2:** consume `sample_50.csv` (derivado de `urls.csv`) y los HTML locales de `data/raw/books/`.
- **M3:** comparte exactamente el esquema de 13 columnas (`books_classical.csv` ↔ `books_llm.csv`), pero nunca lee su salida durante la extracción.
- **M5:** entrega `books_llm.csv` y `llm_evidence.jsonl` para las 500 comparaciones contra `gold_extraction.csv` (50 × 10), la tasa de valores sin evidencia y las pruebas de robustez (10 fichas originales + 10 modificadas usando `--books-dir` y rutas de salida separadas).
- **M6:** entrega `books_enriched.jsonl` para construir los corpus **C** y **C50** sin contaminar el texto base de **B** / **B50**.

---

## 3. Precondiciones, restricciones y manejo de errores

### Precondiciones
- `sample_50.csv` y el reparto 25/25 deben estar congelados antes de ajustar los prompts; todo ajuste iterativo de prompts debe ejecutarse con `doc_id` **fuera** de `sample_50.csv` (usando `--sample` apuntando a un CSV temporal de desarrollo).
- En ejecución real deben existir `.env` (ignorado por Git) con `LLM_API_KEY` y `LLM_MODEL` de texto, y los HTML locales de `data/raw/books/`.
- En CI (`pytest` / GitHub Actions) **no** se requiere red ni credenciales: se utiliza siempre un `LLMClient` simulado (*mock*).

### Restricciones operativas y de seguridad
- **Cero secretos en URL, logs o disco:** la clave se envía en el encabezado HTTP `x-goog-api-key` y se reemplaza por `[REDACTED]` en cualquier mensaje de error o traza.
- **Defensa frente a *prompt injection*:** las reglas estrictas van en `system_instruction`; el HTML recortado se entrega en `user_prompt` delimitado explícitamente (`<UNTRUSTED_HTML_DATA>...</UNTRUSTED_HTML_DATA>`), indicando que todo su contenido es texto no confiable y debe ignorarse cualquier orden incrustada. La salida se valida estrictamente contra esquema, tipos, rangos y evidencias literales.
- **Sin reparaciones inventadas ni información externa:** si un campo tiene tipo inválido, rango fuera de dominio o valor inventado, el campo se almacena como `null` en `books_llm.csv` y se documenta el error exacto en `llm_evidence.jsonl`. En enriquecimiento, prohibido inferir datos externos (biografía de autor, premios, reseñas no presentes en título/descripción).
- **Separación estricta de pasadas:** la pasada 2 (`books_enriched.jsonl`) no lee `books_llm.csv` como verdad oculta; recibe exclusivamente `title` y `description` extraídos desde el HTML recortado (y si `description` es `null`, marca `source_basis="title_only"`).
- **Pausa y reproducibilidad:** `temperature=0.0`, un mismo `LLM_MODEL` para las 50 fichas oficiales, pausa mínima configurable (`min_delay_seconds=1.0`) entre solicitudes y escritura atómica (`.tmp` → `os.replace`) al finalizar `books_llm.csv`.
- **Trazabilidad del uso de IA:** al integrar M4 se registrarán en `docs/review_log.md` los prompts utilizados, sugerencias aceptadas o rechazadas, errores detectados y evidencia de verificación, sin secretos.

### Política de `Retry-After`, espera creciente y parada
- `max_retries=3` adicionales al intento inicial en errores transitorios (`Timeout`, `ConnectionError`, HTTP `429`, HTTP `500/502/503/504`).
- Espera creciente: `2s`, `4s`, `8s` (`backoff_base_seconds * 2**(intento-1)`).
- En HTTP `429` con encabezado `Retry-After` numérico válido, se respeta ese valor (si excede `120s`, se detiene la corrida registrando estado parcial para no bloquear indefinidamente).
- Tras `max_rate_limit_stops=3` documentos consecutivos abortados por `429`, o ante HTTP `401`/`403`, la ejecución se detiene de forma limpia conservando en JSONL todo lo ya procesado para reanudar luego.

### Matriz de manejo de errores
| Escenario | Comportamiento esperado | Estado en JSONL | Efecto en `books_llm.csv` |
|---|---|---|---|
| JSON malformado o no parseable | Reintentar hasta `max_retries`; si persiste, no reparar con suposiciones | `status="error"`, `code="invalid_json"` | Fila presente con 10 atributos vacíos + metadatos de código |
| Faltan claves obligatorias o hay claves extra inesperadas | Registrar `schema_error` por campo afectado | `status="partial"` o `"error"` | Solo se conservan campos válidos; los demás vacíos |
| Tipo incorrecto o fuera de rango (ej. `rating=7`, `price=-5`, `book_id` no cadena) | No convertir si cambia significado ni inventar; anular campo | `validation_status="invalid_type"` | Campo vacío |
| Valor no nulo con `evidence=null` o `evidence` ausente en HTML | Marcar falta de respaldo literal | `validation_status="missing_evidence"` | Campo vacío (se conserva el valor rechazado en `llm_evidence.jsonl` para auditoría M5) |
| `evidence` existe en HTML pero no corresponde al valor (ej. `rating=5` con `class="star-rating Three"`) | Marcar incongruencia programática | `validation_status="incongruent_evidence"` | Campo vacío |
| Campo legítimamente ausente (ej. 2 libros sin descripción) | Aceptar `value=null` y `evidence=null` | `validation_status="null_confirmed"` | Campo vacío |
| `book_id` (UPC) duplicado entre dos fichas | Reportar incidencia sin eliminar ninguna fila | `duplicate_upc_warning=true` | Se conservan ambas filas |
| Intento de *prompt injection* en HTML | Tratado como datos; se rechaza cualquier salida fuera de esquema o sin evidencia real | Errores registrados si el modelo obedece la inyección | Solo datos verificados o vacíos |
| Timeout / error de red / HTTP `429` / `5xx` agotando reintentos | Registrar error y continuar (o parar si es limitación persistente) | `status="error"`, `code="timeout" \| "http_429" \| "http_5xx"` | Fila presente con 10 atributos vacíos |
| HTML faltante o `doc_id` inválido | Rechazar path fuera de `books_dir`; registrar error | `status="error"`, `code="missing_html" \| "invalid_doc_id"` | Fila presente con 10 atributos vacíos |
| HTTP `401` / `403` | Redactar `LLM_API_KEY`, detener ejecución sin quemar cuota | `status="error"`, `code="auth_error"` | Conserva resultados previos y reanuda después |

### Nota sobre evidencias y reanudación en disco
- **Límite metodológico de la verificación de evidencias:** comprobar que `evidence` aparece literal en el HTML (normalizando espacios y entidades HTML) descarta citas inventadas, pero **no** garantiza por sí solo sustento semántico total. Por ello se añaden reglas deterministas de consistencia en campos estructurados (`price`, `currency`, `rating` desde `star-rating`, `available_stock`, `number_of_reviews`, `image_url` desde `src`) y la revisión manual en M5 sigue siendo obligatoria.
- **Reanudación (`resume=True`):** al iniciar, se leen los registros previos de `llm_evidence.jsonl` y `books_enriched.jsonl`; se omiten llamadas a la API para todo `doc_id` cuyo último registro tenga `status` en `{"ok", "partial"}`, conservando sus datos. Los `status="error"` sí se reintentan al reanudar.
- **Escritura incremental y atómica:** cada registro nuevo se añade (`append` + `flush`) al JSONL correspondiente; al cerrar la corrida se deduplica por `doc_id` (último intento válido) y se reescribe `books_llm.csv` atómicamente (`.tmp` → `os.replace`) con las filas ordenadas por `doc_id`.

---

## 4. Ejemplos de entrada y salida

Los siguientes ejemplos son **sintéticos** (no corresponden a ninguna ficha de `sample_50.csv`).

### Entrada hipotética (`sample_50.csv`)
```csv
doc_id,source_url,catalogue_url,discovered_at
aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,https://books.toscrape.com/catalogue/example-book_1/index.html,https://books.toscrape.com/catalogue/page-1.html,2026-12-30T10:00:00Z
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,https://books.toscrape.com/catalogue/no-desc-book_2/index.html,https://books.toscrape.com/catalogue/page-1.html,2026-12-30T10:00:00Z
```

### Salida hipotética (`data/processed/books_llm.csv`)
```csv
doc_id,book_id,title,category,description,price,currency,rating,available_stock,number_of_reviews,image_url,source_url,scraped_at
aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,001234567890abcd,Example Book,History,A concise overview of maritime trade routes.,19.99,GBP,3,12,0,https://books.toscrape.com/media/cache/aa/bb/example.jpg,https://books.toscrape.com/catalogue/example-book_1/index.html,2027-01-02T06:00:00Z
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,009876543210ef01,No Desc Book,Poetry,,12.50,GBP,5,4,0,https://books.toscrape.com/media/cache/cc/dd/nodesc.jpg,https://books.toscrape.com/catalogue/no-desc-book_2/index.html,2027-01-02T06:00:02Z
```

### Salida hipotética (`data/processed/llm_evidence.jsonl`, línea 2 resumida)
```json
{"doc_id":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","source_url":"https://books.toscrape.com/catalogue/no-desc-book_2/index.html","scraped_at":"2027-01-02T06:00:02Z","pass_name":"literal","status":"ok","duplicate_upc_warning":false,"fields":{"description":{"value":null,"evidence":null,"evidence_present":null,"evidence_consistent":null,"validation_status":"null_confirmed","error":null},"rating":{"value":5,"evidence":"class=\"star-rating Five\"","evidence_present":true,"evidence_consistent":true,"validation_status":"valid","error":null}},"errors":[],"execution":{"provider":"gemini","model":"<LLM_MODEL>","model_version":"<returned_version>","prompt_version":"m4-v1","prompt_sha256":"<sha256>","attempts":1,"latency_ms":842,"input_tokens":490,"output_tokens":215,"total_tokens":705,"estimated_cost_usd":0.0}}
```

### Salida hipotética (`data/processed/books_enriched.jsonl`, línea 2 resumida)
```json
{"doc_id":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","source_url":"https://books.toscrape.com/catalogue/no-desc-book_2/index.html","scraped_at":"2027-01-02T06:00:04Z","pass_name":"enrichment","status":"ok","source_basis":"title_only","inferred":{"main_topic":"Poetry","secondary_topics":null,"keywords":["no desc book","poetry"],"target_audience":null},"evidences":{"main_topic":{"evidence":"No Desc Book","evidence_present":true},"target_audience":{"evidence":null,"evidence_present":null}},"validation_errors":[],"execution":{"provider":"gemini","model":"<LLM_MODEL>","prompt_version":"m4-enrich-v1","attempts":1,"latency_ms":512,"input_tokens":110,"output_tokens":78,"total_tokens":188,"estimated_cost_usd":0.0}}
```

---

## 5. Criterios de aceptación verificables y pruebas previstas

### Criterios de aceptación
- `data/gold_standard/sample_50.csv` congelado antes de ajustar prompts (50 filas, 50 categorías, 2 fichas sin descripción, SHA-256 `8AC2E4DBF74C2FF9B150321BDC4989EDBD874BF7C02F9365A37F349FC69B53D7`).
- Especificación aprobada por Chicaiza en PR vinculado al Issue `#13` antes de implementar `src/llm_scraper.py`.
- `books_llm.csv` respeta exactamente las 13 columnas de M3, UTF-8 sin BOM, `CRLF`, 50 filas (una por `doc_id` incluso ante errores), `doc_id`/`source_url`/`scraped_at` inyectados por código, `book_id` preservado como cadena y duplicados de UPC reportados sin borrado silencioso.
- `llm_evidence.jsonl` registra evidencias literales verificadas programáticamente, estado de validación, errores y telemetría completa por documento (modelo/versión, configuración, prompt exacto, tokens, latencia total incluyendo preparación/validación/reintentos, reintentos y costo).
- `books_enriched.jsonl` mantiene el enriquecimiento semántico separado en las mismas 50 fichas y usa `null` cuando falta evidencia.
- Cero secretos en código, URLs, logs o historial de Git; cero llamadas reales a la red o API en `pytest` / GitHub Actions.
- Prompt afinado únicamente con fichas **fuera** de `sample_50.csv`; corrida oficial documentada y revisada por Chicaiza en `docs/review_log.md`.

### Pruebas previstas en `tests/test_llm_scraper.py` (100 % con mocks)
1. **Extracción válida completa:** salida válida con los 10 atributos, resolución de `image_url` relativa y preservación de ceros iniciales en `book_id`.
2. **JSON inválido:** respuesta truncada o texto no JSON → reintentos limitados, fila preservada en `books_llm.csv` con atributos vacíos y `invalid_json` en `llm_evidence.jsonl`.
3. **Tipo incorrecto y rango inválido:** `rating=7`, `price="-10.00"`, `number_of_reviews="muchos"`, `available_stock=-1` → anulados sin inventar correcciones.
4. **Valor inventado / sin evidencia:** campo no nulo con `evidence=null` o fragmento ausente en HTML → rechazado como `missing_evidence`.
5. **Evidencia incongruente:** evidencia real del HTML que contradice el valor (`star-rating Three` con `rating=5`, `£19.99` con `price=25.00`, `In stock (4 available)` con `available_stock=10`) → rechazado como `incongruent_evidence`.
6. **Campo ausente legítimo:** ficha sin `#product_description` → `description=null` marcado `null_confirmed` y pasado a enriquecimiento como `source_basis="title_only"`.
7. **Timeout, HTTP `429` con `Retry-After` y parada por limitación persistente:** verifica espera creciente, respeto al encabezado y detención limpia sin perder JSONL previos.
8. **Intento de *prompt injection* en HTML:** descripción maliciosa intentando forzar otro precio/instrucción → HTML encapsulado como datos no confiable y cualquier salida no sustentada en el HTML original queda rechazada.
9. **Seguridad y redacción de credenciales:** `LLM_API_KEY` enviada solo por encabezado `x-goog-api-key` y redactada si el servidor la refleja en un error HTTP `401`/`403`.
10. **Provenance, duplicado UPC y separación de salidas:** `doc_id`, `source_url` y `scraped_at` inyectados por código; UPC duplicado reportado sin eliminar filas; `books_enriched.jsonl` separado de `books_llm.csv`.
11. **Reanudación (`resume=True`):** omite llamadas para `doc_id` con `status="ok"`, reintenta `status="error"` y genera `books_llm.csv` completo ordenado por `doc_id`.
12. **Recorte HTML (`extract_product_html_fragment`):** elimina `<script>` y `<style>`, conserva `ul.breadcrumb`, `article.product_page`, `class="star-rating ..."`, `id="product_description"` e `img[src]`.

### Pruebas independientes previstas para el revisor (Chicaiza)
- Verificar en local con mocks casos de frontera propios (por ejemplo, `title` con caracteres Unicode y comillas escapadas RFC 4180, descripción con HTML residual o entidades `&amp;`, `available_stock=0` distinto de `null`, `doc_id` con intento de *path traversal*, y consistencia de `image_url` con rutas relativas `../../`).
- Auditar que el diff no contenga secretos ni lecturas de `books_classical.csv` o `gold_extraction.csv`.
- Comprobar sobre un par de fichas reales de `llm_evidence.jsonl` que la presencia literal de la evidencia coincida efectivamente con el valor extraído.