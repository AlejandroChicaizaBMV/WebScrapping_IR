# M1 · Descubrimiento de fichas del catálogo

**Borrador para revisión conjunta.** Chicaiza desarrolla M1 y Murillo lo revisa. La interfaz de datos procede de la [arquitectura acordada](../architecture.md#convenciones-acordadas-para-m1-y-m2) y del [diccionario de datos](../data_dictionary.md#manifiesto-de-m1). Las decisiones nuevas de este borrador se indican al final.

## 1. Propósito y alcance

Partir de la [portada de Books to Scrape](https://books.toscrape.com/), seguir la paginación real y entregar a M2 una dirección por ficha. M1 descarga únicamente páginas del catálogo. M2 leerá el manifiesto y descargará las fichas individuales. Los identificadores numéricos de los enlaces no se utilizarán para fabricar URL.

El sitio anuncia 50 páginas y 1.000 fichas. Esas cifras sirven para detectar diferencias al final del recorrido. La condición de terminación depende de los enlaces descubiertos.

## 2. Entradas, salidas e interfaz con M2

| Elemento | Tipo y ubicación | Regla |
|---|---|---|
| Entrada | URL inicial absoluta `https://books.toscrape.com/` | En pruebas, simular las respuestas de esa URL y de las páginas enlazadas. |
| Captura del catálogo | Bytes HTML en `data/raw/catalogue/` | Conservar el contenido de cada página válida sin recodificarlo. |
| Manifiesto | `data/processed/urls.csv` | CSV UTF-8 sin BOM, coma, cabecera y cuatro columnas obligatorias. Una fila por URL normalizada, en orden de descubrimiento. |
| Resumen | Contadores enteros, estado y lista de incidencias | Informar páginas procesadas, enlaces de ficha válidos antes de deduplicar, fichas únicas, duplicados, enlaces rechazados y errores con URL y motivo. |

| Columna en orden | Tipo | Regla de construcción |
|---|---|---|
| `doc_id` | Texto de 64 dígitos hexadecimales en minúsculas | SHA-256 de los bytes UTF-8 de `source_url`. M2 conserva este valor. |
| `source_url` | Texto | Dirección absoluta normalizada de la ficha. |
| `catalogue_url` | Texto | Dirección absoluta de la primera página que enlazó la ficha. |
| `discovered_at` | Fecha y hora ISO 8601 UTC | Instante de la primera detección, con sufijo `Z`. |

Un duplicado posterior conserva intactos los cuatro campos originales. El UPC se obtiene en la extracción, cuando ya se dispone de la ficha.

## 3. Recorrido, restricciones y errores

### Antes de comenzar

- Usar Python 3.11 y las dependencias del repositorio. Comprobar permisos de escritura y coordinar la captura con Murillo. Las pruebas deben funcionar sin red.
- Aplicar la [política HTTP](../architecture.md#política-de-solicitudes-http). Mantener una sola solicitud en curso, pausa mínima de un segundo, `User-Agent: WebScrapping_IR-academic/1.0` y tiempos de conexión y lectura de 5 y 15 segundos respectivamente.

### Algoritmo

1. Colocar la portada en una cola. Mantener un conjunto de páginas ya visitadas y un registro independiente de fichas únicas. El primero evita ciclos de navegación y el segundo evita duplicar libros.
2. Retirar la siguiente página de la cola y marcarla como visitada. Resolver los reintentos dentro de la misma visita. Validar el estado HTTP 200, el contenido HTML y la estructura de catálogo antes de guardar los bytes.
3. Leer los enlaces de `article.product_pod h3 a[href]` en orden. Resolver cada ruta respecto a la página que la contiene. Pasar el dominio a minúsculas, retirar el fragmento y conservar las mayúsculas de la ruta, las barras finales y los parámetros significativos.
4. Aceptar solo fichas del dominio exacto `books.toscrape.com` dentro del catálogo. Excluir imágenes, categorías, subdominios, enlaces externos y esquemas ajenos a HTTP o HTTPS. Comprobar cada destino antes de solicitarlo, incluidas las redirecciones.
5. Si la ficha es nueva, registrar los cuatro campos. Si ya aparece en el registro, incrementar el contador de duplicados.
6. Examinar `li.next a[href]`. Resolver su destino respecto a la página actual y encolarlo solo si pertenece a la paginación del catálogo y no está en la cola ni entre los visitados. Contrastar la ausencia de enlace con `li.current`.
7. Terminar cuando se vacíe la cola. Comprobar que los enlaces válidos equivalen a las fichas únicas más los duplicados. Verificar que el número de filas de datos coincide con el de fichas únicas. Justificar cualquier desviación del catálogo anunciado.

### Tratamiento de errores

| Caso | Resultado esperado |
|---|---|
| HTTP 404, contenido no HTML o página vacía | Registrar la causa sin reintentar ni aceptar el contenido como catálogo válido. |
| HTTP 429, 500, 503, tiempo agotado o conexión interrumpida | Hasta tres reintentos adicionales con esperas de 2, 4 y 8 segundos. Respetar un `Retry-After` mayor y detenerse ante limitaciones persistentes. |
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
| Error de disco | Simular un directorio sin permisos | Se identifica la ruta afectada y se evita publicar un resultado incompleto como definitivo. |

Para la ejecución real, conservar las páginas, el manifiesto y el resumen. Verificar que el recorrido llega a la última página, que todas las URL están dentro del alcance y que no hay filas repetidas ni campos vacíos. Documentar las diferencias frente a las 1.000 fichas anunciadas, aunque el recorrido finalice sin errores HTTP.

## Propuestas para revisar con Murillo

- Nombrar los HTML del catálogo por orden de visita, por ejemplo `page-001.html`, y relacionar cada archivo con su URL en el resumen. Estos nombres locales no determinan los enlaces a visitar.
- Guardar el resumen en `data/processed/crawl_summary.json`. Si el recorrido queda incompleto, conservar el diagnóstico y un `urls.partial.csv` separado, sin sustituir un manifiesto válido ni entregarlo automáticamente a M2.
- Usar el ejemplo de tres filas para probar la lectura de M2. Una vez acordada la especificación, enlazarla al Issue de M1 asignado a Chicaiza antes de implementar en `feature/crawler`.
