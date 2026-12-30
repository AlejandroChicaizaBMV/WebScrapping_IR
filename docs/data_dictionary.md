# Diccionario de datos

La parte de Chicaiza cubre el descubrimiento de enlaces, la salida de M1 y los selectores de las fichas. Las observaciones proceden de las [páginas inspeccionadas](architecture.md#catálogo-y-paginación). Los ejemplos de extracción corresponden a [A Light in the Attic](https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html).

## Selectores de M1

| Elemento | Selector CSS | Lectura y supuesto | Riesgo si cambia la página |
|---|---|---|---|
| Tarjeta | `article.product_pod` | Una tarjeta por libro. | Un cambio de clase produciría un recuento inferior. |
| Ficha | `article.product_pod h3 a[href]` | Leer `href` del enlace del encabezado. | Si el título pasa a otro nivel, podrían faltar enlaces aunque haya tarjetas. |
| Título de control | `article.product_pod h3 a[title]` | Leer `title` para contrastar el texto visible abreviado. | Si falta el atributo, conservar la URL válida. |
| Página actual | `li.current` | Leer el texto, por ejemplo `Page 2 of 50`. | Un cambio de idioma podría invalidar la interpretación del contador. |
| Página siguiente | `li.next a[href]` | Resolver `href` respecto a la página actual. | Si cambia la clase, el recorrido podría detenerse antes de la última página. |

## Manifiesto de M1

M1 entregará a M2 el archivo `data/processed/urls.csv`, codificado en UTF-8 y separado por comas, según las [convenciones acordadas](architecture.md#convenciones-acordadas-para-m1-y-m2). Cada fila representa una ficha única descubierta en el catálogo. Los cuatro valores son obligatorios. El título y el UPC quedan fuera del manifiesto.

| Columna | Tipo | Origen y validación | Ejemplo o estado |
|---|---|---|---|
| `doc_id` | Texto | SHA-256 de la URL normalizada de la ficha. Identificador único, estable e independiente del extractor y del orden de visita. | M2 reutiliza el identificador de M1. Falta confirmar su representación textual. |
| `source_url` | URL absoluta | Resolver y normalizar el enlace de la ficha. Verificar dominio y unicidad. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` |
| `catalogue_url` | URL absoluta | Página del catálogo donde se encontró la ficha por primera vez. Ante duplicados se conserva la primera aparición. | `https://books.toscrape.com/` |
| `discovered_at` | Fecha y hora UTC | Instante del primer descubrimiento en formato ISO 8601 y zona UTC. | Confirmar si se exigirá el sufijo `Z` en lugar de admitir también `+00:00`. |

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

`crawl_log.csv` (ruta propuesta: `data/processed/crawl_log.csv`) será generado por M2 en formato CSV UTF-8 separado por coma (RFC 4180, usando `csv` con `newline=""`). Conservará el resultado de cada descarga intentada —tanto exitosas como fallidas— para auditar la adquisición, reanudar ejecuciones interrumpidas y calcular la cobertura.

Los valores desconocidos o no aplicables se representan con **campo vacío en CSV** (nulo), distinguiéndolos del valor `0`. Los detalles no fijados en las 14 convenciones acordadas (ruta exacta del log, literales `ok`/`failed`/`skipped`, sufijo `Z`, expresión regular de validación y política sobre historial de reintentos) se indican como **propuestas operativas** para confirmar en la especificación formal de M2.

### Esquema de campos

| Nombre | Tipo de dato | Descripción | Procedencia | Nulos | Restricciones y validaciones | Ejemplo (hipotético) | Comportamiento ante errores |
|---|---|---|---|---|---|---|---|
| `doc_id` | Texto | Identificador estable del documento (SHA-256 de la URL normalizada). Distinto de `book_id` (UPC) y de `sha256` del HTML. | `urls.csv` (M1) | No | No vacío; debe existir en `urls.csv`. Propuesta: 64 hexadecimales en minúsculas (`^[0-9a-f]{64}$`). | `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef` | Se conserva siempre para vincular el fallo con su entrada en `urls.csv`. |
| `source_url` | URL absoluta | URL de la ficha recibida desde el manifiesto de entrada. | `urls.csv` (M1) | No | No vacía; esquema `http`/`https`, host `books.toscrape.com`, sin fragmento, normalizada. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` | Se conserva siempre, incluso en timeout o error de conexión. |
| `final_url` | URL absoluta | URL definitiva tras posibles redirecciones HTTP (`resp.url`). | Respuesta HTTP (`requests`) | Sí | Si no es nula, debe ser URL absoluta válida. Redirecciones fuera de dominio o a páginas de error requieren revisión. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` | Conserva la URL final cuando hubo respuesta HTTP (`404`, `429`, `5xx`, no HTML o fallo de escritura); queda vacía ante timeout o error de conexión. |
| `status` | Texto | Estado final de adquisición de la ficha tras aplicar la política de reintentos. | Control de M2 | No | Propuesta de dominio cerrado: `ok` (HTML válido guardado) o `failed` (fallo final); en la especificación de M2 se acordará si una ficha omitida al reanudar conserva `ok` o usa `skipped`. | `ok` | Toma `failed` ante `404`, `429`/`5xx` agotados, timeout, error de conexión, contenido no HTML o fallo de escritura. |
| `http_status` | Entero | Código de estado HTTP de la respuesta final (`resp.status_code`). | Respuesta HTTP | Sí | Si no es nulo, entero de 3 dígitos (`100`–`599`). Solo `200` habilita validación como ficha. | `200` | Conserva el código recibido (`404`, `429`, `500`, `503`, o `200` en no HTML/error de E/S); queda vacío si no hubo respuesta HTTP completa. |
| `fetched_at` | Fecha y hora UTC | Instante UTC en que finalizó el último intento registrado. | Reloj UTC (M2) | No | ISO 8601 en UTC (propuesta: `YYYY-MM-DDTHH:MM:SSZ`, coherente con `discovered_at`). | `2026-12-30T18:00:00Z` | Se registra siempre con la marca temporal del intento fallido. |
| `elapsed_ms` | Entero ≥ 0 | Duración del último intento en milisegundos (la especificación de M2 precisará si suma esperas entre reintentos). | Temporizador monotónico (M2) | Sí | Si no es nulo, entero ≥ 0. | `185` | Registra la duración hasta el fallo (p. ej. ~`15000` en timeout de 15 s); vacío solo si no llegó a enviarse la solicitud. |
| `bytes` | Entero ≥ 0 | Tamaño exacto en bytes del cuerpo HTML almacenado (`len(resp.content)`). | Bytes verificados por M2 | Sí | Si `status=ok`, debe ser > 0 y coincidir con el tamaño en disco del archivo `html_path`. | `50000` | Queda vacío en cualquier fallo (incluidos `404`, `5xx`, no HTML o fallo de escritura) para no confundir páginas de error o archivos truncados con descargas válidas. |
| `html_path` | Ruta relativa | Ruta al HTML original guardado, con `/` como separador para portabilidad entre Windows y Linux. | M2 (`data/raw/books/{doc_id}.html`) | Sí | Si `status=ok`, no vacía, coincidente con `data/raw/books/{doc_id}.html` y existente en disco. | `data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html` | Queda vacía en cualquier fallo (tras eliminar cualquier `.tmp` si falló la escritura). |
| `sha256` | Texto | Huella SHA-256 calculada sobre los **bytes originales** del HTML guardado (distinta de `doc_id`). | M2 (`hashlib.sha256`) | Sí | Si `status=ok`, 64 hexadecimales en minúsculas (`^[0-9a-f]{64}$`) y coincidente con el archivo local. | `fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210` | Queda vacía en cualquier fallo; nunca se registra la huella de una página de error o archivo corrupto. |
| `error` | Texto | Descripción breve de la causa del fallo, sin credenciales ni encabezados sensibles. | M2 (excepción o validación) | Sí | Vacía si `status=ok`; obligatoria y no vacía si `status=failed`. Sin saltos de línea sin escapar. | *(vacío en éxito; en fallo: `HTTP 404 Not Found`)* | Resume código HTTP, `Content-Type` inválido, timeout, error de red o fallo de E/S; tras reintentos, indica también el total de intentos (propuesta). |

### Ejemplos hipotéticos de registros

> **Aviso:** los cuatro registros siguientes son **estrictamente ejemplos hipotéticos** creados para ilustrar el formato del CSV (éxito, `HTTP 404`, `timeout` y contenido no HTML). No corresponden a una ejecución real de M2; los hashes, fechas, duraciones, tamaños y URLs de error son ficticios.

```csv
doc_id,source_url,final_url,status,http_status,fetched_at,elapsed_ms,bytes,html_path,sha256,error
0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,ok,200,2026-12-30T18:00:00Z,185,50000,data/raw/books/0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef.html,fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210,
abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/libro-inexistente-ejemplo_0000/index.html,failed,404,2026-12-30T18:00:02Z,120,,,,HTTP 404 Not Found
89abcdef0123456789abcdef0123456789abcdef0123456789abcdef01234567,https://books.toscrape.com/catalogue/libro-timeout-ejemplo_0000/index.html,,failed,,2026-12-30T18:01:14Z,15000,,,,Timeout tras 15 s (4 intentos)
00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,https://books.toscrape.com/catalogue/recurso-no-html-ejemplo_0000/index.html,failed,200,2026-12-30T18:01:16Z,140,,,,Content-Type no válido: application/pdf
```

- **Fila 1 (`ok`):** todas las columnas de archivo (`bytes`, `html_path`, `sha256`) están pobladas y `error` queda vacío (coma final).
- **Fila 2 (`HTTP 404`):** hubo respuesta HTTP (`final_url` y `http_status=404` presentes), pero `bytes`, `html_path` y `sha256` quedan vacíos porque la página de error no se almacena.
- **Fila 3 (`timeout`):** no se recibió respuesta HTTP completa, por lo que `final_url` y `http_status` quedan vacíos además de los campos del archivo.
- **Fila 4 (no HTML con `HTTP 200`):** ilustra por qué `http_status=200` por sí solo no equivale a éxito; `status` es `failed` y no se guarda archivo.

### Relación entre `urls.csv`, `crawl_log.csv` y el HTML local

- **Clave común (`doc_id`):** `urls.csv` actúa como maestro de URLs únicas descubiertas por M1 (`doc_id` único y obligatorio). `crawl_log.csv` referencia cada `doc_id` mediante la misma clave, copiando además `source_url` para trazabilidad.
- **Asociación con el archivo en disco:** para todo registro válido (`status=ok`), `html_path` sigue la convención `data/raw/books/{doc_id}.html`, `bytes` coincide con el tamaño en bytes del archivo y `sha256` coincide con la huella de esos mismos bytes originales.
- **Cardinalidad y reanudación (propuesta):** se recomienda decidir en la especificación de M2 si `crawl_log.csv` mantendrá exactamente una fila actualizada por `doc_id` (1:1, actualizando al reintentar) o un historial *append-only* (1:N, conservando intentos previos y usando el registro más reciente por `fetched_at` para calcular cobertura y decidir si se reanuda).
- **Integridad previa a M3/M4:** los extractores deben procesar únicamente los `doc_id` presentes en `urls.csv` cuya entrada en `crawl_log.csv` valide `status=ok`, existencia del archivo en `html_path` y coincidencia de `sha256`. Ningún `doc_id` de `crawl_log.csv` debe ser ajeno al manifiesto `urls.csv`.
  
## Seguimiento de la orden 0

### Murillo · Registro de M2

- [x] Definir el esquema de `crawl_log.csv` según la sección 7 del enunciado, con tipos, nulos, estados HTTP y ejemplos de éxito y fallo.
- [x] Documentar la relación entre `doc_id`, el archivo HTML local, su ruta, tamaño y huella SHA-256.

### Contrato entre M1 y M2

- [x] Usar direcciones absolutas normalizadas, identificar cada ficha por el SHA-256 de su URL y conservar la primera aparición.
- [x] Fijar las cuatro columnas de `data/processed/urls.csv`, la codificación UTF-8, el separador de coma y la fecha `discovered_at` en ISO 8601 UTC.
- [ ] Chicaiza y Murillo deben precisar cómo tratar rutas equivalentes, barras finales y parámetros significativos antes de calcular el identificador. Confirmar la codificación de la URL para el cálculo y si se representará el resultado con 64 caracteres hexadecimales en minúsculas.
- [ ] Acordar la representación de UTC en `discovered_at` y `fetched_at`.
- [ ] Durante la integración de M1 y M2, validar con un manifiesto pequeño que M2 interpreta las cuatro columnas y conserva los identificadores.

### Decisiones para la especificación de M2

- [ ] Murillo y Chicaiza deben confirmar la ruta de `crawl_log.csv`, los valores de `status` y cómo registrar una ficha omitida al reanudar sin perder su estado de validez.
- [ ] Elegir entre una fila por documento con historial de fallos separado o varias filas por documento. Definir qué registro determina la cobertura y cómo se conservan los fallos anteriores.
- [ ] Precisar si `elapsed_ms` corresponde al último intento o al ciclo completo con sus esperas.
