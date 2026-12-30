# Arquitectura

## Alcance y recorrido de los datos

El proyecto estudiará cómo influye la representación de un libro en su recuperación. La única fuente será [Books to Scrape](https://books.toscrape.com/). El catálogo anuncia 1.000 libros en 50 páginas. La exploración inicial cubre tres páginas del catálogo y cinco fichas. El recuento de fichas únicas se obtendrá al ejecutar M1.

M1 descubrirá las direcciones de las fichas y conservará las páginas del catálogo. M2 leerá el [manifiesto de M1](data_dictionary.md#manifiesto-de-m1) y guardará los HTML originales. A partir de ese momento, los experimentos trabajarán con las copias locales. De las portadas solo se registrará la URL.

M3 procesará todas las fichas válidas y M4 trabajará sobre la muestra fija de 50. M5 comparará los dos extractores con la referencia humana. En paralelo, M6 construirá los corpus que M7 usará para buscar. M8 comparará los rankings con los juicios de relevancia acordados por ambos integrantes.

## Módulos previstos

| Módulo | Archivo en src | Entrada principal | Salida prevista |
|---|---|---|---|
| [M1](specifications/M1-crawler.md) | crawler.py | Catálogo | HTML del catálogo, `crawl_summary.json` y `urls.csv` o `urls.partial.csv` según el resultado |
| M2 | downloader.py | urls.csv | HTML y crawl_log.csv |
| M3 | classical_scraper.py | HTML locales | books_classical.csv |
| M4 | llm_scraper.py | HTML de la muestra | books_llm.csv, evidencias e inferencias |
| M5 | validation.py | Extracciones y referencia humana | Métricas de calidad y robustez |
| M6 | corpus.py | HTML, extracción clásica e inferencias | A, B, A50, B50 y C50 |
| M7 | retrieval.py | Corpus y consultas | Rankings |
| M8 | evaluation.py | Rankings y juicios humanos | Precision@5 y NDCG@10 |

## Exploración del sitio · Chicaiza

### Entrega de M1 a M2

Las capturas de `data/raw/catalogue/` se numeran desde `page-001.html` para la portada según el orden de visita. El [resumen de M1](specifications/M1-crawler.md#campos-del-resumen) vincula cada nombre con su URL. M2 mantiene `data/raw/books/{doc_id}.html` para sus fichas.

Un recorrido confirmado hasta el final produce `data/processed/urls.csv` aunque el total difiera de 1.000. Si el recorrido se interrumpe, M1 conserva el manifiesto anterior y genera `urls.partial.csv` para diagnóstico. Consultar `data/processed/crawl_summary.json` antes de entregar los datos a M2 para evitar confundir una captura anterior con la actual. El parcial queda fuera de la lectura automática.

### Catálogo y paginación

En los HTML de las tres páginas examinadas, cada tarjeta de libro contiene un enlace de ficha. La tabla recoge el recuento de esos enlaces y el valor literal del atributo `href` del botón de avance.

| Página inspeccionada | Indicador visible | Enlaces de ficha | Destino de «next» |
|---|---|---:|---|
| [Portada](https://books.toscrape.com/) | Page 1 of 50 | 20 | `catalogue/page-2.html` |
| [Página 2](https://books.toscrape.com/catalogue/page-2.html) | Page 2 of 50 | 20 | `page-3.html` |
| [Página 50](https://books.toscrape.com/catalogue/page-50.html) | Page 50 of 50 | 20 | Ausente |

La ruta depende de la página que contiene el enlace. Desde la portada, `catalogue/page-2.html` conduce a `https://books.toscrape.com/catalogue/page-2.html`. Desde esa segunda página, `page-3.html` conduce a `https://books.toscrape.com/catalogue/page-3.html`. Si se usara siempre la portada como base, se perdería el directorio `catalogue/` en el segundo salto. Lo mismo ocurre con las fichas. En la página 2, la ruta de *In Her Wake* es `in-her-wake_980/index.html`.

### Recorrido previsto para M1

1. Iniciar la cola de páginas pendientes con la portada. Mantener por separado las páginas ya visitadas y las fichas únicas descubiertas.
2. Conservar el HTML de cada página del catálogo y leer los enlaces de las tarjetas mediante los [selectores de M1](data_dictionary.md#selectores-de-m1).
3. Resolver las rutas respecto a la URL de la página actual. Descartar fragmentos, conservar parámetros significativos y comprobar el dominio y el tipo de destino. Excluir imágenes, enlaces externos y páginas de categorías.
4. Registrar cada ficha una vez en `urls.csv` y contabilizar los duplicados. Dejar la descarga del contenido individual a M2.
5. Encolar el enlace siguiente solo si apunta a una página de catálogo aún pendiente de visitar y no está ya en la cola. Si falta, contrastar el indicador de página con el total anunciado. Una ausencia prematura requiere investigación.
6. Finalizar al vaciarse la cola. Informar páginas recorridas, fichas únicas, duplicados y errores. Justificar cualquier diferencia frente a las 1.000 fichas anunciadas.

### Catálogo frente a ficha individual

En la portada, el texto visible de la primera tarjeta es `A Light in the ...` y su atributo `title` contiene `A Light in the Attic`. La ficha muestra el título completo en el encabezado. La tarjeta indica disponibilidad general y la ficha precisa las unidades. La ficha también aporta el UPC, la categoría específica, la descripción, el desglose del precio y el número de reseñas.

| Ficha inspeccionada | Categoría | UPC | Precio con impuestos | Estrellas | Unidades |
|---|---|---|---:|---:|---:|
| [A Light in the Attic](https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html) | Poetry | `a897fe39b1053632` | £51.77 | 3 | 22 |
| [Tipping the Velvet](https://books.toscrape.com/catalogue/tipping-the-velvet_999/index.html) | Historical Fiction | `90fa61229261140a` | £53.74 | 1 | 20 |
| [Soumission](https://books.toscrape.com/catalogue/soumission_998/index.html) | Fiction | `6957f44c3847a760` | £50.10 | 1 | 20 |
| [Sharp Objects](https://books.toscrape.com/catalogue/sharp-objects_997/index.html) | Mystery | `e00eb4fd7b871a48` | £47.82 | 4 | 20 |
| [Sapiens: A Brief History of Humankind](https://books.toscrape.com/catalogue/sapiens-a-brief-history-of-humankind_996/index.html) | History | `4165285e1663650f` | £54.23 | 5 | 20 |

### HTML recibido y DOM

El HTML recibido es el documento que devuelve el servidor. El DOM es el árbol de elementos que el navegador construye al interpretarlo. JavaScript puede modificar ese árbol después de la carga.

Se compararon los HTML originales con el DOM generado por Microsoft Edge al abrir las cinco copias locales sin recursos externos. Coincidieron el título, la categoría, el UPC, la descripción, el importe con su símbolo monetario, la clase de valoración, la disponibilidad, las reseñas y la ruta de la imagen. Los [selectores de las fichas](data_dictionary.md#selectores-de-las-fichas) permiten localizar estos datos en el HTML recibido sin ejecutar JavaScript.

En la [revisión del PR #2](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/2#pullrequestreview-6555020457), Murillo verificó además los selectores en *In Her Wake* y comparó el código fuente de *Soumission* con el DOM en vivo en la pestaña Elementos. Coincidieron la estructura de la descripción y los campos principales.

El 30 de diciembre de 2026 se repitió la comparación desde el equipo de Chicaiza mediante una inspección automatizada de las cinco fichas en línea. Los diez atributos coincidieron en cada página entre la respuesta HTTP y el DOM tras la carga con JavaScript habilitado. Para estas fichas se puede extraer la información directamente del HTML. El [registro de la comprobación](review_log.md#contraste-del-dom-en-vivo) detalla el procedimiento y sus límites. El navegador se usó solo para la inspección inicial.

## Acceso y descarga · Murillo

Esta sección documenta las políticas de acceso, adquisición, manejo de errores, almacenamiento y cobertura aplicables al futuro módulo M2 (y en lo común de acceso y pausas, también a M1). Todavía no se implementa código ni se ejecuta la descarga del catálogo.

### Convenciones acordadas para M1 y M2

El [PR #3](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/3) recoge las convenciones compartidas. El [manifiesto de M1](data_dictionary.md#manifiesto-de-m1) detalla las cuatro columnas que recibirá M2.

- `doc_id` será el SHA-256 de la URL normalizada codificada en UTF-8, expresado con 64 dígitos hexadecimales en minúsculas.
- Manifiesto de entrada en `data/processed/urls.csv`.
- CSV en UTF-8 sin BOM con separador de coma y formato RFC 4180.
- Fechas ISO 8601 en UTC con sufijo `Z`. El instante de descubrimiento se llama `discovered_at`.
- Resolver enlaces relativos, convertir el dominio a minúsculas y quitar el fragmento. Conservar la ruta, incluidas sus mayúsculas y barras finales, y los parámetros significativos. Conservar la primera aparición de cada URL normalizada.
- HTML del catálogo en `data/raw/catalogue/` y fichas individuales en `data/raw/books/` con nombre `{doc_id}.html`.
- Pausa mínima de 1 segundo entre solicitudes, 5 segundos para conectar, 15 segundos de espera de lectura y hasta 3 reintentos adicionales.

Tras el PR #3, el equipo concretó los tiempos de conexión y lectura y acordó conservar el historial de adquisición en `data/processed/crawl_log.csv`. El [diccionario de datos](data_dictionary.md#decisiones-para-la-especificación-de-m2) describe las reglas por intento.

### Política de acceso al sitio web

- **Inspección de `robots.txt`:** se consultó independientemente `https://books.toscrape.com/robots.txt` mediante `curl.exe -i` el 30 de diciembre de 2026 (`03:24:31 GMT`).
- **Respuesta obtenida e interpretación:** el servidor (`nginx/1.21.6`) devolvió `HTTP/1.1 404 Not Found` con `Content-Type: text/html` y `Content-Length: 153` (coincidente con la comprobación previa de Chicaiza). La ausencia de `robots.txt` significa que el sitio no publica directivas de exclusión `Disallow`/`Crawl-delay`, pero **no** habilita descargas agresivas ni masivas; siguen vigentes las reglas del curso y del enunciado.
- **Indicaciones del sitio y dominio permitido:** *Books to Scrape* es una librería de demostración (*Sandbox* en el `<title>` de sus fichas) destinada a practicar scraping. El único host permitido es `https://books.toscrape.com/`. Todo enlace hacia otro dominio o subdominio queda excluido.
- **Frecuencia y restricciones de navegación:** mínimo 1 segundo entre solicitudes consecutivas del equipo al mismo host (o una pausa mayor si el servidor o el profesor lo indican). Solo se recorren páginas del catálogo (M1) y fichas individuales listadas en `urls.csv` (M2). No se descargan imágenes (solo se registra su URL en M3/M4), no se recorren páginas de categorías innecesarias y no se utiliza automatización de navegador.
- **Prevención de sobrecarga del servidor:** realizar una única captura compartida del corpus (verificada mediante SHA-256), trabajar todos los experimentos posteriores sobre copias locales y evitar ejecuciones paralelas desde ambos equipos contra el sitio remoto. Como referencia, solo las pausas de 1 segundo suman ~16,7 minutos para 1.000 fichas en M2 (999 intervalos) y ~17,5 minutos considerando también las 50 páginas del catálogo en M1.

### Política de solicitudes HTTP

- **Solicitudes secuenciales:** un solo hilo y una sola petición en curso a la vez mediante sesión HTTP reutilizable (`requests.Session`). Sin paralelismo ni descargas simultáneas entre Chicaiza y Murillo.
- **Pausa mínima:** esperar al menos 1 segundo tras cada solicitud saliente (incluidos reintentos). Si el encabezado `Retry-After` exige más tiempo, prevalece el valor mayor.
- **Timeout.** Usar `timeout=(5, 15)` en Requests. El primer valor limita la espera de conexión y el segundo la espera entre datos durante la lectura. La duración total de la descarga puede superar los 15 segundos.
- **Reintentos.** Para fallos transitorios como HTTP 429, 500, 503, tiempo de espera agotado o errores de conexión, realizar hasta tres reintentos después de la petición inicial. Esperar 2, 4 y 8 segundos respectivamente, con un máximo de cuatro intentos. No reintentar HTTP 404 ni respuestas de tipo distinto de HTML.
- **Respeto de `Retry-After`:** cuando el servidor incluya `Retry-After` (en segundos o fecha HTTP-date), esperar al menos ese intervalo antes de reintentar. Si el valor supera un umbral razonable (por definir en la especificación de M2) o aparecen respuestas `429` consecutivas, detener la ejecución y registrar el motivo; no intentar eludir bloqueos.
- **Coordinación.** M1 y M2 enviarán `User-Agent: WebScrapping_IR-academic/1.0`. Coordinar el horario de la captura y compartir los HTML con su manifiesto y registro.

### Manejo de errores

En ningún caso M2 guardará páginas de error como fichas válidas ni detendrá todo el lote por un fallo puntual (salvo señales de bloqueo o errores graves de escritura/entorno).

| Situación | Reintentable | Acción en M2 | Registro en `crawl_log.csv` |
|---|---|---|---|
| `HTTP 200` (con HTML válido) | No | Validar `Content-Type` HTML, cuerpo no vacío y escritura en `data/raw/books/{doc_id}.html`. | Estado de éxito, `http_status=200`, `bytes`, `html_path`, `sha256` y `error` vacío. |
| `HTTP 404` | No | No guardar el cuerpo como libro válido; registrar y continuar con la siguiente URL. | Estado de fallo, `http_status=404`, `html_path` y `sha256` vacíos, detalle en `error`. |
| `HTTP 429` | Sí (hasta 3) | Respetar `Retry-After` si existe; si no, espera creciente. Si persiste o se repite en varias URLs seguidas, detener o reducir la descarga. | Si falla tras agotar intentos, estado de fallo, `http_status=429`, causa en `error`. |
| `HTTP 500` | Sí (hasta 3) | Tratar como error transitorio del servidor; aplicar espera creciente y respetar `Retry-After` si aparece. No guardar el cuerpo como libro. | Estado de fallo, `http_status=500`, detalle en `error` si persiste. |
| `HTTP 503` | Sí (hasta 3) | Tratar como indisponibilidad temporal; respetar `Retry-After` cuando venga en la respuesta y aplicar espera creciente. | Estado de fallo, `http_status=503`, detalle en `error` si persiste. |
| Tiempo de espera de conexión o lectura agotado | Sí (hasta 3) | Reintentar con espera creciente sin guardar archivo parcial. | Estado de fallo, `http_status` vacío si no hubo respuesta completa, detalle en `error`. |
| Error de conexión (DNS, socket, TLS) | Sí (hasta 3) | Reintentar con espera creciente; si falla de forma reiterada por pérdida de red, detener para reanudar luego. | Estado de fallo, `http_status` vacío, excepción resumida en `error`. |
| Contenido no HTML | No | Comprobar `Content-Type` (esperado `text/html` o `application/xhtml+xml`). Si llega PDF, imagen, JSON u otro tipo, descartar sin guardar ni reintentar. | Estado de fallo, `http_status` real (p. ej. `200`), `html_path` y `sha256` vacíos, motivo en `error`. |
| Fallo de escritura en disco | No | Eliminar cualquier archivo temporal incompleto y no marcar la ficha como válida. Ante falta de espacio o permisos, abortar la ejecución para evitar perder registros. | Estado de fallo, `http_status` recibido si aplica, `html_path` y `sha256` vacíos, detalle de E/S en `error`. |

La comprobación del `404` de `robots.txt` confirma por qué no basta revisar `Content-Type`: esa página de error también responde con `Content-Type: text/html`. M2 debe validar **primero** `HTTP 200` y **después** el tipo de contenido.

### Estrategia de almacenamiento

- **Conservación de bytes originales:** guardar directamente `resp.content` en modo binario (`"wb"`), sin recodificar el texto ni reformatear el HTML. En las inspecciones de *Books to Scrape* se observó que el servidor envía `Content-Type: text/html` sin `charset` (por lo que `requests` infiere `ISO-8859-1`), mientras que fichas como *Soumission* declaran `<meta http-equiv="content-type" content="text/html; charset=UTF-8" />`. Conservar los bytes evita *mojibake* (`£`, `nôtre`, `s’engage`, `…`, `’`) y permite que M3/M4 lean siempre desde la fuente original.
- **Organización de directorios:** las páginas del catálogo generadas por M1 se almacenarán en `data/raw/catalogue/` y las fichas individuales adquiridas por M2 en `data/raw/books/`. Ambos directorios permanecen fuera de los experimentos remotos una vez hecha la captura.
- **Asociación mediante `doc_id`:** cada ficha se nombra `{doc_id}.html` (SHA-256 de la URL normalizada, 64 caracteres hexadecimales en minúsculas). Esto evita nombres duplicados, caracteres inválidos en Windows (como `:`) y acoplamiento al UPC (`book_id`) o al título.
- **Validación de archivos descargados:** antes de aceptar una ficha como válida, comprobar `http_status == 200`, `Content-Type` HTML, tamaño mayor que 0 bytes y escritura completada sin errores. Escribir en un archivo temporal `.tmp` del mismo directorio, validar el contenido y sustituir atómicamente el destino `{doc_id}.html` antes de registrar el éxito.
- **Integridad mediante SHA-256:** tras guardar (o validar) los bytes del HTML, calcular su hash SHA-256 y registrarlo en la columna `sha256` de `crawl_log.csv` (distinto del `doc_id`, que se calcula sobre la URL). Al compartir la captura o reanudar, comparar `sha256` y tamaño en bytes detecta archivos corruptos o truncados.
- **Reanudación.** Leer `data/processed/urls.csv` y consultar el historial de `data/processed/crawl_log.csv`. Si una descarga previa válida conserva su tamaño y SHA-256 en disco, registrar `skipped` con la referencia al archivo verificado y evitar la solicitud, salvo actualización explícita. Si falta el archivo o no coincide la huella, volver a descargarlo.
- **Historial.** Añadir una fila por intento, conservando los fallos aunque un intento posterior tenga éxito. Registrar también las omisiones verificadas. El [diccionario de datos](data_dictionary.md) detalla los once campos.

### Cobertura de adquisición

Para evaluar qué proporción del manifiesto logró obtenerse con éxito se empleará:

$$\text{Cobertura} = \frac{\text{fichas válidas adquiridas}}{\text{URLs únicas descubiertas}}$$

- **Numerador:** cantidad de `doc_id` únicos de `urls.csv` que cuentan con registro de descarga válida en `crawl_log.csv` y archivo existente e íntegro en `data/raw/books/{doc_id}.html`.
- **Denominador:** total de URLs únicas descubiertas por M1 en `data/processed/urls.csv` (si el denominador es `0`, la métrica no está definida y debe reportarse el error de manifiesto vacío).
- **Importancia:** permite detectar pérdidas silenciosas antes de ejecutar M3, M4, M6 y M8. Una cobertura baja puede sesgar el corpus (p. ej., dejando fuera ciertas categorías o páginas finales) y distorsionar las comparaciones de extracción y recuperación.
- **Cómo interpretar los resultados:**
  - **Cobertura = 1,00 (100 %):** todas las URLs del manifiesto cuentan con HTML válido e íntegro; aún debe contrastarse el denominador frente a las 1.000 fichas anunciadas por el sitio para confirmar que M1 recorrió las 50 páginas.
  - **Cobertura < 1,00:** existen fichas faltantes por `404`, `429`, `5xx`, timeouts, respuestas no HTML o fallos de escritura. Deben desglosarse las causas usando `crawl_log.csv`, reintentar los errores transitorios en una nueva pasada reanudable y documentar el impacto sobre las conclusiones si alguna ficha resulta irrecuperable.

## Seguimiento de la orden 0

### Murillo · Acceso y descarga

- [x] Documentar las indicaciones del sitio y el resultado de consultar `robots.txt`.
- [x] Proponer la política de solicitudes, pausas, tiempos de espera, reintentos y tratamiento de estados HTTP.
- [x] Describir cómo M2 verificará, almacenará y reanudará las descargas, y cómo calculará la cobertura.

### Chicaiza y Murillo · Revisión conjunta

- [x] Registrar el contraste automatizado de cinco fichas y las verificaciones manuales de [Chicaiza y Murillo](review_log.md#contraste-del-dom-en-vivo).
- [x] Registrar la política común de acceso secuencial, la pausa mínima, el tiempo de espera de referencia y el máximo de reintentos.
- [x] Registrar el identificador, el formato del manifiesto y las rutas acordadas para el catálogo y las fichas.
- [x] Acordar la normalización de URL, la representación de `doc_id` y las fechas UTC del [contrato entre M1 y M2](data_dictionary.md#contrato-entre-m1-y-m2).

### Decisiones para las especificaciones

- [x] **M1 y M2.** Adoptar el identificador HTTP del proyecto, los tiempos de conexión y lectura y los reintentos con espera creciente y respeto de `Retry-After`.
- [x] **M2.** Adoptar la escritura atómica con `.tmp` y el [historial por intento](data_dictionary.md#decisiones-para-la-especificación-de-m2).
