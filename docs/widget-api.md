# API del widget (`/widget/v1`)

Referencia técnica de la API pública que usa el chatbot incrustable: sitios,
configuración por sitio, sesiones, chat en streaming, la página del iframe y sus
archivos. La versión 1 es **solo texto** (sin imágenes).

> Esta página es para quien opera el backend. La guía para integrar el widget en una
> página web está en [`docs/widget/`](widget/README.md).

## Cómo funciona

1. La página anfitriona carga el widget, que abre un **iframe servido por este
   backend** (`/widget/v1/frame?key=pk_...`).
2. El iframe pide la configuración pública del sitio (`/config`) y una **sesión**
   (`/session`), y conversa con `/chat` enviando el token de sesión.
3. Como el iframe vive en el origen del backend, el navegador no necesita CORS. La
   restricción a los sitios autorizados se hace con:
   - la cabecera `Content-Security-Policy: frame-ancestors` del iframe, con los
     orígenes permitidos del sitio (otra página no puede incrustarlo);
   - la clave pública del sitio (identifica al sitio; **no es secreta**);
   - tokens de sesión firmados de corta duración (30 minutos);
   - límites de solicitudes por IP y por sitio.

## Activación: `WIDGET_SESSION_SECRET`

La API está **desactivada por defecto**: sin `WIDGET_SESSION_SECRET` (o con el valor
vacío) **todas** las rutas de `/widget/v1` responden `404`, igual que los endpoints
de mantenimiento sin `ADMIN_API_TOKEN`.

Genera un secreto largo y aleatorio y guárdalo en el `.env` del backend:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```env
WIDGET_SESSION_SECRET=pega-aquí-el-valor-generado
```

- Se lee en cada solicitud: no hace falta reiniciar para activarlo o desactivarlo.
- Cambiarlo invalida al momento todas las sesiones abiertas (los widgets piden una
  nueva sesión).
- No lo compartas ni lo pongas en el código del sitio anfitrión: solo lo usa el
  backend para firmar los tokens.

La API también necesita la base de ajustes (`SETTINGS_DB_PATH`), donde se guardan
los sitios. Si no se puede abrir, `/widget/v1` responde `404` y el log lo indica.

### Otras variables

| Variable | Defecto | Uso |
|---|---|---|
| `WIDGET_SESSION_SECRET` | (vacío: API desactivada) | Firma de los tokens de sesión (HMAC-SHA256). |
| `WIDGET_IP_RATE_PER_MINUTE` | `60` | Límite global por IP para `/config` y `/session` (1-10000). `/frame` y `/assets` tienen 4 veces este valor. |
| `WIDGET_DIST_DIR` | `<repositorio>/widget/dist` | Carpeta con la compilación del widget (`index.html` y `assets/`). |
| `SETTINGS_DB_PATH` | `/app/data/settings.db` | Base SQLite con los ajustes, los sitios y el registro de cambios. |

## Sitios

Cada sitio que incrusta el widget tiene:

| Campo | Descripción |
|---|---|
| `id` | Identificador corto: minúsculas, números y guiones; empieza por letra o número; máximo 63 caracteres. Ejemplo: `museo-jaen`. |
| `name` | Nombre descriptivo (1-100 caracteres). Solo para la administración. |
| `public_key` | Clave pública `pk_...` (32 caracteres tras el prefijo). Va en el código del widget. |
| `allowed_origins` | Orígenes exactos que pueden incrustar el widget (máximo 20). |
| `enabled` | Un sitio desactivado es invisible para la API pública (`404`) y sus sesiones dejan de valer. |
| `created_at` | Fecha de alta (UTC). |

### Orígenes permitidos

Un origen es `esquema://host[:puerto]`, exactamente lo que el navegador envía como
origen de la página anfitriona:

- Válidos: `https://www.museo.es`, `https://museo.es:8443`, `http://localhost:5173`.
- Se normalizan: minúsculas y sin el puerto por defecto (`https://Museo.es:443` queda
  `https://museo.es`).
- **No** se admiten comodines (`*`, `https://*.museo.es`), rutas ni barra final
  (`https://museo.es/`), consultas, fragmentos, usuario, esquemas distintos de
  `http`/`https` ni dominios con tildes (usa su forma punycode, `xn--...`).
- `www.museo.es` y `museo.es` son orígenes distintos: añade los dos si hace falta.
- Sin orígenes, el iframe no se puede incrustar en ninguna página
  (`frame-ancestors 'none'`).

### CLI de operadores

