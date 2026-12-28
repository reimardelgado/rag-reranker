# Runbook: activar la generación de imágenes contextualizadas

**Rama:** `feat/grounded-image-runtime` · **Análisis:** [grounded-image-runtime-analysis.md](grounded-image-runtime-analysis.md)

El orden es obligatorio: **0 → 1 → 2 → 3 → 4**. Cada fase tiene una salida segura,
que es volver al texto. Ninguna fase anterior a la 3 puede generar una imagen ni
consumir el motor de imagen.

## Cómo funciona (resumen)

1. El usuario pide en Open WebUI, con el toggle **Image Generation** activo, algo como
   *"Genera una imagen del oppidum ibero"*.
2. Open WebUI envía el chat y la herramienta `generate_image` al backend.
3. El backend comprueba acceso, recupera evidencia (mínimo 2 fuentes/página
   distintas), pide al agente (Ollama o Gemini, según `DEFAULT_PROVIDER`) una instrucción estructurada, la valida y le hace un
   hash, y devuelve **una** llamada `generate_image` cuyo `prompt` es la
   instrucción canónica validada.
4. **Open WebUI ejecuta su motor de imagen** con sus propias credenciales y
   muestra la imagen. Este es el único paso pago.
5. Open WebUI devuelve el resultado de la herramienta. El backend responde con el
   pie de imagen. La procedencia (fuentes y páginas, hechos documentados,
   inferidos e inciertos, prohibidos, modelos y hash) se construye y valida
   siempre, pero por defecto **no se muestra**
   (`GROUNDED_IMAGE_PROVENANCE_DISPLAY=hidden`): queda un resumen en el log
   `[grounded-image] procedencia (oculta en la respuesta): hash=… fuentes=[…]`.
   Oculta, el pie se reduce a su frase inicial («Reconstrucción interpretativa
   de … basada en N fuentes…»), sin las listas «Elementos documentados» y «Sin
   documentar» ni sus citas. Con `full` se muestran esas listas y además la etiqueta **«Reconstrucción interpretativa»**,
   la advertencia *«Los píxeles generados no son evidencia documental.»* y el
   bloque desplegable «Procedencia» con el JSON. Con `GROUNDED_IMAGE_CAPTION_MODE=template`
   (defecto) el pie se arma sin llamar al modelo: lista los hechos documentados con
   su fuente y página, y los aspectos sin documentar. Con `model`, lo redacta el
   modelo de chat. Las etiquetas salen en inglés solo con
   `GROUNDED_IMAGE_CAPTION_LANGUAGE=English`.

Si el corpus no aporta al menos `GROUNDED_IMAGE_MIN_REFERENCES` fuentes distintas
sobre el tema, el backend responde como un mensaje normal del asistente: «No puedo
generar una imagen fundamentada de **…**: la documentación interna aporta N
fuente(s) distinta(s) sobre el tema y se necesitan al menos M…». No llama al
modelo ni al motor de imagen, y la métrica `grounded_image_decisions_total{refused}`
lo cuenta.

Si el toggle 🖼️ está apagado (`UNSUPPORTED_TOOL`) o el acceso se deniega
(`FORBIDDEN`, `AUTH_REQUIRED`, `IMAGE_DISABLED`), la respuesta también es un mensaje
normal en español («Para generar imágenes, activa **Generación de imágenes**…»,
«Tu usuario o este modelo no tienen habilitada…»); el código queda en el log
`[grounded-image] acceso denegado: …`.

Si cualquier otro paso falla, el backend devuelve un error acotado (
`INVALID_GROUNDING`, `STATE_EXPIRED`, `DUPLICATE_SUPPRESSED`, etc.) y **nunca**
emite una imagen libre.

## Texto por defecto, imagen solo cuando se pide

El backend decide por el mensaje, no por el toggle: solo va a la ruta de imagen
cuando la petición combina un verbo de creación (*genera, crea, dibuja, haz,
ilustra, reconstruye, recrea…*) con un sustantivo de imagen (*imagen, ilustración,
reconstrucción, recreación, representación, visualización…*). Cualquier otra
pregunta («¿Qué es el oppidum de Giribaile?») se responde solo con texto aunque el
toggle 🖼️ esté activo. Las tareas internas de Open WebUI (título, etiquetas,
seguimiento: prompts `### Task:`) van siempre por texto, sin contexto del corpus
ni lista de fuentes.

