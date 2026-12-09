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

1. **Puerta en sombra y calibración (hecha).** La decisión solo se escribe en
   el log; las respuestas no cambian.
2. **Búsqueda web.**
   - **Parte común (hecha, `backend/web_search.py`):** aplicar la decisión,
     caché, presupuesto, disyuntor, tiempo límite, interruptor en caliente,
     búsqueda forzada por el usuario, sección "no verificada" en el prompt y en
     las fuentes, y abstención. Proveedor de prueba `fake`.
   - **Pendiente:** el adaptador del proveedor real (Gemini API, Vertex AI o
     SearXNG), cuando se elija.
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

## Búsqueda web (fase 2, parte común)

Con `WEB_SEARCH_GATE_SHADOW=false` la decisión se aplica en cada turno de chat:

| Decisión | Qué recibe el usuario |
|---|---|
| Corpus basta | Respuesta con el corpus, como siempre |
| Web (fallback, `always` o "busca en internet…") | Respuesta con el corpus + resultados web en una sección aparte del prompt, marcada como NO VERIFICADA (el corpus manda si se contradicen); al final, **Fuentes web (no verificadas)** con los enlaces si `CHAT_SOURCES_DISPLAY` es `list` o `collapsed` (por defecto `hidden`) |
| Abstención | Mensaje fijo en español, sin llamar al modelo |

Si la web no puede ayudar (sin proveedor, presupuesto agotado, disyuntor
abierto, error, tiempo agotado o sin resultados): con el corpus suficiente se
responde solo con él; si no, abstención ("la búsqueda en internet no está
disponible en este momento").

- **Búsqueda forzada:** "busca en internet…", "en la web", "en la red", "en
  google", "online" fuerzan la web (salvo en modo `off`). Esas palabras no
  cuentan como términos del tema.
- **Caché:** por consulta normalizada (mayúsculas, tildes y espacios), 24 h y
  512 entradas por defecto. Un acierto de caché no gasta presupuesto.
- **Presupuesto:** topes por día y por mes (UTC) de búsquedas facturables. El
  adaptador informa cuántas hizo (Gemini puede hacer varias por consulta). Con
  `WEB_SEARCH_BUDGET_FILE` el contador sobrevive a los reinicios; sin él, un
  reinicio pone el mes a cero. Usar una ruta fuera de `backend/docs` (la vigila
  el watcher) en un volumen persistente.
- **Disyuntor:** 429, 5xx, tiempo agotado o error de red → pausa de
  `WEB_SEARCH_BREAKER_COOLDOWN_SECONDS`; 401/402/403 (credenciales o saldo) →
  abierto hasta reiniciar o hasta `reset_breaker` por el endpoint.
- **Saneado:** solo URLs `http(s)`, título ≤ 200 y fragmento ≤
  `WEB_SEARCH_MAX_SNIPPET_CHARS` caracteres.
- Se asume una sola réplica del backend (como para las imágenes).

### Interruptor en caliente

Solo existe si se define `WEB_SEARCH_ADMIN_TOKEN`; sin él responde 404. Los
cambios duran hasta el siguiente reinicio.

```bash
# Estado: modo, sombra, proveedor, presupuesto, disyuntor, caché y contadores
curl -H "Authorization: Bearer $WEB_SEARCH_ADMIN_TOKEN" localhost:8088/admin/web-search
# Apagar la web (las preguntas sin evidencia interna se abstienen)
curl -X POST -H "Authorization: Bearer $WEB_SEARCH_ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"mode":"off"}' localhost:8088/admin/web-search
# Volver a sombra, o rearmar el disyuntor
  -d '{"shadow":true}'      -d '{"reset_breaker":true}'
```

En PowerShell 5.1 usar `Invoke-RestMethod` (curl.exe rompe el JSON).

### Proveedor de prueba

`WEB_SEARCH_PROVIDER=fake` devuelve 2 resultados simulados con URLs
`https://example.invalid/...` y el texto "no es información real". Sirve para
probar el flujo sin coste. `WEB_SEARCH_FAKE_FAIL_STATUS=429` (o 402...) lo hace
fallar para probar el disyuntor. **No dejarlo activo con la sombra apagada
fuera de pruebas.**

### Prueba en vivo (9-dic, PC, qwen2.5:3b, proveedor `fake`)

- "¿Qué es la Torre Eiffel?" en `fallback` → `buscó fuera (2 resultados)`,
  respuesta en 66 s con la sección **Fuentes web (no verificadas)**.
- La misma en `off` (cambiado en caliente) → abstención en streaming en 3 s, sin
  llamar al modelo. Presupuesto y contadores correctos en `/admin/web-search`.
- Observado: el 3B atribuyó a "fuentes web no verificadas" un dato que sacó de
  su propio conocimiento (los resultados simulados no lo decían). Con modelos
  pequeños la atribución no es fiable; revisarlo con el proveedor real.
- La lista **Fuentes** del corpus salía aunque el corpus no cubriera la
  pregunta. Desde el 9-dic las fuentes están ocultas por defecto
  (`CHAT_SOURCES_DISPLAY=hidden`).

### Añadir un proveedor real

Un adaptador con `name` y `async search(query, max_results) ->
WebSearchResult(items, searches_used)` que lance `WebSearchError(mensaje,
status_code)` en los fallos, registrado en `build_provider`. Todo lo demás
(caché, presupuesto, disyuntor, prompt, fuentes) no cambia.

## Variables

| Variable | Defecto | Rango |
|---|---|---|
| `WEB_SEARCH_MODE` | `fallback` | `off`, `fallback`, `always` |
| `WEB_SEARCH_GATE_SHADOW` | `true` | `true` (solo log) / `false` (aplica la decisión) |
| `WEB_SEARCH_MIN_RERANK_SCORE` | `-6.0` | [−20, 20] |
| `WEB_SEARCH_MIN_SUPPORTING_BLOCKS` | `1` | 1–32 |
| `WEB_SEARCH_SUBJECT_COVERAGE` | `0.8` | [0, 1] |

| `WEB_SEARCH_PROVIDER` | `none` | `none`, `fake` (+ el real en la fase 2) |
| `WEB_SEARCH_MAX_RESULTS` | `5` | 1–10 |
| `WEB_SEARCH_MAX_SNIPPET_CHARS` | `1200` | 100–8000 |
| `WEB_SEARCH_TIMEOUT_SECONDS` | `20` | 1–120 |
| `WEB_SEARCH_MAX_PER_DAY` | `50` | 0–100000 (0 = ninguna) |
| `WEB_SEARCH_MAX_PER_MONTH` | `1000` | 0–1000000 |
| `WEB_SEARCH_BUDGET_FILE` | vacío (memoria) | ruta a un JSON |
| `WEB_SEARCH_CACHE_TTL_SECONDS` | `86400` | 0 (sin caché)–30 días |
| `WEB_SEARCH_CACHE_MAX_ENTRIES` | `512` | 1–100000 |
| `WEB_SEARCH_BREAKER_COOLDOWN_SECONDS` | `300` | 1–86400 |
| `WEB_SEARCH_ADMIN_TOKEN` | vacío (sin endpoint) | 32–512 bytes imprimibles |
| `WEB_SEARCH_FAKE_FAIL_STATUS` | vacío | 400–599, solo con `fake` |

Un valor inválido detiene el arranque con un mensaje que nombra la variable.
