# Registro de revisiones y uso de IA

## Orden 0 · Preparación y exploración

Chicaiza (`AlejandroChicaizaBMV`) preparó el repositorio en [e2d7668](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/e2d7668). Murillo utiliza la cuenta `ambrosiafr` y sus commits de preparación figuran bajo el nombre `juanxo`. Los cuatro PR de preparación se integraron en `main`. Las revisiones enlazadas tienen estado `APPROVED`. Estos PR se registran por separado de los ocho módulos de implementación.

| PR y alcance | Autor y cambio | Aprobación | CI del PR | Merge |
|---|---|---|---|---|
| [#1](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/1) · Pruebas, ejemplos locales y CI | Murillo · [986a8b4](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/986a8b4) | [Chicaiza](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/1#pullrequestreview-6553259894) | [Correcta](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52324831843) | [ee29a96](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/ee29a96) |
| [#2](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/2) · Exploración del sitio y manifiesto | Chicaiza · [deaf11e](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/deaf11e) | [Murillo](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/2#pullrequestreview-6555020457) | [Correcta](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52654830742) | [0ee6cbe](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/0ee6cbe) |
| [#3](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/3) · Política de acceso y registro de descargas | Murillo · [185d821](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/185d821) | [Chicaiza](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/3#pullrequestreview-6566218234) | [Correcta](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52818020075) | [5efd407](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/5efd407) |
| [#4](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/4) · Python 3.11 en CI | Murillo · [b8baab7](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/b8baab7) | [Chicaiza](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/4#pullrequestreview-6566226218) | [Correcta](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52819604568) | [c8386f5](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/commit/c8386f5) |

El PR #4 se integró antes que el #3. La [ejecución sobre main en 5efd407](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52837808614) comprobó el estado con ambos cambios.

### Evidencias y límites de la revisión

- **PR #1.** Las tres pruebas de [test_smoke.py](../tests/test_smoke.py) verifican la lectura de una ficha local, una respuesta HTTP simulada y un identificador en una respuesta simulada del LLM. No cubren todavía los módulos M1 a M8.
- **PR #2.** Murillo contrastó las páginas 1, 2 y 50, las cinco fichas de la exploración y una adicional, *In Her Wake*. En *Soumission* comparó el DOM en vivo con el código fuente. Detectó una descripción truncada y repetida en los metadatos y una diferencia entre la codificación inferida por Requests y la declarada en el HTML. Estas observaciones respaldan conservar los bytes originales y leer la descripción del cuerpo de la ficha. El detalle y los pasos de reproducción constan en la aprobación enlazada.
- **PR #3.** Murillo documentó el HTTP 404 de `robots.txt`, las condiciones de acceso, la cobertura y el esquema del registro. Los ejemplos del registro son hipotéticos. La CI de este PR ejecutó las pruebas iniciales, sin realizar una descarga del catálogo.
- **PR #4.** El cambio se limitó a [tests.yml](../.github/workflows/tests.yml). La versión de Python de CI pasó de 3.14 a 3.11. Murillo informó de tres pruebas superadas en Python 3.11.9 tanto en el PR #3 como en el #4.
- **Verificación local del cierre.** En un entorno temporal con Python 3.11.0 y las dependencias de `requirements.txt`, `python -m pytest -q` dio tres pruebas superadas. El entorno habitual de Chicaiza carecía de `pytest` al iniciar la comprobación. Esta ejecución posterior es independiente de las aprobaciones originales.

### Contraste del DOM en vivo

**30 de diciembre de 2026 · Equipo de Chicaiza · Comprobación automatizada con asistencia de Codex.** Se abrieron las [cinco fichas de la exploración](architecture.md#catálogo-frente-a-ficha-individual) directamente en Microsoft Edge 159.0.4402.78 mediante Playwright, instalado en una carpeta temporal. Se habilitó JavaScript y se permitieron documentos y scripts del sitio. Se bloquearon imágenes, estilos y recursos de terceros. Las solicitudes de red se realizaron en serie con una pausa mínima de 1,1 segundos. Los scripts comunes se reutilizaron desde memoria.

En cada navegación se comparó el cuerpo de la respuesta HTTP decodificado en UTF-8 con el DOM serializado al finalizar la carga. Se aplicaron los [mismos selectores](data_dictionary.md#selectores-de-las-fichas) a ambas versiones. Se compararon título, categoría, UPC, símbolo monetario, importe, disponibilidad, reseñas, clase de valoración, atributo `src` y texto completo de la descripción. La longitud de la descripción se incluye como dato de control.

| Ficha | HTTP | Clase de valoración | Caracteres de descripción | Campos coincidentes |
|---|---:|---|---:|---:|
| A Light in the Attic | 200 | Three | 1017 | 10/10 |
| Tipping the Velvet | 200 | One | 1029 | 10/10 |
| Soumission | 200 | One | 1093 | 10/10 |
| Sharp Objects | 200 | Four | 1635 | 10/10 |
| Sapiens | 200 | Five | 1945 | 10/10 |

**Interpretación.** Los 50 valores comparados ya estaban en el HTML recibido. El resultado solo cubre estas cinco fichas y los recursos permitidos. Mide la coincidencia entre dos representaciones de la página, sin evaluar todavía la exactitud frente a anotaciones humanas.

**Verificación manual de Chicaiza · 30 de diciembre de 2026.** Chicaiza confirmó que comparó el código fuente de [A Light in the Attic](https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html) con el DOM en vivo mediante las herramientas de desarrollo. Coincidieron los cinco elementos revisados, incluidos el UPC `a897fe39b1053632`, el precio con impuestos `£51.77`, la valoración `Three`, las 22 unidades y la sección `product_description`. Esta inspección personal complementa la comprobación automatizada de las cinco fichas.

### Justificaciones posteriores a la integración

**30 de diciembre de 2026 · Revisión asistida desde el equipo de Chicaiza.** Las aprobaciones originales de los PR #1, #3 y #4 están enlazadas en la tabla inicial y tienen el cuerpo vacío. Las comprobaciones siguientes se hicieron sobre los cambios ya integrados. No se atribuyen a la fecha de aprobación ni se publicaron como comentarios en GitHub.

#### PR #1 · Pruebas locales y CI

**Criterio.** La preparación debe permitir ejecutar pruebas sin acceso al sitio ni a una API de modelos y facilitar la revisión cruzada.

**Evidencia.** Se inspeccionó el cambio de `986a8b4` y se comprobó que las pruebas, `pytest.ini` y las dependencias siguen iguales en `0b5b548`. La plantilla solicita instrucciones, resultados y comprobaciones del revisor. El flujo se activa al abrir PR hacia `main` y al publicar en esa rama, con permisos de lectura del contenido. En un entorno temporal de Python 3.11.0, `python -B -m pytest -q -p no:cacheprovider` pasó las tres pruebas originales.

Se ejecutaron dos casos adicionales en una copia temporal de las fixtures, separados de la suite original. Ambos pasaron. Para repetirlos, copiar `tests/conftest.py` y `tests/fixtures/` a una carpeta temporal, crear allí un archivo `test_review.py` con el siguiente contenido y ejecutar pytest en esa carpeta.

```python
def test_http_error(fake_http_response):
    response = fake_http_response(status_code=404, text="No disponible")
    assert response.status_code == 404 and response.text == "No disponible"


def test_upc(sample_book_html, fake_llm_response):
    upc = fake_llm_response["book_id"]
    assert isinstance(upc, str) and upc.startswith("000")
    assert "UPC: " + upc in sample_book_html
```

**Conclusión.** La infraestructura permite simular también un error HTTP y conservar los ceros iniciales del UPC. Estos casos comprueban las fixtures. El tratamiento de errores por parte del descargador se probará cuando exista M2.

#### PR #3 · Acceso al sitio y registro de descargas

**Criterio.** La política debe respetar el ritmo de acceso, distinguir fallos de descargas válidas y conservar la relación con el manifiesto de M1.

**Evidencia.** El cambio `185d821` afecta únicamente a la arquitectura y al diccionario. Se contrastaron la pausa mínima de un segundo, los reintentos limitados, el respeto de `Retry-After`, la conservación de bytes y la cobertura por documentos únicos con la sección 7 del enunciado. Para reproducir la revisión de datos, leer el bloque CSV de `git show 185d821:docs/data_dictionary.md` con `csv.DictReader` y comprobar lo siguiente.

- Las cuatro filas tienen las once columnas requeridas. Solo el éxito contiene tamaño, ruta y huella del HTML. Su ruta coincide con `data/raw/books/{doc_id}.html`.
- Los casos 404, espera agotada y PDF con estado 200 incluyen un error y dejan vacíos los campos del archivo. La espera agotada deja también vacíos el código HTTP y la URL final.
- El ejemplo de PDF explica por qué el estado 200 resulta insuficiente para aceptar una descarga. Las huellas ficticias ilustran la forma del registro y no acreditan integridad de archivos reales.

**Conclusión.** El documento permite distinguir los cuatro escenarios. Durante el cierre se corrigió la interpretación de `timeout=15` como límite global. Tras la revisión, ambos integrantes confirmaron el historial por intento y los demás [acuerdos operativos de M2](data_dictionary.md#decisiones-para-la-especificación-de-m2). No se realizó una descarga masiva ni se evaluó código de M2.

#### PR #4 · Versión de Python en CI

**Criterio.** Alinear CI con Python 3.11 sin alterar la cobertura ni los permisos del flujo.

**Evidencia.** `git diff b8baab7^ b8baab7` muestra un único cambio en `.github/workflows/tests.yml`, de Python 3.14 a 3.11. El [trabajo de CI del PR #4](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52819604568/job/163501672932) completó correctamente la preparación del intérprete, la instalación de dependencias y pytest. La comprobación local independiente con Python 3.11.0 pasó las tres pruebas y `pip check` confirmó que las dependencias instaladas eran compatibles.

**Conclusión.** La versión configurada coincide con la del proyecto y se conservan los eventos, permisos y pruebas originales. La comprobación cubre las dependencias actuales.

### Uso de IA en la preparación

| Integrante y tarea | Solicitud resumida | Decisión y comprobación |
|---|---|---|
| Chicaiza · Planificación | Analizar el notebook, explicar los términos y distribuir tareas. | Se mantuvo el reparto de cuatro módulos por persona del enunciado. El plan y el informe son documentos locales. |
| Chicaiza · Repositorio | Preparar la estructura, las dependencias y el entorno de Python 3.11. | Se fijó Python 3.11 explícitamente porque el lanzador elegía otra versión. Se verificaron las importaciones iniciales y las exclusiones de Git. |
| Chicaiza · Exploración | Inspeccionar fichas, paginación y selectores, y documentar la salida de M1. | La comparación automatizada usó copias locales. Se distinguió esa evidencia de la comprobación en vivo de Murillo en el PR #2. |
| Chicaiza · Cierre | Contrastar los PR y corregir contradicciones entre arquitectura y diccionario. | Se verificaron Git, las aprobaciones y las ejecuciones de GitHub Actions. Se retiraron las notas obsoletas sobre el algoritmo de identificación, la fecha y los duplicados. Se mantuvieron como propuestas los detalles aún abiertos de M2. |
| Chicaiza · Comprobaciones posteriores | Comparar el DOM en vivo y fundamentar las revisiones de los PR #1, #3 y #4. | Codex automatizó la inspección y ejecutó los casos adicionales. Se contrastaron las respuestas HTTP, los cambios de Git, la CI y los ejemplos CSV. Se separaron estas comprobaciones de las aprobaciones originales. |
| Murillo · PR #1 | Configurar pytest, fixtures, respuestas simuladas, CI y plantilla de PR. | Murillo confirmó el apoyo de IA en una sesión anterior. El resumen disponible cubre el alcance de la consulta. El cambio integrado es `ee29a96`. |
| Murillo · PR #2 | Revisar el enunciado y verificar de forma independiente el alcance, los selectores, el manifiesto y el acceso al sitio. | Contrastó tres páginas y seis fichas mediante nueve solicitudes secuenciales. Comprobó el 404 de `robots.txt` con curl y comparó manualmente el DOM de *Soumission*. Los hallazgos de codificación y descripción constan en la revisión enlazada. |
| Murillo · PR #3 | Redactar la política de acceso y almacenamiento, nueve escenarios de error y el registro de once columnas. Revisar el cambio frente al enunciado y preparar el PR. | Aceptó conservar los bytes originales, validar primero el código HTTP y distinguir la huella de la URL de la del HTML. Documentó las convenciones preliminares y dejó para el acuerdo conjunto las decisiones operativas. |
| Murillo · PR #4 | Alinear GitHub Actions con Python 3.11 y comprobar la ejecución de las pruebas. | Descartó mantener CI en 3.14. Aisló Python 3.11.9 en Windows sin alterar la instalación global y separó el cambio de una línea del PR de documentación. Según su registro, las tres pruebas pasaron en CI con Python 3.11.18. |
| Murillo · Revisión cruzada | Comprobar cuándo integrar, distinguir los PR de preparación de los de implementación y resumir el uso de IA. | Esperó la aprobación del compañero antes de integrar. Reservó el registro de IA y la actualización de las notas compartidas para este cierre. No adelantó la implementación de los módulos. |

### Correcciones y verificaciones comunicadas por Murillo

- Al pegar el CSV, el editor convirtió direcciones en enlaces Markdown. Murillo detectó entre 19 y 20 columnas, corrigió las filas y verificó con `csv.reader` que la cabecera y los cuatro ejemplos tenían once columnas y ninguna URL duplicada como enlace. También comprobó con `ReadAllBytes` que los dos documentos estaban en UTF-8 sin BOM.
- Descartó el atajo sugerido `Ctrl+Shift+V` porque abre la vista previa de Markdown en VS Code. Corrigió el borrador del PR #3 para distinguir el `README.md` ya presente de las especificaciones de módulo aún por crear.
- Revisó el formato de los encabezados y descartó una aparente duplicación en PowerShell mediante `git diff --stat`. El cambio final de `185d821` abarcó dos archivos, con 127 inserciones y cinco eliminaciones. El PR #3 se probó en CI con Python 3.14 antes del cambio del PR #4.

### Acuerdos de cierre

Chicaiza comunicó la aceptación de Murillo de las diez recomendaciones posteriores a los PR #3 y #4. Las decisiones que el resumen original de Murillo describía como aplazadas quedan recogidas en la [política de acceso](architecture.md#política-de-solicitudes-http), el [contrato de intercambio](data_dictionary.md#contrato-entre-m1-y-m2) y el [registro de M2](data_dictionary.md#decisiones-para-la-especificación-de-m2). Las pruebas de integración con un manifiesto pequeño corresponden al desarrollo de M1 y M2.

## Revisiones por módulo

Al iniciar cada módulo, registrar el Issue, el PR, la revisión argumentada, las pruebas propias e independientes con autoría y el commit integrado.

| Módulo | Responsable | Revisor | Issue | PR y revisión | Pruebas y resultados | Commit integrado |
|---|---|---|---|---|---|---|
| [M1](specifications/M1-crawler.md) | Chicaiza | Murillo | [#9](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/issues/9) | [PR #8](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/8) · [Aprobación de la especificación](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/8#pullrequestreview-6567631420). [PR #11](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/11) · [Aprobación de Murillo sobre 673cc0b](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/11#pullrequestreview-6570297088). | Murillo verificó el ejemplo sintético del PR #8 y documentó siete comprobaciones independientes del PR #11. Chicaiza ejecutó 139 pruebas tras los ajustes. | Pendiente de integración en `main` |

## Uso de IA por módulo

| Etapa | Solicitud resumida | Sugerencias y decisiones | Verificación y errores |
|---|---|---|---|
| M1 · Especificación | Preparar el descubrimiento de URL y un ejemplo para M2. | Se aceptaron la numeración local, el resumen JSON y el manifiesto parcial. Murillo precisó la numeración desde la portada, la trazabilidad de archivos y la separación entre fin del recorrido y recuento anunciado. | Se contrastaron los enlaces relativos de las dos páginas sintéticas con el CSV esperado y se recalcularon los tres identificadores con .NET. No se realizó un rastreo real. |
| M1 · Revisión del PR #8 | Incorporar las tres observaciones de Murillo. | Se vinculó el Issue #9, se alinearon los umbrales con M2 y se añadió `invalid_links` para clasificar las tarjetas sin dirección válida. | Se distinguió el límite por página del umbral global de conexión y se separaron las incidencias de navegación del recuento de fichas. |
| M1 · Primeras funciones del Issue #9 | Implementar y explicar paso a paso la identificación de fichas y la lectura del catálogo. | Se usó el patrón de rutas observado, un diccionario por URL y un indicador de final confirmado. Se diferenció la fecha de descubrimiento de la identidad del libro. | La prueba de dos páginas reprodujo exactamente las filas de `expected_urls.csv`. Las copias locales de las páginas 1, 2 y 50 dieron 60 URL únicas y el final esperado. No se ejecutó el rastreo en vivo. |
| M1 · HTTP del Issue #9 | Continuar con las solicitudes del catálogo y probarlas sin tráfico real. | Se centralizaron pausas y reintentos en un cliente por recorrido. Se adoptó el límite de cinco redirecciones de M2 y se validó cada destino antes del siguiente GET. | Se corrigió una respuesta simulada 302 que carecía de la petición original necesaria para Requests. Con el adaptador simulado se comprobó un solo envío y ningún contacto externo. Pasaron los 40 casos HTTP y las 79 pruebas totales. |
| M1 · Recorrido del Issue #9 | Conectar el cliente HTTP con la paginación y la deduplicación de fichas. | Se incorporaron una cola, un conjunto de visitas compartido con las redirecciones y la validación de la secuencia de páginas. Se conservan en memoria los resultados parciales. | Pasaron 19 casos de recorrido sin red. El ejemplo de dos páginas reprodujo el CSV acordado. La simulación de 50 páginas produjo 1.000 identificadores únicos. La captura real y la persistencia siguen pendientes. |
| M1 · Almacenamiento del Issue #9 | Guardar los HTML, los manifiestos y el resumen para la entrega a M2. | Se decidió validar el CSV temporal antes de sustituirlo y publicar un resumen provisional parcial durante el guardado. Cada archivo se reemplaza de forma independiente. | Pasaron 18 casos específicos de guardado y 116 pruebas en total. Se verificaron los bytes originales, las 1.000 filas simuladas, la conservación del CSV previo ante fallos y el bloqueo de la entrega si falla el JSON. Se usaron carpetas temporales sin rastreo real. |
| M1 · Interfaz de terminal del Issue #9 | Ejecutar el crawler desde PowerShell. | Se incorporaron la comprobación de escritura previa a HTTP, una raíz de salida opcional, el avance por página y códigos de salida para distinguir el éxito, los fallos y las interrupciones. | Pasaron 8 pruebas de la interfaz y 124 en total. Se probaron la captura simulada, el cierre de sesión, Ctrl+C, los argumentos y los fallos de almacenamiento. Se ejecutaron la ayuda y la comprobación de permisos en el proyecto sin contactar el sitio. |
| M1 · Captura real del Issue #9 | Ejecutar la CLI de `671b143` y validar el resultado para M2. | Se conservaron los HTML localmente y se prepararon el CSV y el resumen para compartir por Git. Se fijó CRLF al extraer el CSV. | Pasaron las 124 pruebas locales. Una comprobación adicional sin importar el crawler reconstruyó las 1.000 filas desde el HTML y verificó las URL, el orden, las páginas de origen y los identificadores. Murillo revisó esta captura en el PR #11. |
| M1 · Revisión del PR #11 | Incorporar las observaciones de Murillo y mantener la clasificación acordada. | Se actualizó el README, se acotó `Retry-After` y se aclararon las dos huellas del CSV. Se mantuvo `out_of_scope` para esquemas excluidos según el paso 4 de la especificación. | Antes del ajuste fallaron tres casos nuevos con 120 segundos (200, 404 y redirección externa). Después pasaron los 26 casos seleccionados y las 139 pruebas totales sin red. |

### M1 · Revisión de la implementación

Murillo aprobó `673cc0b` con cuatro observaciones menores. Reprodujo las 124 pruebas de esa versión y comprobó la CLI sin red. [GitHub Actions](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/actions/runs/52900942064/job/163775298442) también pasó en esa revisión.

En su [comentario de revisión](https://github.com/AlejandroChicaizaBMV/WebScrapping_IR/pull/11#pullrequestreview-6570297088), Murillo documentó siete comprobaciones independientes con respuestas simuladas y archivos locales. Revisó credenciales y puertos en URL, la clasificación de `javascript:`, el límite de redirecciones, la recuperación tras una transferencia interrumpida, el comportamiento original de `Retry-After` en HTTP 200, la conservación del manifiesto ante un fallo de escritura HTML y la lectura de 1.000 filas sin duplicados por M2.

Chicaiza añadió 15 casos en [tests/test_crawler.py](../tests/test_crawler.py). El comportamiento esperado para HTTP 200 cambió tras la revisión. Ahora se acepta el HTML válido aunque incluya `Retry-After: 120`. Para HTTP 404 y redirecciones rechazadas se conserva el motivo original. Se puede repetir la selección con `python -m pytest -q -k "retry_after or excluded_scheme"`. Quedan pendientes el parche o commit de pruebas independientes de Murillo y el hash de integración.

### M1 · Evidencia de la captura del 31 de diciembre de 2026 (UTC)

La ejecución de `python -m src.crawler` duró 80 segundos, de 04:07:39 a 04:08:59 UTC. Terminó con código 0 y estado `complete` en el [resumen](../data/processed/crawl_summary.json). Se guardaron 50 HTML distintos en `data/raw/catalogue/` (2.542.961 bytes). La cadena de enlaces desde la portada coincide con las 50 entradas de `catalogue_pages`. La página 50 indica el final y carece de enlace siguiente.

Cada página contiene 20 tarjetas. En las 1.000 tarjetas, el enlace del título y el de la imagen conducen a la misma ficha. El [manifiesto](../data/processed/urls.csv) contiene 1.000 URL e identificadores únicos, sin campos vacíos. Se comprobaron la cabecera, UTF-8 sin BOM, CRLF, el SHA-256 de cada URL y las fechas UTC en orden dentro del intervalo de ejecución. No hubo errores, duplicados, enlaces inválidos, destinos fuera de alcance ni ciclos. M2 comprobará las respuestas de las fichas individuales.

Para verificar la copia de trabajo antes de ejecutar M2, usar `Get-FileHash data/processed/urls.csv -Algorithm SHA256`. El valor esperado es `1ad077f1180e11271f470f262caab9ec4f6ccd0677ec5811b22c7ff66217dc14`.

Esa huella corresponde al archivo extraído con CRLF por `.gitattributes`. Git almacena el mismo CSV con LF. La huella SHA-256 de los bytes internos de `673cc0b:data/processed/urls.csv` es `a5b1bf285f54d2b129c8a6643f77e95de0251572000dd07e22b1ffef58ae84d7`.

### M4 · Evidencia de la corrida oficial sobre `sample_50.csv` (2 de enero de 2027, UTC)

Se ejecutó `python -m src.llm_scraper` con `gemini-3.5-flash-lite` (`temperature=0.0`, `--min-delay 2.0`, prompts `m4-v1` y `m4-enrich-v2`) sobre las 50 fichas congeladas de [sample_50.csv](../data/gold_standard/sample_50.csv). La pasada literal corrió de `2027-01-02T07:34:15Z` a `2027-01-02T07:40:46Z` y la de enriquecimiento de `2027-01-02T07:34:19Z` a `2027-01-02T07:40:50Z` (`stopped_early: false`, `finish_reason: STOP` en 100/100 registros).

* **Cobertura y validación literal (`books_llm.csv` / `llm_evidence.jsonl`):** 45/50 `ok` (90 %), 5/50 `partial` (10 %), 0 `error`, 0 UPC duplicados. De 500 celdas literales, **493** quedaron `valid` (98,6 %), **2** `null_confirmed` (0,4 %, descripción ausente) y **5** retenidas por el validador (1,0 %, sin filtrarse al CSV): 4 en `number_of_reviews` (`56468c55`, `61d32787`, `64cc5c4d`, `d340d9cf`; `missing_evidence` porque el modelo omitió el salto de línea entre `</th>` y `<td>`, devolviendo `</th><td>0</td>` frente a `</th>\n<td>0</td>` en el HTML) y 1 en `description` (`527040a9`; `incongruent_evidence` porque la cita contiene 4 caracteres `U+FEFF` en las posiciones 452 y 510:513 que en `value` aparecieron como `U+00C2` `Â`, además de conservar `<p>...</p>` en la cita).
* **Enriquecimiento (`books_enriched.jsonl`):** 47/50 `ok` (94 %), 3/50 `partial` (6 %), 0 `error`; `source_basis`: 48 `title_and_description` y 2 `title_only`. Los 3 parciales fueron `203bcf73` (`main_topic`, `evidence: null`), `64cc5c4d` (`keywords`, incluyó el prefijo `Title: ` de la plantilla) y `7f83a3a5` (`main_topic`, devolvió `'guerilla street artist'` omitiendo las comillas del HTML `'"guerilla" street artist'`). Nota cualitativa observada en el *dry-run* previo (`8496bf8d`, fuera de `sample_50.csv`): `keywords` puede agrupar términos de otra oración respaldados por una cita contigua válida; se mantiene el prompt congelado para no sobreajustar la muestra.
* **Telemetría y reintentos:** **259.895 tokens** totales (literal: 167.879 entrada / 55.342 salida / 223.221 total, latencia media 2.657 ms, máx 8.764 ms, 55 intentos; enriquecimiento: 26.595 entrada / 10.079 salida / 36.674 total, latencia media 1.292 ms, máx 7.718 ms, 53 intentos). En total hubo 8 reintentos (4 docs literales y 2 de enriquecimiento); el registro actual guarda `attempts` pero no el motivo de cada intento fallido previo (mejora futura).
* **Seguridad y formato:** 0 fugas de `LLM_API_KEY` en las 3 salidas. UTF-8 sin BOM confirmado; `books_llm.csv` en CRLF (51 líneas) y ambos `.jsonl` en LF (50 registros c/u). Pruebas locales: `pytest -v` (188 aprobadas, 0 fallos, sin red).
* **Huellas SHA-256 (copia de trabajo):**
  * `data/gold_standard/sample_50.csv`: `8ac2e4dbf74c2ff9b150321bdc4989edbd874bf7c02f9365a37f349fc69b53d7`
  * `data/processed/books_llm.csv`: `9182fcec4e7dcd7723df66def4f95249af423e5f4f103d20efadcd3898a65f00`
  * `data/processed/llm_evidence.jsonl`: `a9fc4a551f2991e8388073358f00f60a1402b7ff7ce71f21d44f93670c506b7c`
  * `data/processed/books_enriched.jsonl`: `a1b3b924d4b5d8d4f5808082b19ab3ca030a74b4d9438580580faf582336d5a4`
