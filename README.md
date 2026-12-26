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
| `src/` | Ocho módulos de Python, inicialmente vacíos |
| `tests/fixtures/` | Ejemplos locales para pruebas independientes y de integración |
| `data/raw/` | Captura original local, excluida de Git. En la entrega se incluirá la copia o su referencia con manifiesto y hashes |
| `data/processed/` | Extracciones, corpus, rankings y métricas |
| `data/gold_standard/` | Muestra y anotaciones humanas |
| `notebooks/experiments.ipynb` | Notebook de resultados, aún sin experimentos |
| `.github/workflows/` | Flujos de integración continua pendientes de configurar |

## Inicio del desarrollo

Antes de implementar cada módulo, acordar una [especificación](docs/specifications/README.md) y vincularla a un Issue. Trabajar en una rama desde `main` y abrir un PR con evidencias. El compañero aporta pruebas independientes y revisa los cambios. Integrar solo tras su aprobación y pruebas satisfactorias. Actualizar el [registro de revisión](docs/review_log.md).