Para que el usuario no tenga que activar 🖼️ en cada chat nuevo, dejarlo activo por
defecto en el modelo (Open WebUI 0.11.4):

1. *Workspace → Models* → editar el modelo (p. ej. `qwen2.5:3b` en el PC,
   `qwen2.5:14b` en el servidor). Si el modelo viene de la conexión y no aparece,
   *Admin → Settings → Models* → editar.
2. En *Capabilities* debe estar marcado **Image Generation**.
3. En **Default Features** marcar **Image Generation** y guardar.
4. Usuarios no admin: *Admin → Users → Groups* (o *Default permissions*) →
   *Features* → **Image Generation** permitido.
5. Mantener *Function Calling* en **Native** (o *Default*). Con *Legacy* Open WebUI
   generaría una imagen por su cuenta en cada mensaje.

Se guarda en `meta.defaultFeatureIds` del modelo; cada chat nuevo arranca con 🖼️
activo. El usuario puede apagarlo en un chat concreto.

## Fase 0 — Preparación (sin costo)

1. Genera los dos secretos. No los pegues en Git, tickets ni chats:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"   # RAG_TRUSTED_SERVICE_TOKEN
   python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"  # RAG_CORRELATION_HMAC_KEY
   ```
2. Ponlos en `.env`, que está ignorado por Git.
3. En `.env`, deja todavía `GROUNDED_IMAGE_ENABLED=false`.
4. Ejecuta los tests offline:
   `pip install -r backend/requirements-dev.txt && pytest -q`. Deben pasar
   todos; el smoke `paid` queda *deselected*.

## Fase 1 — Identidad confiable desde Open WebUI (sin costo)

1. En `.env`, pon `OPENWEBUI_FORWARD_USER_INFO_HEADERS=true`. Compose lo traduce a
   `ENABLE_FORWARD_USER_INFO_HEADERS` en Open WebUI.
2. Compose pasa `OPENAI_API_KEYS=${RAG_TRUSTED_SERVICE_TOKEN}`. **Open WebUI
   guarda las conexiones en su base de datos**, así que comprueba también en
   *Admin → Settings → Connections* que la conexión `http://rag-backend:8088/v1`
   usa como API key el mismo valor que `RAG_TRUSTED_SERVICE_TOKEN`.
3. Recrea Open WebUI: `docker compose up -d open-webui`.
4. Verifica qué encabezados llegan, sin registrar valores. El backend sólo usa
   `X-OpenWebUI-User-Id`, `X-OpenWebUI-Chat-Id`, `X-OpenWebUI-Message-Id` y el
   bearer.
   - Si **no** llega `X-OpenWebUI-Message-Id`, usa
     `GROUNDED_IMAGE_CORRELATION_SCOPE=chat`.

## Fase 2 — Shadow (sin costo, obligatorio)

1. En `.env`: `GROUNDED_IMAGE_SHADOW=true` y `GROUNDED_IMAGE_ENABLED=false`.
2. `docker compose up -d backend`.
3. Usa el chat con normalidad. Las peticiones de imagen se responden por la ruta
   de texto, pero se mide la intención, la recuperación y si hay evidencia
   suficiente. **No se llama al proveedor ni se emite ninguna herramienta.**
4. Consulta `GET http://localhost:8088/v1/grounded-image/metrics`.
   `shadow_gate.outcome` pasa a `GO` cuando hay al menos 100 intenciones de
   imagen y 1000 de texto, con cero llamadas pagas o al proveedor.
5. Si `decisions.refused` es alto, el corpus no tiene suficientes fuentes para
   esas peticiones. Revísalo antes de seguir.
6. Comprueba que `GET /bm25_status` devuelve `"ready": true`. El índice léxico se
   construye solo al arrancar y tras cada `/ingest`; sin él, la recuperación es solo
   densa y muchas peticiones legítimas se rechazan.

