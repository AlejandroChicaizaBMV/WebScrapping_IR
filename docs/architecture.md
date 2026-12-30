# Arquitectura

## Alcance y recorrido de los datos

El proyecto estudiará cómo influye la representación de un libro en su recuperación. La única fuente será [Books to Scrape](https://books.toscrape.com/). El catálogo anuncia 1.000 libros en 50 páginas. La exploración inicial cubre tres páginas del catálogo y cinco fichas. El recuento de fichas únicas se obtendrá al ejecutar M1.

M1 descubrirá las direcciones de las fichas y conservará las páginas del catálogo. M2 leerá el [manifiesto de M1](data_dictionary.md#manifiesto-de-m1) y guardará los HTML originales. A partir de ese momento, los experimentos trabajarán con las copias locales. De las portadas solo se registrará la URL.

M3 procesará todas las fichas válidas y M4 trabajará sobre la muestra fija de 50. M5 comparará los dos extractores con la referencia humana. En paralelo, M6 construirá los corpus que M7 usará para buscar. M8 comparará los rankings con los juicios de relevancia acordados por ambos integrantes.

## Módulos previstos

| Módulo | Archivo en src | Entrada principal | Salida prevista |
|---|---|---|---|
| M1 | crawler.py | Catálogo | urls.csv |
| M2 | downloader.py | urls.csv | HTML y crawl_log.csv |
| M3 | classical_scraper.py | HTML locales | books_classical.csv |
| M4 | llm_scraper.py | HTML de la muestra | books_llm.csv, evidencias e inferencias |
| M5 | validation.py | Extracciones y referencia humana | Métricas de calidad y robustez |
| M6 | corpus.py | HTML, extracción clásica e inferencias | A, B, A50, B50 y C50 |
| M7 | retrieval.py | Corpus y consultas | Rankings |
| M8 | evaluation.py | Rankings y juicios humanos | Precision@5 y NDCG@10 |

## Exploración del sitio · Chicaiza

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

La comprobación cubre las cinco fichas indicadas. Para reproducirla en vivo, abrir cada enlace, consultar el código fuente y comparar los campos con la pestaña Elementos de las herramientas de desarrollo. Registrar cualquier diferencia antes de cerrar la exploración conjunta.

## Pendientes de la orden 0

### Murillo · Acceso y descarga

- [ ] Documentar las indicaciones del sitio y el resultado de consultar `robots.txt`.
- [ ] Proponer la política de solicitudes, pausas, tiempos de espera, reintentos y tratamiento de estados HTTP.
- [ ] Describir cómo M2 verificará, almacenará y reanudará las descargas, y cómo calculará la cobertura.

### Chicaiza y Murillo · Revisión conjunta

- [ ] Contrastar las evidencias con el DOM en vivo y registrar la revisión de ambos.
- [ ] Acordar la política de acceso común a M1 y M2 antes del rastreo.
- [ ] Confirmar el identificador estable, los formatos y las rutas de intercambio en el [diccionario de datos](data_dictionary.md).