Hasta que exista el panel de administración, los sitios se gestionan desde la
línea de comandos, en la raíz del repositorio (o dentro del contenedor del
backend). Usa la base indicada en `SETTINGS_DB_PATH`.

```bash
# Crear un sitio (se puede repetir --origin)
python -m backend.sites create museo-jaen --name "Museo de Jaén" --origin https://www.museo.es
# Sitio creado: museo-jaen (Museo de Jaén)
# Clave pública: pk_...
# Orígenes permitidos: https://www.museo.es

# Listar
python -m backend.sites list

# Reemplazar los orígenes (todos los que deban quedar)
python -m backend.sites origins museo-jaen https://www.museo.es https://museo.es
# Dejarlo sin orígenes
python -m backend.sites origins museo-jaen --clear

# Desactivar y volver a activar
python -m backend.sites disable museo-jaen
python -m backend.sites enable museo-jaen

# Generar una clave nueva (la anterior deja de funcionar y se cierran las sesiones)
python -m backend.sites rotate-key museo-jaen
```

- `--actor NOMBRE` (antes del comando) indica quién hace el cambio; por defecto `cli`.
- Código de salida: `0` correcto, `1` cambio rechazado (el mensaje empieza por
  `Error:` y no se guarda nada), `2` comando mal escrito.
- Cada cambio queda en el registro de cambios (`audit_log`) con ámbito
  `site:<id>` y las claves `site.created`, `site.allowed_origins`, `site.enabled`
  o `site.public_key`. Un cambio que no cambia nada no se registra.

## Configuración por sitio

Los valores se buscan en este orden: **ámbito del sitio** (`site:<id>`), luego
**global** (`global`) y, si no hay ninguno, el **valor por defecto** del código.
Un valor guardado que no sea válido (por ejemplo, editado a mano) se ignora y se usa
el siguiente nivel. Todos se aplican en caliente, sin reiniciar.

| Clave | Valores | Defecto |
|---|---|---|
| `site.display_name` | Texto de 1 a 60 caracteres. | `Asistente Íbero UJA` |
| `site.greeting` | Texto de hasta 300 caracteres (puede quedar vacío). | `¡Hola! Soy el Asistente Íbero UJA. Pregúntame sobre arqueología íbera.` |
| `site.suggestions` | Lista de hasta 4 preguntas de 1 a 120 caracteres. | `[]` |
| `site.tone` | `tu` (cercano) o `usted` (formal). | `tu` |
| `site.theme` | Objeto con `preset`, `colors`, `logo_url` y `position` (ver abajo). | `{"preset": "ceramica", "colors": {}, "logo_url": "", "position": "bottom-right"}` |
| `chat.sources_display` | `hidden`, `list` o `collapsed`. | `collapsed` |
| `web_search.enabled` | `true` o `false`. Solo puede **restringir** (ver abajo). | `true` |
| `rate_limit.per_minute` | Entero de 1 a 120: solicitudes por minuto por sitio e IP. | `20` |

Un valor rechazado no cambia nada: ni el ajuste ni el registro de cambios. El
mensaje de error nombra la clave y el motivo, por ejemplo
`Valor inválido para site.tone: debe ser uno de tu, usted, no 'vos'`.

Lo normal es cambiar los ajustes desde el panel de administración
(`/admin/`, ver [docs/admin.md](admin.md)). También se pueden escribir con el
almacén de ajustes desde Python, con ámbito `global` o `site:<id>`:

```python
from backend.settings_store import SettingsStore
s = SettingsStore("/app/data/settings.db")
s.set("site.tone", "usted", actor="operador", scope="site:museo-jaen")
```

### Apariencia: `site.theme`

| Campo | Valores | Defecto |
|---|---|---|
| `preset` | Estilo visual: `ceramica` (Cerámica íbera), `cuaderno` (Cuaderno de excavación) o `habitual` (Lo habitual). | `ceramica` |
| `colors` | Colores propios (opcional, ver abajo). Cada color que falte toma el valor del estilo. | `{}` |
| `logo_url` | URL `https://` del logo (máximo 500 caracteres) o vacío. | vacío |
| `position` | Posición de la burbuja: `bottom-right` o `bottom-left`. | `bottom-right` |

Los campos que no indiques toman su valor por defecto. Por ejemplo,
`{"preset": "cuaderno"}` guarda el estilo Cuaderno con su paleta, sin logo y abajo
a la derecha. Un `preset` que no sea uno de los tres se rechaza.

#### Colores: `site.theme.colors`

Para adaptar el widget al sistema donde se instala, cada sitio puede cambiar los
colores del estilo. Todos son opcionales y se escriben como `#RRGGBB` (mayúsculas o
minúsculas; se guardan en minúsculas):