**Puerta de evidencia.** Un fragmento solo cuenta como evidencia si menciona al menos
la mitad de los términos del tema (`GROUNDED_IMAGE_MIN_SUBJECT_COVERAGE=0.5`), y cada
término debe aparecer en alguna evidencia. Así, "astronauta en Marte" o "Torre Eiffel"
se rechazan aunque la recuperación devuelva fragmentos del corpus. Las palabras de
estilo (*realista*, *acuarela*…) no cuentan como tema. Límite conocido: peticiones
con muchos términos (p. ej. "muralla del oppidum de Puente Tablas") pueden
rechazarse si ningún fragmento recuperado nombra todos; es un falso negativo
deliberado.

## Fase 3 — Canary (requiere tu aprobación explícita: consume el motor de imagen)

> **Modo local** (`DEFAULT_PROVIDER=ollama`): el agente es Ollama y el motor,
> ComfyUI o A1111 en el host, así que el canary **no tiene costo**. La puesta en
> marcha está en [local-providers.md](local-providers.md). En la allowlist
> `GROUNDED_IMAGE_AUTHORIZED_MODELS` va el tag de Ollama que sirve el backend
> (p. ej. `qwen2.5:14b`). Los contadores `paid_generation` siguen llamándose así,
> aunque en local cuentan generaciones sin costo.

1. En Open WebUI:
   - Configura el motor y el modelo de imagen.
   - Crea un usuario canary **no administrador** con permiso de generación de imágenes.
   - Quita ese permiso del rol por defecto.
   - Habilita las capacidades `image_generation` y `builtin_tools` solo en el modelo canary.
   - Usa function calling en modo **Native**.
