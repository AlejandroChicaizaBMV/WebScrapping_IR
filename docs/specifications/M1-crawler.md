# M1 · Descubrimiento de fichas del catálogo

**Responsable: Chicaiza. Revisor: Murillo.** Esta revisión incorpora las precisiones de Murillo sobre la captura, el resumen y la entrega a M2. Se apoya en la [arquitectura acordada](../architecture.md#convenciones-acordadas-para-m1-y-m2) y el [diccionario de datos](../data_dictionary.md#manifiesto-de-m1).

## 1. Propósito y alcance

Partir de la [portada de Books to Scrape](https://books.toscrape.com/), seguir la paginación real y entregar a M2 una dirección por ficha. M1 descarga únicamente páginas del catálogo. M2 leerá el manifiesto y descargará las fichas individuales. Los identificadores numéricos de los enlaces no se utilizarán para fabricar URL.

El sitio anuncia 50 páginas y 1.000 fichas. Esas cifras sirven para detectar diferencias al final del recorrido. La condición de terminación depende de los enlaces descubiertos.

## 2. Entradas, salidas e interfaz con M2

| Elemento | Tipo y ubicación | Regla |
|---|---|---|
| Entrada | URL inicial absoluta `https://books.toscrape.com/` | En pruebas, simular las respuestas de esa URL y de las páginas enlazadas. |
| Captura del catálogo | `data/raw/catalogue/page-001.html`, `page-002.html`, … | Guardar los bytes originales de cada página válida (`resp.content`) sin recodificar. Numerar desde 1 por orden de visita, con tres dígitos como mínimo. La portada ocupa el 001 y los reintentos conservan su número. |
| Manifiesto completo | `data/processed/urls.csv` | Única entrada automática de M2. Una fila por URL normalizada en orden de descubrimiento. |
| Manifiesto parcial | `data/processed/urls.partial.csv` | Resultado de diagnóstico de un recorrido incompleto. M2 nunca lo usa como respaldo automático, aunque falte `urls.csv`. |
| Resumen | `data/processed/crawl_summary.json` | JSON en UTF-8 sin BOM para identificar la salida de esta ejecución, explicar los recuentos y relacionar cada captura con su página. |

La numeración solo se aplica al catálogo. Las fichas de M2 permanecen en `data/raw/books/{doc_id}.html`. Los dos manifiestos siguen RFC 4180, con codificación UTF-8 sin BOM, separador de coma y la misma cabecera. Si falla la portada, el parcial solo tendrá la cabecera cuando sea posible escribirlo.

### Columnas de ambos manifiestos

| Columna en orden | Tipo | Regla de construcción |
|---|---|---|
| `doc_id` | Texto de 64 dígitos hexadecimales en minúsculas | SHA-256 de los bytes UTF-8 de `source_url`. M2 conserva este valor. |
| `source_url` | Texto | Dirección absoluta normalizada de la ficha. |
| `catalogue_url` | Texto | Dirección absoluta de la primera página que enlazó la ficha. |
| `discovered_at` | Fecha y hora ISO 8601 UTC | Instante de la primera detección, con sufijo `Z`. |

Un duplicado posterior conserva intactos los cuatro campos originales. El UPC se obtiene en la extracción, cuando ya se dispone de la ficha.

### Cómo decidir qué archivo publicar

| Situación | Estado | Acción |
|---|---|---|
| Se llega al final confirmado y no quedan fallos de recorrido sin resolver. | `complete` | Publicar `urls.csv`, incluso si hay más o menos de 1.000 fichas. Explicar la diferencia en el resumen. |
| Una página necesaria falla tras los reintentos, ocurre una excepción o el recorrido se detiene sin confirmar el final. | `partial` | Escribir `urls.partial.csv` y conservar intacto el `urls.csv` anterior, si existe. Registrar su coexistencia en el resumen. |

Escribir el CSV en un archivo `.tmp` del mismo directorio, cerrar, verificar cabecera, filas y unicidad, y después sustituir atómicamente el destino elegido. Ante un fallo de escritura, preservar el último manifiesto válido, informar del error y evitar atribuir a esta ejecución un archivo que no se publicó. Si tampoco puede guardarse el resumen, informar por la salida de error.

Antes de entregar una ejecución a M2, comprobar que el resumen indica `complete` y señala `data/processed/urls.csv`. Un archivo completo antiguo puede seguir en disco tras una ejecución parcial.

### Campos del resumen

| Campo | Tipo y significado |
|---|---|
| `status` | Texto, `complete` o `partial`. |
| `started_at`, `finished_at` | Fechas de inicio y fin en UTC, ISO 8601 con sufijo `Z`. |
| `output_manifest` | Ruta relativa del CSV publicado en esta ejecución. Usar `null` si no se logró publicar ninguno. |
| `previous_complete_preserved` | Booleano. Verdadero cuando una ejecución parcial conserva un `urls.csv` anterior. |
| `pages_visited`, `pages_failed` | Contadores de páginas distintas intentadas y, de ellas, las que finalmente fallaron. Cada página se cuenta una vez aunque haya reintentos. |
| `raw_urls` | Total de tarjetas `article.product_pod` procesadas antes de validar sus enlaces. Cada tarjeta aporta un candidato, incluso si carece de `href`. |
| `unique_urls`, `duplicates_discarded` | Primeras apariciones de URL de ficha admitidas y repeticiones posteriores de esas mismas URL normalizadas. |
| `invalid_links` | Tarjetas sin enlace de título, con `href` ausente, vacío, compuesto solo por un fragmento o imposible de resolver como URL válida. |
| `out_of_scope` | Tarjetas con destino interpretable pero excluido por dominio, esquema o tipo de recurso. |
| `cycles_avoided` | Regresos evitados a páginas del catálogo ya visitadas. Los enlaces de paginación y las redirecciones se registran por separado de las tarjetas. |
| `errors` | Lista de incidencias con URL, motivo y estado HTTP cuando exista. Distinguir fallos recuperados de fallos definitivos. |
| `catalogue_pages` | Lista de pares `file` y `catalogue_url` por página guardada. Los fallos sin captura se explican en `errors`. |
| `count_note` | Explicación de cualquier diferencia frente a las 1.000 fichas anunciadas. Usar `null` si no hay diferencia. Si se desconoce la causa, describir la evidencia disponible. |

## 3. Recorrido, restricciones y errores

### Antes de comenzar

- Usar Python 3.11 y las dependencias del repositorio. Comprobar permisos de escritura y coordinar la captura con Murillo. Las pruebas deben funcionar sin red.
- Aplicar la [política HTTP](../architecture.md#política-de-solicitudes-http). Mantener una sola solicitud en curso, pausa mínima de un segundo, `User-Agent: WebScrapping_IR-academic/1.0` y tiempos de conexión y lectura de 5 y 15 segundos respectivamente.

### Algoritmo

1. Colocar la portada en una cola. Mantener un conjunto de páginas ya visitadas y un registro independiente de fichas únicas. El primero evita ciclos de navegación y el segundo evita duplicar libros.
2. Retirar la siguiente página de la cola y marcarla como visitada. Resolver los reintentos dentro de la misma visita. Validar el estado HTTP 200, el contenido HTML y la estructura de catálogo antes de guardar los bytes.
3. Recorrer las tarjetas `article.product_pod` en orden. Incrementar `raw_urls` una vez por tarjeta y examinar su primer `h3 a`. Ante un enlace inválido, incrementar solo `invalid_links` como clasificación, registrar la página y la posición de la tarjeta en `errors` y pasar a la siguiente. Resolver las rutas relativas respecto a la página actual. Pasar el dominio a minúsculas, retirar el fragmento y conservar la ruta, las barras finales y los parámetros significativos.
4. Aceptar solo fichas del dominio exacto `books.toscrape.com` dentro del catálogo. Si el destino es una imagen, categoría, subdominio, enlace externo o usa un esquema ajeno a HTTP o HTTPS, incrementar `out_of_scope` y pasar a la siguiente tarjeta. Validar también cada destino de navegación antes de solicitarlo, incluidas las redirecciones.
5. Si la ficha es nueva, registrar los cuatro campos e incrementar `unique_urls`. Si ya aparece en el registro, incrementar únicamente `duplicates_discarded`.
6. Examinar `li.next a[href]`. Resolver su destino respecto a la página actual y encolarlo solo si pertenece a la paginación del catálogo y no está en la cola ni entre los visitados. Contrastar la ausencia de enlace con `li.current`.
7. Al vaciarse la cola, confirmar que se llegó a la última página mediante `li.current` y la ausencia de `next`. Si el indicador falta o es contradictorio, registrar la incertidumbre y clasificar el recorrido como parcial. Una petición recuperada por reintento no impide un cierre completo.
8. Verificar en ejecuciones completas y parciales que `raw_urls == unique_urls + duplicates_discarded + out_of_scope + invalid_links`. Cada tarjeta pertenece a una sola categoría. Las incidencias de navegación van a `errors` y, si hay un ciclo, a `cycles_avoided`. El número de filas de datos del manifiesto debe coincidir con `unique_urls`.

Ejemplo de control con seis tarjetas: tres fichas únicas, una repetida, una externa y una sin `href` dan `6 = 3 + 1 + 1 + 1`. Un enlace «siguiente» externo adicional impide completar el recorrido, pero no altera estos cinco contadores.

### Umbrales de parada

M1 aplica los mismos límites que M2. Evaluarlos antes de esperar o emitir otra solicitud. Al activarse uno, registrar el motivo en `errors`, detener la ejecución y aplicar la política de salida `partial`.

| Condición | Acción |
|---|---|
| `Retry-After` superior a 60 segundos | Aplicar a HTTP 429, 500 y 503 y a redirecciones permitidas (301, 302, 303, 307 y 308) tras validar el destino, los ciclos y el límite de saltos. Interpretar segundos o fecha HTTP. Si supera 60 segundos, detenerse antes de esperar o enviar otra solicitud. Si indica exactamente 60 segundos y procede otra solicitud, esperar al menos 60 segundos. |
| Tres respuestas HTTP 429 consecutivas | Detenerse en la tercera, aunque quede un reintento. Reiniciar el contador al recibir otro código HTTP. |
| Cinco errores de conexión consecutivos | Contar `requests.ConnectionError` en toda la ejecución, excluyendo `ConnectTimeout`, y reiniciar al recibir cualquier respuesta HTTP. Detenerse en el quinto error. |

El límite por página sigue siendo de cuatro intentos en total. En una paginación lineal, si una página falla cuatro veces y no hay otra pendiente, M1 termina como `partial` sin emitir una quinta solicitud. El umbral global de cinco se comprueba de forma aislada.

### Tratamiento de errores

| Caso | Resultado esperado |
|---|---|
| HTTP 404, contenido no HTML o página vacía | Registrar la causa sin reintentar ni aceptar el contenido como catálogo válido. |
| HTTP 429, 500, 503, tiempo agotado o conexión interrumpida | Hasta tres reintentos adicionales con esperas de 2, 4 y 8 segundos. Aplicar primero los umbrales de parada y, si procede reintentar, respetar la mayor espera entre la pausa mínima, la espera creciente y `Retry-After`. |
| Tarjeta sin enlace válido | Registrar la incidencia y continuar con las demás tarjetas. |
| Ciclo, siguiente fuera de alcance, paginación ausente antes del final o estructura inesperada | Evitar nuevas solicitudes a destinos rechazados y señalar recorrido incompleto. |
| Fallo de escritura | Informar la ruta y el error. No presentar el resultado como una captura completa. |

## 4. Ejemplo reproducible sin red

Se han preparado dos páginas sintéticas con enlaces observados durante la exploración. Simular HTTP 200 y un reloj fijo en `2026-12-30T18:00:00Z`. Esa fecha es ilustrativa.

| URL simulada | Respuesta local | Resultado |
|---|---|---|
| `https://books.toscrape.com/` | [index.html](../../tests/fixtures/catalogue/index.html) | Dos fichas nuevas y un enlace relativo a la página 2. |
| `https://books.toscrape.com/catalogue/page-2.html` | [page-2.html](../../tests/fixtures/catalogue/page-2.html) | *Soumission* aparece de nuevo con un fragmento. *In Her Wake* es una ficha nueva. Fin del catálogo. |

**Salida esperada.** Dos solicitudes, dos páginas procesadas, cuatro enlaces válidos, tres fichas únicas, un duplicado y cero errores. La fila de *Soumission* conserva la portada como origen. No se solicita ninguna ficha.

El [CSV esperado](../../tests/fixtures/catalogue/expected_urls.csv) sirve para comparar la salida de M1 y como entrada simulada para M2. Murillo puede leer sus tres filas con las respuestas HTTP simuladas de su módulo sin esperar al rastreo real.

Ejemplo de resumen esperado con el reloj fijo de la prueba:

```json
{
  "status": "complete",
  "started_at": "2026-12-30T18:00:00Z",
  "finished_at": "2026-12-30T18:00:00Z",
  "output_manifest": "data/processed/urls.csv",
  "previous_complete_preserved": false,
  "pages_visited": 2,
  "pages_failed": 0,
  "raw_urls": 4,
  "unique_urls": 3,
  "duplicates_discarded": 1,
  "invalid_links": 0,
  "out_of_scope": 0,
  "cycles_avoided": 0,
  "errors": [],
  "catalogue_pages": [
    {"file": "page-001.html", "catalogue_url": "https://books.toscrape.com/"},
    {"file": "page-002.html", "catalogue_url": "https://books.toscrape.com/catalogue/page-2.html"}
  ],
  "count_note": "Catálogo sintético de dos páginas y tres fichas únicas para pruebas locales."
}
```

Si la segunda página devuelve un 404 y ya existe un manifiesto completo, el resumen esperado cambia de la siguiente forma. El parcial contiene solo las dos filas de la portada.

```json
{
  "status": "partial",
  "started_at": "2026-12-30T18:00:00Z",
  "finished_at": "2026-12-30T18:00:00Z",
  "output_manifest": "data/processed/urls.partial.csv",
  "previous_complete_preserved": true,
  "pages_visited": 2,
  "pages_failed": 1,
  "raw_urls": 2,
  "unique_urls": 2,
  "duplicates_discarded": 0,
  "invalid_links": 0,
  "out_of_scope": 0,
  "cycles_avoided": 0,
  "errors": [
    {"url": "https://books.toscrape.com/catalogue/page-2.html", "reason": "Not Found", "http_status": 404, "recovered": false}
  ],
  "catalogue_pages": [
    {"file": "page-001.html", "catalogue_url": "https://books.toscrape.com/"}
  ],
  "count_note": "Solo se procesó la portada. El error 404 impidió llegar a la segunda y última página."
}
```

## 5. Criterios de aceptación y pruebas

Chicaiza implementará pruebas con pytest. Murillo aportará casos propios con resultados esperados y autoría identificable. Simular la red, el reloj y las esperas para que las pruebas no contacten el sitio.

| Caso | Preparación | Criterio verificable |
|---|---|---|
| Paginación, duplicado y final normal | Ejemplo de dos páginas | Coinciden las cuatro columnas y los recuentos del ejemplo. Ninguna petición adicional. |
| Identidad estable | Cambiar el orden de tarjetas y repetir con otro reloj | Una misma URL mantiene su `doc_id`. Dos parámetros significativos diferentes conservan identidades distintas. |
| Ciclo | Hacer que la página 2 vuelva a la portada | Dos páginas visitadas como máximo, incidencia de ciclo y fin sin bucle. |
| Enlace externo o categoría | Insertarlos en tarjetas y en el enlace siguiente | No se incluyen en el manifiesto ni se solicitan. Se informa el rechazo. |
| Redirección externa | Respuesta 302 con destino fuera del sitio | No se contacta el destino. Se registra la incidencia. |
| Final prematuro | Quitar el enlace siguiente de la primera página de dos | Se informa que el recorrido quedó incompleto. |
| Fallo definitivo | Simular un 404 y, por separado, un PDF con estado 200 | Una petición por caso, error registrado y ninguna página inválida guardada. |
| Fallo transitorio | Simular tres respuestas 503 y luego 200 | Cuatro solicitudes y esperas de 2, 4 y 8 segundos. Solo se guarda la respuesta válida. |
| Limitación de solicitudes | Simular 429 con `Retry-After: 10` | Espera de al menos diez segundos antes del siguiente intento o detención documentada. |
| Alcance de `Retry-After` | Simular 200, 404 y redirección externa con 120 segundos | Procesar el HTML válido o conservar el motivo del rechazo, sin esperar. |
| Espera en redirecciones | Simular destinos permitidos con 10 y 120 segundos | Respetar 10 segundos antes del salto y detenerse con 120 sin solicitar el destino. |
| Esquemas excluidos | Usar tarjetas con `javascript:`, `mailto:` y `ftp:` | Incrementar solo `out_of_scope` como clasificación y omitir las fichas del manifiesto. |
| Límite de espera | Simular el primer 429 con 60 y 61 segundos, tanto en segundos como en fecha HTTP con reloj fijo | Con 60 se espera antes de reintentar. Con 61 se genera un parcial sin espera ni otra petición. |
| Secuencia de 429 | Simular tres 429 seguidos y, en otra ejecución, 429, 503, 429 y 200 | El primer caso se detiene en la tercera respuesta. En el segundo, el 503 reinicia el contador y se alcanza el 200. |
| Fallos de conexión | Probar el contador global con cuatro y cinco errores, una respuesta intermedia y un `ConnectTimeout`. Simular además una página sin respuesta. | El contador se activa en el quinto error, se reinicia con respuesta HTTP y excluye el timeout. La página aislada agota cuatro intentos y termina como parcial. |
| Clasificación de tarjetas | Usar el ejemplo de seis tarjetas y repetir con enlace ausente, vacío o solo con fragmento. Añadir un enlace de paginación externo. | Se conserva `6 = 3 + 1 + 1 + 1` en cada variante. Se escriben tres filas y la incidencia de navegación se registra aparte. |
| Error de disco | Simular un directorio sin permisos | Se identifica la ruta afectada y se evita publicar un resultado incompleto como definitivo. |
| Captura y trazabilidad | Usar HTML con acentos y comprobar los archivos después de un reintento | Los bytes coinciden exactamente y los nombres 001 y 002 apuntan a las URL correctas en el JSON. |
| Fin confirmado con otro total | Simular dos páginas completas con tres fichas únicas | Estado `complete`, `urls.csv` y explicación en `count_note`. El recuento distinto no provoca un falso fallo. |
| Parcial y manifiesto anterior | Agotar reintentos de la página 2 con un `urls.csv` anterior y repetir sin él | Se publica solo el parcial de cuatro columnas. El CSV anterior conserva sus bytes, si existía. El resumen refleja ambas situaciones y M2 no recibe el parcial por defecto. |
| Interrupción al escribir | Forzar una excepción después de escribir parte del `.tmp` y antes de sustituir el destino | El CSV previo permanece íntegro. El resumen no atribuye a la ejecución un manifiesto que no pudo publicar. |
| Captura del resumen | Leer el JSON de los ejemplos completo y parcial | Validar tipos, fechas, codificación sin BOM, rutas, contadores, errores y correspondencia de los archivos guardados. |

Para la ejecución real, conservar las páginas, el manifiesto y el resumen. Verificar que el recorrido llega a la última página, que todas las URL están dentro del alcance y que no hay filas repetidas ni campos vacíos. Documentar las diferencias frente a las 1.000 fichas anunciadas, aunque el recorrido finalice sin errores HTTP.