| Color | Dónde se usa |
|---|---|
| `primary` | Color de acción: botón de enviar y acentos. |
| `on_primary` | Texto sobre el color de acción. |
| `header_bg` | Fondo de la cabecera. |
| `header_text` | Texto de la cabecera. |
| `background` | Fondo del panel. |
| `surface` | Burbuja del asistente. |
| `text` | Texto general. |
| `user_bubble` | Burbuja de la persona usuaria. |
| `user_text` | Texto de la burbuja de la persona usuaria. |

Se guardan solo los colores que indiques; los demás salen del estilo elegido. Si
cambias de estilo, tus colores se mantienen y el resto pasa a ser el del estilo
nuevo.

Colores de cada estilo (tomados de las maquetas aprobadas en
`.impeccable/mocks/decision/`):

| Color | `ceramica` | `cuaderno` | `habitual` |
|---|---|---|---|
| `primary` | `#6b2a1e` | `#ff4f8b` | `#2563eb` |
| `on_primary` | `#f2e6d6` | `#1e1712` | `#ffffff` |
| `header_bg` | `#d9b48f` | `#3b2a1e` | `#2563eb` |
| `header_text` | `#1e1712` | `#e6e0d3` | `#ffffff` |
| `background` | `#f2e6d6` | `#e6e0d3` | `#ffffff` |
| `surface` | `#e7ccae` | `#efeadf` | `#f3f4f6` |
| `text` | `#1e1712` | `#1e1712` | `#111827` |
| `user_bubble` | `#6b2a1e` | `#3b2a1e` | `#2563eb` |
| `user_text` | `#f2e6d6` | `#e6e0d3` | `#ffffff` |

**Contraste mínimo.** Para que el widget sea legible, estos pares de texto y fondo
deben alcanzar el nivel AA de WCAG (contraste de al menos **4,5:1**):

- `on_primary` sobre `primary`
- `header_text` sobre `header_bg`
- `text` sobre `background`
- `text` sobre `surface`
- `user_text` sobre `user_bubble`

Un par se comprueba cuando indicas al menos uno de sus dos colores; el otro, si
falta, sale del estilo. Por ejemplo, con `{"preset": "habitual", "colors":
{"primary": "#7fb2ff"}}` se comprueba `#ffffff` (el `on_primary` del estilo) sobre
`#7fb2ff`, y se rechaza:

```
Valor inválido para site.theme: el par on_primary/primary (#ffffff sobre #7fb2ff)
tiene un contraste de 2.16:1 y WCAG AA exige al menos 4.5:1
```

La cifra se trunca (nunca se redondea hacia arriba), así que un par que no llega
nunca aparece como `4.50:1`. Si cambias un color de acción claro, cambia también su
texto (`on_primary`) a uno oscuro en el mismo valor.

Otros rechazos: un color que no sea `#RRGGBB` (`#123`, `azul`, `#GGGGGG`), un
nombre de color desconocido o un campo desconocido en el tema.

**Compatibilidad: `primary` en la raíz.** Se sigue aceptando `{"primary": "#1e3a5f"}`
en la raíz del tema como alias de `colors.primary`; se guarda dentro de `colors`. Si
das los dos, deben coincidir; si no, se rechaza (`primary y colors.primary no
coinciden; usa solo colors.primary`).

Ejemplo completo:

```json
{
  "preset": "habitual",
  "colors": {
    "primary": "#004B87", "on_primary": "#FFFFFF",
    "header_bg": "#00213F", "header_text": "#F5F5F5",
    "background": "#FFFFFF", "surface": "#EEF2F7", "text": "#1A1A1A",
    "user_bubble": "#004B87", "user_text": "#FFFFFF"
  },
  "logo_url": "https://www.museo.es/logo.svg",
  "position": "bottom-left"
}
```

### Búsqueda en internet por sitio: `web_search.enabled`

- `false` desactiva la búsqueda en internet en las respuestas de ese sitio, **solo
  para sus solicitudes**: el modo global (`/admin/web-search`) no cambia y los demás
  sitios siguen igual. Sin búsqueda web, si el fondo documental no basta, el asistente
  lo dice en lugar de buscar fuera.
- `true` no puede ampliar el modo global: si el modo global es `off`, ningún sitio
  puede buscar en internet. Con `fallback` o `always`, se aplica el modo global.
- Un sitio puede volver a activarla aunque el valor `global` de `web_search.enabled`
  sea `false` (ese valor global es solo el valor por defecto de los sitios), pero
  nunca por encima del modo global `off`.

