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

`urls.csv` será la entrada de M2. Cada fila representa una ficha única descubierta en el catálogo. Los cuatro valores son obligatorios. El título y el UPC quedan fuera del manifiesto.

| Columna | Tipo | Origen y validación | Ejemplo o estado |
|---|---|---|---|
| `doc_id` | Texto | Identificador estable, único e independiente del extractor y del orden de visita. Se propone derivarlo de la URL normalizada. | Algoritmo pendiente de acuerdo. |
| `source_url` | URL absoluta | Resolver y normalizar el enlace de la ficha. Verificar dominio y unicidad. | `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html` |
| `catalogue_url` | URL absoluta | Página del catálogo que contiene el enlace. Se propone conservar la primera aparición ante duplicados. | `https://books.toscrape.com/` |
| `discovered_at` | Fecha y hora UTC | Registrar el instante de descubrimiento. Se propone ISO 8601 con sufijo `Z`. | Nombre y formato pendientes de acuerdo. |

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

## Pendientes de la orden 0

### Murillo · Registro de M2

- [ ] Definir el esquema de `crawl_log.csv` según la sección 7 del enunciado, con tipos, nulos, estados HTTP y ejemplos de éxito y fallo.
- [ ] Documentar la relación entre `doc_id`, el archivo HTML local, su ruta, tamaño y huella SHA-256.

### Chicaiza y Murillo · Contrato entre M1 y M2

- [ ] Acordar la normalización de URL, la generación de `doc_id` y el tratamiento de duplicados.
- [ ] Confirmar el nombre y formato de la fecha de descubrimiento, las rutas, la codificación y el delimitador de los CSV.
- [ ] Validar con un manifiesto pequeño que M2 interpreta las cuatro columnas de M1.
