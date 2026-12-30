# Diccionario de datos

La parte de Chicaiza cubre el descubrimiento de enlaces, la salida de M1 y los selectores de las fichas. Las observaciones proceden de las [páginas inspeccionadas](architecture.md#catálogo-y-paginación). Los ejemplos de extracción corresponden a [A Light in the Attic](https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html).

## Selectores de M1

| Elemento | Selector CSS | Lectura y supuesto | Riesgo si cambia la página |
|---|---|---|---|
| Tarjeta | `article.product_pod` | Cada tarjeta suma un candidato a `raw_urls`, incluso si carece de enlace. | Un cambio de clase produciría un recuento inferior. |
| Ficha | Primer `h3 a` de cada tarjeta | Comprobar su `href` antes de resolver la dirección. | Si falta el enlace o su dirección es inválida, contabilizar la tarjeta en `invalid_links` según el [resumen de M1](specifications/M1-crawler.md#campos-del-resumen). |
| Título de control | `article.product_pod h3 a[title]` | Leer `title` para contrastar el texto visible abreviado. | Si falta el atributo, conservar la URL válida. |
| Página actual | `li.current` | Leer el texto, por ejemplo `Page 2 of 50`. | Un cambio de idioma podría invalidar la interpretación del contador. |
| Página siguiente | `li.next a[href]` | Resolver `href` respecto a la página actual. | Si cambia la clase, el recorrido podría detenerse antes de la última página. |

## Manifiesto de M1

En una ejecución incompleta, M1 guarda `data/processed/urls.partial.csv` con las mismas cuatro columnas y codificación. M2 solo consume automáticamente `data/processed/urls.csv`. Ambos CSV se escriben primero en un archivo temporal y se publican mediante sustitución atómica. El [resumen de M1](specifications/M1-crawler.md#campos-del-resumen) registra el estado, el archivo producido y si se conservó un manifiesto completo anterior.

M1 entregará a M2 el archivo `data/processed/urls.csv`, codificado en UTF-8 sin BOM y separado por comas, según las [convenciones acordadas](architecture.md#convenciones-acordadas-para-m1-y-m2). Cada fila representa una ficha única descubierta en el catálogo. Los cuatro valores son obligatorios. El título y el UPC quedan fuera del manifiesto.

| Columna | Tipo | Origen y validación | Ejemplo o estado |
|---|---|---|---|
| `doc_id` | Texto | SHA-256 de `source_url` normalizada y codificada en UTF-8. | 64 caracteres hexadecimales en minúsculas. M2 reutiliza el valor de M1. |
| `source_url` | URL absoluta | Resolver contra la página actual, pasar el dominio a minúsculas y eliminar el fragmento. Conservar la ruta, las barras finales y los parámetros significativos. Verificar dominio y unicidad. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` |
| `catalogue_url` | URL absoluta | Página del catálogo donde se encontró la ficha por primera vez. Ante duplicados se conserva la primera aparición. | `https://books.toscrape.com/` |
| `discovered_at` | Fecha y hora UTC | Instante del primer descubrimiento en formato ISO 8601 y zona UTC. | Usar el sufijo `Z`, por ejemplo `2026-12-30T18:00:00Z` (ilustrativo). |

**Ejemplo de resolución.** En la portada, el atributo `href` vale `catalogue/a-light-in-the-attic_1000/index.html`. Al resolverlo contra `https://books.toscrape.com/` se obtiene el valor de `source_url` de la tabla. El sufijo numérico de la ruta no se utiliza para generar otras direcciones.

**Control previo a M2.** Verificar que no haya columnas obligatorias vacías, direcciones externas, identificadores repetidos ni dos filas con la misma URL normalizada. Contrastar el total de filas con el de fichas únicas comunicado por M1.

## Selectores de las fichas

Las reglas siguientes corresponden a M3. M4 deberá producir los mismos campos literales a partir del HTML. En ambos métodos, conservar una fila por documento, registrar errores por campo y representar los valores desconocidos con campos vacíos en CSV. Un cero observado es un dato válido.

Para los campos de la tabla del producto se recorren las filas `table.table-striped tr`, se identifica el encabezado `th` por su texto y se lee el `td` de la misma fila. Así se evita depender de la posición de cada fila.

| Campo | Tipo | Selector o encabezado | Transformación y ejemplo observado | Posible fallo |
|---|---|---|---|---|
| `book_id` | Texto | Fila `UPC` | Conservar como texto, incluidos ceros iniciales. Ejemplo `a897fe39b1053632`. | Cambio de etiqueta o UPC duplicado. Registrar para revisión. |
| `title` | Texto | `.product_main h1` | Extraer el título completo, `A Light in the Attic`. | El encabezado cambia de nivel. |
| `category` | Texto | Último enlace de `ul.breadcrumb li a` | Tomar la categoría específica, `Poetry`. | La ruta incorpora un enlace posterior a la categoría. |
| `description` | Texto opcional | `#product_description + p` | Preservar la descripción completa sin etiquetas y normalizar espacios. Dejar nulo si falta. | Un elemento intermedio rompe la adyacencia. |
| `price` | Decimal ≥ 0 | Fila `Price (incl. tax)` | Separar el importe `51.77` de `£51.77`. | Confundir el precio con impuestos con el precio sin impuestos. |
| `currency` | Texto ISO 4217 | Misma fila del precio | Convertir `£` en `GBP` para este sitio. | Símbolo ausente o ambiguo. |
| `rating` | Entero de 1 a 5, opcional | `.product_main p.star-rating` | Leer la clase de valoración. `One`, `Two`, `Three`, `Four`, `Five` equivalen a 1, 2, 3, 4, 5. En la ficha, `Three` equivale a 3. | Clase ausente o desconocida. Evitar convertirla en cero. |
| `available_stock` | Entero ≥ 0, opcional | Fila `Availability` | Extraer 22 de `In stock (22 available)`. | El mensaje indica disponibilidad sin cantidad. Dejar nulo. |
| `number_of_reviews` | Entero ≥ 0 | Fila `Number of reviews` | Conservar el valor observado `0`. | Confundir una fila ausente con cero reseñas. |
| `image_url` | URL absoluta | `#product_gallery img[src]` | Resolver `src` respecto a la URL de la ficha sin descargar la imagen. | La ruta cambia a otro atributo o se resuelve contra el catálogo. |

Por ejemplo, la ruta relativa de portada `../../media/cache/fe/72/fe72f0532301ec28892ae79a629a293c.jpg` se resuelve como `https://books.toscrape.com/media/cache/fe/72/fe72f0532301ec28892ae79a629a293c.jpg`.

### Identificación y procedencia

Los CSV de M3 y M4 añaden tres campos obligatorios por código. `doc_id` y `source_url` se copian del manifiesto. `scraped_at` registra la fecha y hora UTC del procesamiento. El identificador interno permite relacionar los resultados incluso si falla la lectura del UPC en `book_id`.

## Registro de M2 (`crawl_log.csv`) · Murillo

M2 escribirá `data/processed/crawl_log.csv` en UTF-8 sin BOM, con separador de coma y formato RFC 4180. Añadirá cada intento sin sobrescribir filas anteriores. Cuando se reutilice una ficha ya validada, añadirá un evento `skipped` sin solicitud HTTP.

Los valores desconocidos o no aplicables se representan mediante campos vacíos. El valor `0` representa una cantidad conocida. En una omisión verificada se conservan `doc_id`, `source_url`, `bytes`, `html_path` y `sha256`. El evento tiene su propia fecha y deja vacíos los datos de una nueva respuesta HTTP, su duración y el error.

### Esquema de campos

| Nombre | Tipo de dato | Descripción | Procedencia | Nulos | Restricciones y validaciones | Ejemplo (hipotético) | Comportamiento ante errores |
|---|---|---|---|---|---|---|---|
| `doc_id` | Texto | Identificador estable del documento (SHA-256 de la URL normalizada). Distinto de `book_id` (UPC) y de `sha256` del HTML. | `urls.csv` (M1) | No | No vacío; debe existir en `urls.csv`. 64 hexadecimales en minúsculas (`^[0-9a-f]{64}$`). | `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef` | Se conserva siempre para vincular el fallo con su entrada en `urls.csv`. |
| `source_url` | URL absoluta | URL de la ficha recibida desde el manifiesto de entrada. | `urls.csv` (M1) | No | No vacía; esquema `http`/`https`, host `books.toscrape.com`, sin fragmento, normalizada. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` | Se conserva siempre, incluso en timeout o error de conexión. |
| `final_url` | URL absoluta | URL definitiva tras posibles redirecciones HTTP (`resp.url`). | Respuesta HTTP (`requests`) | Sí | Si no es nula, debe ser URL absoluta válida. Redirecciones fuera de dominio o a páginas de error requieren revisión. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` | Conserva la URL final cuando hubo respuesta HTTP (`404`, `429`, `5xx`, no HTML o fallo de escritura); queda vacía ante timeout o error de conexión. |
| `status` | Texto | Resultado del intento o de la comprobación al reanudar. | M2 | No | `ok` para descarga válida, `failed` para intento fallido y `skipped` para reutilización verificada. | `ok` | Cada fallo se registra aunque queden reintentos. |
| `http_status` | Entero | Código de estado HTTP de la respuesta de este intento (`resp.status_code`). | Respuesta HTTP | Sí | Si no es nulo, entero de 3 dígitos (`100`–`599`). Solo `200` habilita validación como ficha. | `200` | Conserva el código recibido (`404`, `429`, `500`, `503`, o `200` en no HTML/error de E/S); queda vacío si no hubo respuesta HTTP completa. |
| `fetched_at` | Fecha y hora UTC | Final del intento o de la verificación local. | Reloj UTC de M2 | No | ISO 8601 con sufijo `Z`. | `2026-12-30T18:00:00Z` | Registrar también los fallos. |
| `elapsed_ms` | Entero ≥ 0 | Duración de este intento, excluidas las pausas entre reintentos. | Temporizador monotónico de M2 | Sí | Vacío si no se envió una solicitud. | `185` | Medir hasta que se produzca el fallo. |
| `bytes` | Entero ≥ 0 | Tamaño exacto en bytes del cuerpo HTML almacenado (`len(resp.content)`). | Bytes verificados por M2 | Sí | Para `ok` y `skipped`, debe ser > 0 y coincidir con el tamaño en disco del archivo `html_path`. | `50000` | Queda vacío en cualquier fallo (incluidos `404`, `5xx`, no HTML o fallo de escritura) para no confundir páginas de error o archivos truncados con descargas válidas. |
| `html_path` | Ruta relativa | Ruta al HTML original guardado, con `/` como separador para portabilidad entre Windows y Linux. | M2 (`data/raw/books/{doc_id}.html`) | Sí | Para `ok` y `skipped`, no vacía, coincidente con `data/raw/books/{doc_id}.html` y existente en disco. | `data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html` | Queda vacía en cualquier fallo (tras eliminar cualquier `.tmp` si falló la escritura). |
| `sha256` | Texto | Huella SHA-256 calculada sobre los **bytes originales** del HTML guardado (distinta de `doc_id`). | M2 (`hashlib.sha256`) | Sí | Para `ok` y `skipped`, 64 hexadecimales en minúsculas (`^[0-9a-f]{64}$`) y coincidente con el archivo local. | `fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210` | Queda vacía en cualquier fallo; nunca se registra la huella de una página de error o archivo corrupto. |
| `error` | Texto | Descripción breve de la causa del fallo, sin credenciales ni encabezados sensibles. | M2 (excepción o validación) | Sí | Vacía para `ok` y `skipped`; obligatoria y no vacía si `status=failed`. Sin saltos de línea sin escapar. | *(vacío en éxito; en fallo: `HTTP 404 Not Found`)* | Resume código HTTP, `Content-Type` inválido, timeout, error de red o fallo de E/S. |

### Ejemplos hipotéticos de registros

> **Aviso:** los cuatro registros siguientes son **estrictamente ejemplos hipotéticos** creados para ilustrar el formato del CSV (éxito, `HTTP 404`, `timeout` y contenido no HTML). No corresponden a una ejecución real de M2; los hashes, fechas, duraciones, tamaños y URLs de error son ficticios.

```csv
doc_id,source_url,final_url,status,http_status,fetched_at,elapsed_ms,bytes,html_path,sha256,error
0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,ok,200,2026-12-30T18:00:00Z,185,50000,data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html,fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210,
abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,failed,404,2026-12-30T18:00:02Z,120,,,,HTTP 404 Not Found
89abcdef0123456789abcdef0123456789abcdef0123456789abcdef01234567,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,,failed,,2026-12-30T18:01:14Z,15000,,,,Timeout de lectura tras 15 s
00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,failed,200,2026-12-30T18:01:16Z,140,,,,Content-Type no válido: application/pdf
```

- **Fila 1 (`ok`):** todas las columnas de archivo (`bytes`, `html_path`, `sha256`) están pobladas y `error` queda vacío (coma final).
- **Fila 2 (`HTTP 404`):** hubo respuesta HTTP (`final_url` y `http_status=404` presentes), pero `bytes`, `html_path` y `sha256` quedan vacíos porque la página de error no se almacena.
- **Fila 3 (`timeout`):** no se recibió respuesta HTTP completa, por lo que `final_url` y `http_status` quedan vacíos además de los campos del archivo.
- **Fila 4 (no HTML con `HTTP 200`):** ilustra por qué `http_status=200` por sí solo no equivale a éxito; `status` es `failed` y no se guarda archivo.

### Relación entre `urls.csv`, `crawl_log.csv` y el HTML local

- **Clave común (`doc_id`):** `urls.csv` actúa como maestro de URLs únicas descubiertas por M1 (`doc_id` único y obligatorio). `crawl_log.csv` referencia cada `doc_id` mediante la misma clave, copiando además `source_url` para trazabilidad.
- **Asociación con el archivo en disco:** para todo registro válido (`ok` o `skipped` verificado), `html_path` sigue la convención `data/raw/books/{doc_id}.html`, `bytes` coincide con el tamaño en bytes del archivo y `sha256` coincide con la huella de esos mismos bytes originales.
- **Historial 1:N.** Una ficha puede aparecer varias veces en el registro. Al reanudar se comprueba el archivo asociado a la última descarga válida. Cada nuevo intento se añade al historial, incluso si falla. Para calcular la cobertura se cuenta una sola vez cada `doc_id` del manifiesto con un HTML válido e íntegro.
- **Integridad previa a M3/M4.** Procesar solo archivos respaldados por una descarga válida del manifiesto y verificados por tamaño y huella. Un evento `skipped` conserva la referencia a esa descarga. Ningún identificador del registro puede ser ajeno al manifiesto.
  
## Seguimiento de la orden 0

### Murillo · Registro de M2

- [x] Definir el esquema de `crawl_log.csv` según la sección 7 del enunciado, con tipos, nulos, estados HTTP y ejemplos de éxito y fallo.
- [x] Documentar la relación entre `doc_id`, el archivo HTML local, su ruta, tamaño y huella SHA-256.

### Contrato entre M1 y M2

- [x] Usar direcciones absolutas normalizadas, identificar cada ficha por el SHA-256 de su URL y conservar la primera aparición.
- [x] Fijar las cuatro columnas de `data/processed/urls.csv`, la codificación UTF-8, el separador de coma y la fecha `discovered_at` en ISO 8601 UTC.
- [x] Confirmar la normalización de las URL y la representación de `doc_id` en 64 dígitos hexadecimales en minúsculas.
- [x] Usar UTC con sufijo `Z` en `discovered_at` y `fetched_at`.
- [ ] Durante la integración de M1 y M2, validar con un manifiesto pequeño que M2 interpreta las cuatro columnas y conserva los identificadores.

### Decisiones para la especificación de M2

- [x] Usar `data/processed/crawl_log.csv` con los estados `ok`, `failed` y `skipped`.
- [x] Conservar el historial por intento y calcular la cobertura sobre documentos únicos íntegros.
- [x] Medir `elapsed_ms` por intento, sin las pausas entre solicitudes.