2. En `.env`:
   ```env
   GROUNDED_IMAGE_SHADOW=false
   GROUNDED_IMAGE_ENABLED=true
   GROUNDED_IMAGE_TRUSTED_BOUNDARY=true
   GROUNDED_IMAGE_PROVENANCE_ENABLED=true
   GROUNDED_IMAGE_AUTHORIZED_USERS=<id-del-usuario-canary>
   GROUNDED_IMAGE_AUTHORIZED_MODELS=<id-del-modelo-en-open-webui>
   GROUNDED_IMAGE_IMAGE_MODEL_ID=<nombre-público-del-motor-de-imagen>
   # Opcional: idioma del pie, etiquetas y rechazos (vacío = español; English = inglés)
   GROUNDED_IMAGE_CAPTION_LANGUAGE=Spanish
   # Opcional: template (defecto, pie desde los hechos validados) o model
   GROUNDED_IMAGE_CAPTION_MODE=template
   ```
   En modo local con un modelo pequeño (3B en CPU o en 4 GB) añade también
   `OLLAMA_TIMEOUT_SECONDS=600`, `OLLAMA_MAX_OUTPUT_TOKENS=2048` y
   `GROUNDED_IMAGE_BUILDER_TEMPERATURE=0`, y deja `GROUNDED_IMAGE_TOP_K=8`. Ver
   [ajustes de estabilidad](local-providers.md#ajustes-de-estabilidad-para-modelos-pequeños-3b).
3. Haz `docker compose up -d backend` y revisa el log:
   `[grounded-image] composed (stage=canary)`.
4. Con el usuario canary y el toggle **Image Generation** activo en un chat,
   escribe: *"Genera una imagen de &lt;algo documentado&gt;"*.
5. Comprueba lo siguiente:
   - Aparece una sola imagen.
   - El pie describe la reconstrucción en una frase (con
     `GROUNDED_IMAGE_PROVENANCE_DISPLAY=full`, además los hechos documentados y
     sin documentar con fuentes y páginas reales, la etiqueta, la advertencia y
     el sidecar).
   - Una petición de texto sigue respondiendo igual que antes.
   - En `/v1/grounded-image/metrics`, `paid_generation.attempted` coincide con
     las imágenes pedidas.
6. Opcional, también con aprobación: ejecuta el smoke en vivo sin motor de
   imagen. Consume tokens de Gemini:
   `RAG_PAID_SMOKE=1 RAG_SMOKE_BASE_URL=http://localhost:8088 RAG_SMOKE_USER=<id> RAG_TRUSTED_SERVICE_TOKEN=<token> pytest -m paid backend/tests/smoke -q`

## Fase 4 — Rollback (practicarlo antes de ampliar)

1. En `.env`, pon `GROUNDED_IMAGE_ENABLED=false` y vacía las allowlists. Después,
   `docker compose up -d backend`.
2. Retira el toggle o la capacidad del chat canary en Open WebUI.
3. Revoca los dos secretos y genera otros nuevos antes de volver a habilitar.
4. Verifica tres cosas:
   - Una petición de imagen ya no llega al proveedor.
   - No sube ningún contador pago.
   - El texto sigue respondiendo.

## Riesgos conocidos a verificar en vivo

| Riesgo | Síntoma | Acción |
|---|---|---|
| Open WebUI no envía `X-OpenWebUI-Message-Id` | `AUTH_REQUIRED` en cada petición de imagen | `GROUNDED_IMAGE_CORRELATION_SCOPE=chat` |
| La conexión guardada en la BD de Open WebUI no usa el token | `AUTH_REQUIRED` | Corregir la API key en *Admin → Connections* |
| Toggle de imagen apagado | «Para generar imágenes, activa **Generación de imágenes**…» | Activar 🖼️ en el chat o, mejor, **Default Features → Image Generation** en el modelo (ver arriba) |
| Tareas internas de Open WebUI tras una imagen (título, seguimiento) | Antes: 409 «Error generating initial chat title» y títulos con «Fuentes» | Resuelto: `### Task:` va siempre por texto, sin corpus ni fuentes |
| `GROUNDED_IMAGE_TOP_K` demasiado bajo (p. ej. 4) | «No puedo generar una imagen fundamentada…» en temas documentados | `GROUNDED_IMAGE_TOP_K=8` (defecto); 16 si persiste |
| Corpus con una sola fuente para el tema | «No puedo generar una imagen fundamentada… 1 fuente(s)…» | Ingestar más documentos o reformular |
| BM25 no construido (`/bm25_status` → `ready: false`) | «No puedo generar una imagen fundamentada…» en temas documentados | `curl -X POST http://localhost:8088/rebuild_bm25 -H "Authorization: Bearer $ADMIN_API_TOKEN"` y revisar el log `[BM25]` |
| Open WebUI genera la imagen por su cuenta (toggle 🖼️ activo con Function Calling *Legacy*; en 0.11.4 *Default* equivale a *Native*) | Imagen sin pie ni procedencia | Function Calling **Native** (o *Default*); desactivar *Admin → Images* fuera del canary |
| Ronda 1 del agente más larga que el timeout (modelo pequeño en CPU) | 504 tras `OLLAMA_TIMEOUT_SECONDS` | `OLLAMA_TIMEOUT_SECONDS=600` |
| El agente entra en bucle y agota los tokens | 502; log `truncated at OLLAMA_MAX_OUTPUT_TOKENS` | `GROUNDED_IMAGE_BUILDER_TEMPERATURE=0`, `OLLAMA_MAX_OUTPUT_TOKENS=2048` (el esquema acotado ya limita la salida) |
| Pie de imagen en otro idioma | Pie en inglés con `GROUNDED_IMAGE_CAPTION_MODE=model` | Volver a `template` (defecto); el 3B ignora `GROUNDED_IMAGE_CAPTION_LANGUAGE` |
| El agente copia un hecho documentado en `forbidden_additions` | Antes: «The image instruction failed grounding validation.»; log `instrucción rechazada: Documented facts cannot also be forbidden additions.` | Resuelto: las copias exactas se quitan de los prohibidos antes de validar (log `prohibido(s) idéntico(s) a un hecho documentado`) |
| Instrucción rechazada por el validador | `INVALID_GROUNDING`; log `[grounded-image] instrucción rechazada: …` | Leer el motivo en el log; con modelos pequeños, aplicar los ajustes de las filas anteriores |
| Gemini rechaza el esquema de `generate_image` de Open WebUI | `PROVIDER_INCOMPATIBLE` o 4xx | Revisar el esquema; ajustar el adaptador |
| Mensaje `role=tool` de Open WebUI con forma distinta | `INVALID_TOOL_CALL` en la ronda 2 | Capturar la forma con redacción y ajustar |
| Más de una réplica | Duplicados o fallos de correlación | Mantener exactamente 1 (NO-GO Redis) |
