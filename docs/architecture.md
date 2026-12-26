# Arquitectura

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

## Exploración pendiente de Chicaiza y Murillo

- [ ] Registrar páginas inspeccionadas y evidencias de al menos cinco fichas de distintas categorías.
- [ ] Comparar el HTML recibido con el DOM y describir paginación y enlaces relativos.
- [ ] Documentar selectores, supuestos y fallos posibles en el diccionario de datos.
- [ ] Comprobar las indicaciones de acceso y acordar la política de solicitudes.
