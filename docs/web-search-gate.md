# Puerta "interno primero" para la búsqueda web

El corpus interno es la fuente verificada. Antes de consultar la web, el backend
decide si la evidencia interna basta para responder. Así se ahorran búsquedas
externas de pago cuando el corpus cubre la pregunta, y la búsqueda externa se
puede apagar sin tocar el código.

## Decisiones (9-dic-2026)

| Decisión | Valor |
|---|---|
| Modo por defecto | `WEB_SEARCH_MODE=fallback`: la web solo si el corpus no basta |
| Corpus insuficiente con la web apagada (`off`) | Abstenerse: no responder sin evidencia |
| Imágenes | Solo con evidencia interna (sin cambios) |

## Fases

1. **Puerta en sombra y calibración (esta fase).** La decisión solo se escribe en
   el log; las respuestas no cambian. No hay proveedor web.
2. Búsqueda web real (Gemini con grounding u otro proveedor), caché de resultados,
   tope de presupuesto y disyuntor ante 402/429. La web entra como fuente
   secundaria etiquetada "no verificada". Abstención efectiva en modo `off`.
3. Revisión del flujo de imágenes (sigue solo con evidencia interna).

## Regla de suficiencia

Sobre los bloques que devuelve la ruta de chat (RRF + reranker, los mismos que
recibe el modelo):

1. **Bloques de apoyo**: los que el reranker puntúa con
   `>= WEB_SEARCH_MIN_RERANK_SCORE`. Se necesitan al menos
   `WEB_SEARCH_MIN_SUPPORTING_BLOCKS`.
2. **Cobertura del tema**: los bloques de apoyo, juntos, deben mencionar al menos
   `WEB_SEARCH_SUBJECT_COVERAGE` de los términos de contenido de la pregunta
   (sin palabras interrogativas ni vacías, con plurales y género plegados:
   `fases`→`fas`, `oppida`/`oppidum`→`oppid`).

Si no hay puntajes (reranker desactivado o con error) se usa solo la cobertura y
el motivo lo indica (`suficiente_sin_puntaje`). Las tareas internas de Open
WebUI (`### Task:`) no se evalúan. Tampoco los mensajes conversacionales:
hasta 6 palabras formadas solo por saludos, agradecimientos o asentimientos
("hola", "buenos días", "¿qué tal?", "muchas gracias", "vale, perfecto"). Se
registran como `conversacional, no se evalúa` y nunca generan una búsqueda. Si
el mensaje trae una pregunta ("hola, ¿qué es Giribaile?"), se evalúa normal.

| Modo | Corpus basta | Corpus no basta |
|---|---|---|
| `off` | interno | abstenerse |
| `fallback` | interno | interno + web |
| `always` | interno + web | interno + web |

Línea de log de ejemplo:

```
[web-gate] sombra modo=fallback: habría buscado fuera {'accion': 'web', 'suficiente': False,
'motivo': 'tema_no_cubierto', 'puntaje_max': -0.24, 'bloques_apoyo': 2,
'terminos': ['torr', 'eiffel'], 'faltan': ['eiffel']}
```

Motivos posibles: `suficiente`, `suficiente_sin_puntaje`, `puntaje_bajo`,
`pocos_bloques_sin_puntaje`, `tema_no_cubierto`, `sin_bloques` (con sufijo
`_sin_terminos` si la pregunta no tiene términos de contenido).

## Calibración (9-dic-2026, PC, 2476 fragmentos, `BAAI/bge-reranker-base`)

Set: `backend/web_gate_questions.json` (12 preguntas dentro del corpus, entre
ellas las 4 consultas del 30-nov; 7 fuera; 3 dudosas que no cuentan).

Hallazgo principal: el reranker da logits bajos en español. Preguntas bien
cubiertas por el corpus sacan entre −5 y 0 (por ejemplo, "¿Dónde estaba
Iltiraka?" −4,6), así que un umbral de puntaje alto manda casi todo a la web.
La señal que separa es la **cobertura léxica** sobre los bloques de apoyo: a las
preguntas de fuera les falta justo el término distintivo (`eiffel`, `australi`,
`machu picchu`, `castuer`...).

| Umbral de puntaje | Aciertos | Dentro → web (búsqueda innecesaria) | Fuera → interno |
|---|---|---|---|
| 0,0 | 11/19 | 8 | 0 |
| −5,0 | 17/19 | 2 | 0 |
| **−6,0 (defecto)** | **18/19** | **1** | **0** |

Con cobertura 0,8 y 1 bloque de apoyo. Ninguna pregunta de fuera se da por
cubierta con ningún umbral. El único fallo con −6 es "Periodización en cuatro
fases según la historiografía de Ruiz y Molinos": los términos `periodizacion` y
`cuatro` no aparecen literalmente en los bloques. Ese fallo cuesta una búsqueda
innecesaria, no una respuesta sin fuente.

Dudosas: "¿Estaba Iliturgi en Almería?" → web (falta `almeria`; premisa falsa);
Coliseo y oppida de la Galia → web.

El set es pequeño (19 preguntas). Hay que ampliarlo con consultas reales que
aparezcan en el log `[web-gate]` y recalibrar si cambia el reranker o crece
mucho el corpus.

Prueba en vivo (9-dic, ruta `/v1/chat/completions`): "¿Dónde estaba Iltiraka?"
→ `solo corpus interno` (3 bloques de apoyo); "¿Qué es la Torre Eiffel?" →
`habría buscado fuera` (`tema_no_cubierto`, falta `eiffel`). Un saludo ("hola")
daba `habría buscado fuera`; ahora los mensajes conversacionales se excluyen
(ver abajo).

### Cómo recalibrar

Dentro del contenedor del backend (reutiliza los modelos ya descargados):

```bash
docker cp backend rag-backend:/tmp/nb
docker exec -w /tmp/nb -e ENABLE_WATCHER=false -e ENABLE_BM25_AUTOBUILD=false \
  -e GROUNDED_IMAGE_ENABLED=false -e GROUNDED_IMAGE_SHADOW=false \
  rag-backend python calibrate_web_gate.py web_gate_questions.json /tmp/nb/calib.json
```

El script no llama a ningún LLM ni a la web: imprime la decisión de cada
pregunta y un barrido de `WEB_SEARCH_MIN_RERANK_SCORE`.

## Variables

| Variable | Defecto | Rango |
|---|---|---|
| `WEB_SEARCH_MODE` | `fallback` | `off`, `fallback`, `always` |
| `WEB_SEARCH_GATE_SHADOW` | `true` | fase 1: solo `true` |
| `WEB_SEARCH_MIN_RERANK_SCORE` | `-6.0` | [−20, 20] |
| `WEB_SEARCH_MIN_SUPPORTING_BLOCKS` | `1` | 1–32 |
| `WEB_SEARCH_SUBJECT_COVERAGE` | `0.8` | [0, 1] |

Un valor inválido detiene el arranque con un mensaje que nombra la variable.