### Tono

`site.tone` y `site.display_name` se convierten en una instrucción de sistema que
añade el backend en cada pregunta (el cliente no puede enviar mensajes de sistema):

- `tu`: «Trata a la persona usuaria de tú, con un tono cercano, claro y amable.»
- `usted`: «Trata a la persona usuaria de usted, con un tono formal, claro y respetuoso.»

## Endpoints

Todas las rutas responden `404` con `{"detail": "Not Found"}` si
`WIDGET_SESSION_SECRET` no está definido.

### `GET /widget/v1/config?key=pk_...`

Configuración **pública** del sitio, para pintar el widget:

```json
{
  "site": "museo-jaen",
  "display_name": "Asistente Íbero UJA",
  "greeting": "¡Hola! Soy el Asistente Íbero UJA. Pregúntame sobre arqueología íbera.",
  "suggestions": ["¿Qué es un oppidum?"],
  "tone": "tu",
  "theme": {
    "preset": "ceramica",
    "colors": {
      "primary": "#6b2a1e", "on_primary": "#f2e6d6",
      "header_bg": "#d9b48f", "header_text": "#1e1712",
      "background": "#f2e6d6", "surface": "#e7ccae", "text": "#1e1712",
      "user_bubble": "#6b2a1e", "user_text": "#f2e6d6"
    },
    "logo_url": "",
    "position": "bottom-right"
  },
  "sources_display": "collapsed"
}
```

- `theme.colors` llega siempre **completo**: la paleta del estilo con los colores
  propios del sitio encima.
- Nunca incluye los orígenes permitidos, la clave, el límite de solicitudes, la
  búsqueda web ni secretos.
- Clave desconocida, mal formada, ausente o de un sitio desactivado: `404` con
  `{"detail": "Not Found"}` (la misma respuesta en todos los casos).
- Cuenta para el límite global por IP.

### `POST /widget/v1/session`

Cuerpo: `{"key": "pk_..."}`. Respuesta:

```json
{"token": "v1.<datos>.<firma>", "expires_in": 1800}
```

- El token dura **30 minutos**. Está firmado con HMAC-SHA256 y
  `WIDGET_SESSION_SECRET`, e incluye el sitio, una huella de la clave pública, la
  caducidad y un valor aleatorio. La firma se comprueba en tiempo constante.
- Deja de valer antes de caducar si el sitio se desactiva, si se rota su clave o si
  cambia `WIDGET_SESSION_SECRET`.
- Clave desconocida o sitio desactivado: `404`. Cuerpo que no sea JSON con `key`
  de texto: `422` con `{"detail": "Solicitud no válida."}`.
- Cuenta para el límite global por IP y para el límite del sitio por IP.

### `POST /widget/v1/chat`

Cabecera `Authorization: Bearer <token>`. Cuerpo:

```json
{
  "messages": [
    {"role": "user", "content": "¿Qué es Giribaile?"}
  ],
  "stream": true,
  "key": "pk_..."
}
```

- `messages`: de 1 a **20** mensajes, solo roles `user` y `assistant`, contenido
  **de texto** de hasta **4000** caracteres cada uno. El último debe ser de la
  persona usuaria y no puede estar vacío.
- `stream` (opcional, `true` por defecto): con `true` la respuesta es SSE; con
  `false`, un JSON con la forma de OpenAI (`choices[0].message.content`).
- `key` (opcional): si se envía, debe ser la clave del sitio de la sesión.
- El cuerpo admite como máximo 512 KiB (`413` si es mayor).

La respuesta en streaming usa el formato de OpenAI (`text/event-stream`, trozos
`chat.completion.chunk`, y termina con `data: [DONE]`):

```
data: {"id": "...", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"role": "assistant", "content": "..."}, ...}]}

data: [DONE]
```

El chat usa el mismo proceso que `/v1/chat/completions` (recuperación en el fondo
documental, puerta de búsqueda web y modelo), con la configuración del sitio: tono,
forma de mostrar las fuentes (`chat.sources_display`) y búsqueda web.

Errores:

| Código | Cuándo | Cuerpo |
|---|---|---|
| `401` | Falta el token, es inválido, caducó, el sitio está desactivado, se rotó su clave o `key` no coincide. Incluye `WWW-Authenticate: Bearer`. | `{"detail": "Sesión no válida o caducada."}` |
| `413` | Cuerpo demasiado grande. | `{"detail": "La solicitud es demasiado grande."}` |
| `422` | Mensajes no válidos. | `{"detail": "<motivo>"}`, por ejemplo `Solo se admiten mensajes con rol user o assistant.` |
| `429` | Límite de solicitudes superado. | Ver abajo. |
| `502` | Falló el modelo o el proceso de respuesta. | `{"detail": "No se pudo generar la respuesta. Inténtalo de nuevo más tarde.", "error_id": "<32 hex>"}` |

