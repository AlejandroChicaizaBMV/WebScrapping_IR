# Web scraping y recuperación de información

Proyecto en Python para comparar la extracción de datos de [Books to Scrape](https://books.toscrape.com/) mediante reglas y modelos de lenguaje, y evaluar su efecto en la búsqueda de libros.

[Enunciado y criterios de evaluación](05_web_scrapping.ipynb)

## Equipo

| Integrante | Desarrolla | Revisa |
|---|---|---|
| A · Chicaiza | M1, M3, M5 y M7 | M2, M4, M6 y M8 |
| B · Murillo | M2, M4, M6 y M8 | M1, M3, M5 y M7 |

Chicaiza prepara el repositorio y las dependencias iniciales. Murillo configura las pruebas, la integración continua y la plantilla de pull requests. Ambos realizan la exploración inicial, las especificaciones, las anotaciones y la revisión cruzada.

## Preparación en Windows

Usar Python 3.11 desde PowerShell en la raíz del repositorio. Crear el entorno solo la primera vez en cada equipo.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

En el editor, seleccionar `.venv\Scripts\python.exe` como intérprete. Los comandos anteriores funcionan sin activar el entorno. Las dependencias iniciales cubren las solicitudes HTTP y la lectura de HTML. Se ampliarán al definir los demás módulos. No hacen falta credenciales en esta fase.

## Estructura

| Ruta | Contenido previsto |
|---|---|
| `docs/` | Arquitectura, diccionario de datos, especificaciones y registro de revisiones |
| `src/` | Ocho módulos de Python. M1 implementado y validado con 50 páginas del catálogo y 1.000 URL únicas |
| `tests/fixtures/` | Ejemplos locales para pruebas independientes y de integración |
| `data/raw/` | Captura original local, excluida de Git. En la entrega se incluirá la copia o su referencia con manifiesto y hashes |
| `data/processed/` | Extracciones, corpus, rankings y métricas |
| `data/gold_standard/` | Muestra y anotaciones humanas |
| `notebooks/experiments.ipynb` | Notebook de resultados, aún sin experimentos |
| `.github/workflows/` | GitHub Actions ejecuta pytest con Python 3.11 en los PR hacia main y al actualizar main |

## M1 · Ejecución desde PowerShell

Desde la raíz del repositorio, consultar la ayuda y verificar los permisos de escritura sin contactar el sitio.

```powershell
.\.venv\Scripts\python.exe -m src.crawler --help
.\.venv\Scripts\python.exe -m src.crawler --check
```

`--check` crea las carpetas de salida si faltan y prueba la escritura con archivos temporales. Para elegir otra raíz, añadir `--output-root "C:\ruta con espacios"`. M1 creará `data/` dentro de esa ruta.

**Captura real.** Coordinar el horario con Murillo antes de ejecutar el siguiente comando. Sin `--check`, M1 comprueba las carpetas, recorre el sitio y guarda los resultados. La terminal muestra el avance por página y las rutas de salida.

```powershell
.\.venv\Scripts\python.exe -m src.crawler
$LASTEXITCODE
```

| Código | Interpretación |
|---|---|
| 0 | La operación elegida finalizó correctamente. Solo la captura real puede confirmar la entrega a M2. |
| 1 | Recorrido parcial o error de almacenamiento. Revisar la terminal y el resumen de esta ejecución, si se pudo guardar. |
| 2 | Argumentos inválidos. Consultar `--help`. |
| 130 | Interrupción con Ctrl+C. Durante una petición o espera HTTP se intenta guardar lo reunido como parcial. Fuera de esa fase puede no haber un resumen nuevo. |

Para verificar la interfaz con respuestas simuladas, ejecutar `.\.venv\Scripts\python.exe -m pytest -q -k test_cli_`.

## M1 · Primer recorrido con datos locales

Desde la raíz del repositorio, ejecutar primero el ejemplo de dos páginas, después las pruebas de M1 y finalmente toda la suite.

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_crawler.py::test_two_pages_match_expected_manifest
.\.venv\Scripts\python.exe -m pytest -v tests/test_crawler.py
.\.venv\Scripts\python.exe -m pytest -q
```

Seguir [el ejemplo en las pruebas](tests/test_crawler.py) junto con [las funciones de M1](src/crawler.py).

1. En [la portada simulada](tests/fixtures/catalogue/index.html), localizar el enlace de *Soumission*. En [la segunda página](tests/fixtures/catalogue/page-2.html), el mismo libro aparece con otra ruta relativa y un fragmento.
2. `normalize_url` resuelve ambas rutas desde su página de origen y elimina el fragmento. `is_book_url` comprueba el dominio y el patrón de ficha observado. Si el sitio cambia de estructura habrá que revisar ese patrón.
3. `Catalogue.collect_books` agrega cada ficha una vez al diccionario `rows`. Para la primera aparición, `document_id` calcula la huella de la URL. Las fechas se convierten a UTC. Al repetir un libro se preservan la página y la hora originales.
4. `next_catalogue_url` lee el enlace de avance y el indicador de página. Devuelve `None` al llegar al final confirmado. Una interrupción prematura genera un error.
5. La prueba compara las filas en memoria con [el manifiesto esperado](tests/fixtures/catalogue/expected_urls.csv). Deben aparecer tres libros únicos entre cuatro tarjetas. El CSV de referencia no se sobrescribe.

### M1 · Obtención de páginas por HTTP

Ejecutar los casos de HTTP sin conectar al servidor ni esperar reintentos reales:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_crawler.py -k test_http_
```

El ejemplo `test_http_two_pages_with_real_parser` muestra cómo conectar las respuestas simuladas con el análisis de tarjetas.

| Componente | Decisión y prueba |
|---|---|
| `is_catalogue_url` | Restringe las solicitudes a la portada y al catálogo. Las pruebas rechazan fichas y dominios externos antes de enviar la petición. |
| `CatalogueClient._request` | Aplica la pausa entre solicitudes, el identificador del proyecto y los tiempos de conexión y lectura. Un reloj y una espera sustituibles permiten verificar los límites sin dormir. |
| `_retry_delay` y `retry_after_seconds` | Interpretan segundos o fechas HTTP para 429, 500, 503 y redirecciones permitidas. Una espera superior a 60 segundos detiene el recorrido. |
| `_check_limits` | Actualiza los contadores con cada respuesta HTTP. Las pruebas comprueban los límites de tres respuestas 429 y cinco errores de conexión consecutivos. |
| `CatalogueClient.fetch` | Valida cada salto antes de seguirlo, con un máximo de cinco redirecciones y tres reintentos adicionales por página. Las pruebas distinguen errores recuperados de fallos definitivos. |
| `parse_catalogue` | Verifica el tipo de contenido, los bytes y la presencia de tarjetas. Devuelve un `CataloguePage` con URL final, bytes y árbol HTML. Se prueban también PDF, cuerpo vacío y páginas sin tarjetas. |

Usar una sola instancia de `CatalogueClient` durante el recorrido para conservar pausas y contadores. El código que abre la sesión debe cerrarla mediante `with requests.Session() as session`. Antes de una ejecución real, coordinar el horario con el responsable de M2.

### M1 · Recorrido automático en memoria

Ejecutar las pruebas de recorrido con respuestas HTTP simuladas desde la raíz del proyecto:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_crawler.py -k test_crawl_
```

En [`crawl_catalogue(client)`](src/crawler.py), la cola `pending` comienza con la portada. Cada vuelta del bucle extrae una dirección y marca su visita en `visited`. El cliente comprueba las redirecciones contra ese mismo conjunto. El contador de páginas avanza una vez por visita, aunque la adquisición necesite varios intentos HTTP.

El recorrido conserva los bytes y clasifica las tarjetas antes de examinar el siguiente enlace. Así, un fallo de navegación posterior permite recuperar las fichas de la página actual. Se comprueba que el indicador de página avance de uno en uno y que el total anunciado se mantenga. Las URL se obtienen del HTML.

El resultado `CrawlResult` contiene `pages` (URL final y bytes en orden de visita), `catalogue.rows` (filas del manifiesto), `catalogue.errors` (incidencias y recuperaciones) y los contadores del recorrido. El estado inicial es `partial`. Solo cambia a `complete` al confirmar el final del catálogo.

| Comprobación local | Resultado esperado |
|---|---|
| Dos páginas con una ficha repetida | Dos visitas y tres filas idénticas a `expected_urls.csv`. |
| Error 404 en la segunda página | Estado parcial, una página fallida y dos filas de la portada. |
| Retorno a la portada por enlace o redirección | Se detecta el ciclo antes de repetir la petición. |
| 50 páginas sintéticas | 50 solicitudes simuladas, 49 pausas simuladas y 1.000 identificadores únicos. |

### M1 · Guardado de HTML, CSV y JSON

Para probar el guardado en carpetas temporales sin contactar el sitio ni modificar `data/`, ejecutar desde la raíz del repositorio

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_crawler.py -k test_save_
```

Después de `result = crawl_catalogue(client)`, llamar a `summary = save_crawl_result(result)` desde la raíz del proyecto. El segundo argumento opcional permite elegir otra raíz. El guardado crea los directorios necesarios.

| Archivo | Contenido |
|---|---|
| `data/raw/catalogue/page-001.html`, … | Bytes originales de las páginas válidas en orden de visita. Consultar `catalogue_pages` para identificar los archivos de esta ejecución, ya que pueden quedar capturas anteriores. |
| `data/processed/urls.csv` | Fichas únicas del recorrido completo, incluso si el total difiere de 1.000. |
| `data/processed/urls.partial.csv` | Diagnóstico de un recorrido incompleto o de un fallo al guardar HTML. Se conserva el CSV completo anterior. |
| `data/processed/crawl_summary.json` | Estado de publicación, fechas, contadores, incidencias, correspondencia de páginas y nombre del manifiesto publicado. |

Cada archivo se escribe en un temporal del mismo directorio. Antes de sustituir el CSV, M1 lo vuelve a leer y verifica la cabecera, las filas en orden y los identificadores. Si falla esta operación, `output_manifest` queda en `null`. El resumen se guarda primero como `partial` para evitar que una interrupción deje vigente una confirmación anterior. Si falla la escritura del resumen, M1 informa por la salida de error y lanza una excepción.

**Entrega a M2.** Comprobar que el guardado terminó sin excepción y que el resumen de la ejecución indica `status = complete` y `output_manifest = data/processed/urls.csv`. El reemplazo es atómico por archivo. Si falla la actualización final del JSON, puede existir un CSV nuevo sin confirmación. M2 debe esperar a que se confirme la entrega.

## Inicio del desarrollo

Antes de implementar cada módulo, acordar una [especificación](docs/specifications/README.md) y vincularla a un Issue. Trabajar en una rama desde `main` y abrir un PR con evidencias. El compañero aporta pruebas independientes y revisa los cambios. Integrar solo tras su aprobación y pruebas satisfactorias. Actualizar el [registro de revisión](docs/review_log.md).
