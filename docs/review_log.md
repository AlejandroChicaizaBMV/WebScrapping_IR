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

### Uso de IA en la preparación

| Integrante y tarea | Solicitud resumida | Decisión y comprobación |
|---|---|---|
| Chicaiza · Planificación | Analizar el notebook, explicar los términos y distribuir tareas. | Se mantuvo el reparto de cuatro módulos por persona del enunciado. El plan y el informe son documentos locales. |
| Chicaiza · Repositorio | Preparar la estructura, las dependencias y el entorno de Python 3.11. | Se fijó Python 3.11 explícitamente porque el lanzador elegía otra versión. Se verificaron las importaciones iniciales y las exclusiones de Git. |
| Chicaiza · Exploración | Inspeccionar fichas, paginación y selectores, y documentar la salida de M1. | La comparación automatizada usó copias locales. Se distinguió esa evidencia de la comprobación en vivo de Murillo en el PR #2. |
| Chicaiza · Cierre | Contrastar los PR y corregir contradicciones entre arquitectura y diccionario. | Se verificaron Git, las aprobaciones y las ejecuciones de GitHub Actions. Se retiraron las notas obsoletas sobre el algoritmo de identificación, la fecha y los duplicados. Se mantuvieron como propuestas los detalles aún abiertos de M2. |
| Murillo · Preparación | Pendiente de su resumen de las consultas a IA para la configuración, revisión y documentación. | Murillo debe indicar qué sugerencias aceptó o descartó, los errores detectados y cómo comprobó los resultados. |

### Evidencias pendientes

- [ ] **Chicaiza.** Las aprobaciones de los PR #1, #3 y #4 no incluyen comentarios en el cuerpo de la revisión. Añadir criterios y evidencias propias que puedan justificarse, distinguiendo cualquier comprobación posterior.
- [ ] **Chicaiza.** Registrar la ficha, los campos y el resultado de su comparación del código fuente con el DOM en vivo.
- [ ] **Murillo.** Completar su registro de uso de IA y enlazar las evidencias adicionales que tenga.
- [ ] **Ambos.** Resolver los puntos abiertos de [acceso](architecture.md#decisiones-para-las-especificaciones) y del [contrato M1–M2](data_dictionary.md#contrato-entre-m1-y-m2) en sus especificaciones antes de implementar las decisiones afectadas.

## Revisiones por módulo

Al iniciar cada módulo, registrar el Issue, el PR, la revisión argumentada, las pruebas propias e independientes con autoría y el commit integrado.

| Módulo | Responsable | Revisor | Issue | PR y revisión | Pruebas y resultados | Commit integrado |
|---|---|---|---|---|---|---|

## Uso de IA por módulo

| Etapa | Solicitud resumida | Sugerencias y decisiones | Verificación y errores |
|---|---|---|---|