Los errores `502` no incluyen detalles internos; búscalos en el log del backend por
su `error_id`.

### `GET /widget/v1/frame?key=pk_...`

Página HTML del iframe: `widget/dist/index.html` si existe la compilación del
widget, o una página provisional en español si todavía no. Cabeceras:

- `Content-Security-Policy: frame-ancestors <orígenes permitidos>`, o
  `frame-ancestors 'none'` si el sitio no tiene orígenes.
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Cache-Control: no-store`

Clave desconocida, ausente o de un sitio desactivado: `404` con una **página HTML**
pequeña en español, «El asistente no está disponible en este sitio.», en lugar de
JSON, para que el iframe no muestre texto técnico. Es la misma página en todos los
casos, sin recursos externos ni datos del sitio, y por eso lleva
`frame-ancestors *` (además de las otras tres cabeceras). Sin
`WIDGET_SESSION_SECRET` sigue siendo el `404` JSON de todas las rutas.

Cuenta para el límite de carga por IP (ver [Límites](#límites-de-solicitudes)).

### `GET /widget/v1/assets/<ruta>`

Archivos de `widget/dist/assets/` (JavaScript, CSS, fuentes, imágenes) con
`X-Content-Type-Options: nosniff`. Solo se sirven rutas relativas simples dentro de
esa carpeta: `..`, rutas absolutas, barras invertidas, segmentos que empiezan por
punto o cualquier ruta que salga de la carpeta responden `404`.

Cuenta para el límite de carga por IP.

## Límites de solicitudes

| Límite | Clave | Valor |
|---|---|---|
| Global por IP | IP | `WIDGET_IP_RATE_PER_MINUTE` (60/min) en `/config` y `/session`. |
| Carga por IP | IP | 4 × `WIDGET_IP_RATE_PER_MINUTE` (240/min) en `/frame` y `/assets`, juntos. Es aparte del global: cargar páginas no gasta el cupo de la API. |
| Sesión por sitio | sitio + IP | `rate_limit.per_minute` del sitio (20/min) en `/session`. |
| Chat por sitio | sitio + IP | `rate_limit.per_minute` del sitio (20/min) en `/chat`. |

Al superarlo, la respuesta es `429` con la cabecera `Retry-After` (segundos) y
`{"detail": "Demasiadas solicitudes. Espera un momento y vuelve a intentarlo."}`.

Cómo cuenta: cada clave tiene una «cubeta» con tantas fichas como el límite por
minuto, que se rellena poco a poco (con 20/min, una ficha cada 3 segundos).

**Una sola réplica.** Los contadores viven en la memoria del proceso: si hubiera
varias réplicas del backend, cada una contaría por su cuenta, y un reinicio los pone
a cero. Es lo previsto para el despliegue actual (una réplica). Se guardan como
máximo 10 000 claves; cuando se llena, se descarta la menos usada recientemente.

**Detrás de un proxy.** La IP es la de la conexión. La imagen del backend arranca
uvicorn con `--proxy-headers --forwarded-allow-ips=$FORWARDED_ALLOW_IPS` (por defecto
`127.0.0.1`): define `FORWARDED_ALLOW_IPS` en `.env` con la IP del proxy inverso; si
no, todas las solicitudes parecerán venir del proxy y compartirán límite. Ver
[Puesta en marcha](widget/puesta-en-marcha.md#https-y-proxy-inverso).

## Endpoints de mantenimiento: token antes de leer el cuerpo

`/ingest`, `/rebuild_bm25`, `/retrieve_debug` y `/rerank_test` comprueban
`ADMIN_API_TOKEN` **antes de leer el cuerpo** de la solicitud: una subida sin token
no se carga en memoria y un JSON mal formado sin token recibe `401` (no `422`).
Sin `ADMIN_API_TOKEN` siguen respondiendo `404`; con token incorrecto o ausente,
`401` con `WWW-Authenticate: Bearer`. La comprobación de cada ruta se mantiene como
segunda capa.

## Base de datos

Los sitios se guardan en la tabla `sites` de la base de ajustes. Al arrancar, el
backend actualiza la base al esquema vigente (v3: añade las tablas de sitios y de
usuarios y sesiones del panel, sin tocar los ajustes existentes). Una versión
anterior del backend no abre una base más nueva: la ignora y usa las variables de
entorno.
