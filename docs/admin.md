# Administración: usuarios, panel y API (`/admin/v1`)

Esta guía explica cómo entrar en la administración del asistente y qué se puede
gestionar desde ella: la búsqueda en internet, los sitios que incrustan el widget,
su apariencia, el registro de cambios, los administradores y los documentos.

- El **panel** (la página web de administración) se sirve en `/admin/`.
- La **API** que usa el panel está en `/admin/v1`. Responde en JSON.
- Para la API pública del widget, consulta [`docs/widget-api.md`](widget-api.md).

## 1. Crear el primer administrador

Los administradores son usuarios con contraseña guardados en la base de ajustes
(`SETTINGS_DB_PATH`). El primero se crea desde la línea de comandos, en la raíz del
repositorio o dentro del contenedor del backend:

```bash
python -m backend.admin_users create ana
# Contraseña:
# Repite la contraseña:
# Administrador creado: ana
```

Dentro del contenedor (donde los módulos están en la raíz de `/app`):

```bash
docker compose exec backend python -m admin_users create ana   # contenedor rag-backend
```

La contraseña **nunca se escribe en la línea de comandos** (quedaría en el historial
y en la lista de procesos). Se pide por teclado, sin mostrarla, dos veces. Para
scripts, se puede leer de la entrada estándar (una línea, en UTF-8):

```bash
printf '%s\n' "$CONTRASENA_ADMIN" | python -m backend.admin_users create ana --password-stdin
```

Reglas:

- **Usuario:** de 2 a 64 caracteres entre minúsculas, números, punto, guion y guion
  bajo; empieza por letra o número. Las mayúsculas se convierten en minúsculas.
- **Contraseña:** al menos **12 caracteres** (como máximo 1024). Una frase larga es
  más segura y fácil de recordar que una palabra con símbolos.

### Otros comandos

```bash
python -m backend.admin_users list                 # lista y estado (activo, bloqueado, desactivado)
python -m backend.admin_users disable ana          # desactiva y cierra sus sesiones
python -m backend.admin_users enable ana           # vuelve a activar
python -m backend.admin_users reset-password ana   # nueva contraseña, quita el bloqueo y cierra sus sesiones
```

- Código de salida: `0` correcto, `1` cambio rechazado (el mensaje empieza por
  `Error:` y no se guarda nada), `2` comando mal escrito.
- No se puede desactivar al **último administrador activo**.
- Los cambios quedan en el registro de cambios con autor `cli`.

## 2. Entrar

Abre `https://<tu-servidor>/admin/` e inicia sesión con tu usuario y contraseña.

- Tras **5 intentos fallidos seguidos**, la cuenta se bloquea **15 minutos**. Los
  intentos durante el bloqueo no lo alargan. Un operador puede quitar el bloqueo
  antes con `reset-password`.
- El mensaje de error es siempre el mismo («Usuario o contraseña incorrectos.»):
  no revela si el usuario existe, si la contraseña es incorrecta, o si la cuenta
  está bloqueada o desactivada.
- Además, cada dirección IP puede intentar entrar como máximo **10 veces por
  minuto** (`429` si se supera).
- La sesión se cierra tras **8 horas sin actividad** o **24 horas** después de
  entrar, lo que ocurra antes.

Si el panel todavía no está compilado (`admin/dist`), `/admin/` muestra una página
provisional; la API funciona igual.

## 3. Qué hace cada sección de la API

Todas las rutas, salvo `POST /admin/v1/login`, exigen una sesión iniciada; sin ella
responden `401`. Las que cambian algo (`POST`, `PATCH`) exigen también la cabecera
`X-CSRF-Token` (ver «Seguridad»). Los cuerpos se envían como
`Content-Type: application/json`, salvo la subida de documentos.

### Sesión

| Ruta | Qué hace |
|---|---|
| `POST /login` `{"username", "password"}` | Inicia sesión. Devuelve `{"username", "csrf_token", "expires_in"}` y la cookie de sesión. |
| `POST /logout` | Cierra la sesión actual. |
| `GET /me` | Usuario actual y su `csrf_token`. |
| `POST /me/password` `{"current", "new"}` | Cambia tu contraseña. Cierra tus **otras** sesiones (la actual sigue abierta). |

### Resumen: `GET /overview`

Estado del backend, del índice BM25, número de sitios (total y activos), modo de la
búsqueda en internet, proveedor y consumo del presupuesto, y los 10 últimos cambios.

### Ajustes globales: `GET /settings` y `PATCH /settings`

`GET` devuelve cada ajuste con su valor efectivo y su origen:

- `db`: guardado desde la administración;
- `env`: tomado de una variable de entorno (solo `web_search.mode`, con
  `WEB_SEARCH_MODE`, y `web_search.shadow`, con `WEB_SEARCH_GATE_SHADOW`);
- `default`: valor por defecto del código.

| Clave | Qué controla |
|---|---|
| `web_search.mode` | Búsqueda en internet: `off` (nunca), `fallback` (solo si el fondo documental no basta) o `always`. |
| `web_search.shadow` | Modo sombra: `true` solo registra lo que haría, sin cambiar las respuestas. |
| `web_search.enabled` | Valor por defecto de los sitios (cada sitio puede cambiarlo). |
| `chat.sources_display` | Cómo se muestran las fuentes en el widget: `hidden`, `list` o `collapsed`. |
| `site.display_name`, `site.greeting`, `site.suggestions`, `site.tone`, `site.theme` | Valores por defecto de todos los sitios (nombre, saludo, preguntas sugeridas, tono y apariencia). |
| `rate_limit.per_minute` | Solicitudes por minuto por sitio e IP en el widget (1-120). |

`PATCH` recibe solo las claves que quieras cambiar, por ejemplo:

```json
{"web_search.mode": "off", "site.tone": "usted"}
```

- Todo se aplica **en caliente**, sin reiniciar. El modo y la sombra de la búsqueda
  en internet cambian al momento para todas las conversaciones.
- **Todo o nada:** si una clave no es válida, la respuesta es `422` con el motivo
  (por ejemplo `Valor inválido para site.tone: debe ser uno de tu, usted, no 'vos'`)
  y **no se guarda ninguna**.
- `null` borra el valor guardado y vuelve al valor por defecto (no se admite para
  `web_search.mode` ni `web_search.shadow`).
- Cada cambio queda en el registro con tu usuario como autor.

Los valores y su validación (colores, contraste, presets) se describen en
[`docs/widget-api.md`](widget-api.md#configuración-por-sitio).

### Sitios

| Ruta | Qué hace |
|---|---|
| `GET /sites` | Lista los sitios. |
| `POST /sites` `{"id", "name", "origins"}` | Crea un sitio y devuelve su clave pública `pk_...` (`201`). |
| `GET /sites/{id}` | El sitio, cada ajuste con su valor efectivo y su origen (`site`, `global` o `default`) y la configuración pública que verá el widget. |
| `PATCH /sites/{id}` | Cambia `name`, `origins`, `enabled` y `settings` (un objeto con claves `site.*`, `chat.sources_display`, `web_search.enabled` o `rate_limit.per_minute`; `null` quita el valor propio del sitio). Todo o nada. |
| `POST /sites/{id}/rotate-key` | Genera una clave nueva. La anterior deja de funcionar y se cierran las sesiones del widget de ese sitio. |
| `GET /sites/{id}/snippet` | El código HTML listo para copiar, en los tres modos. |
| `POST /sites/{id}/preview-config` | Comprueba un borrador de apariencia **sin guardarlo** (ver abajo). |

#### Código para incrustar: `snippet`

Devuelve el código de los tres modos del widget:

- `bubble`: burbuja flotante que abre el chat.
- `inline`: el chat dentro de la página, en un contenedor `<div id="asistente-ibero">`.
- `page`: el chat a página completa, para una página propia (por ejemplo
  `/asistente`). Es un `<div id="asistente-ibero" style="min-height: 100vh">` más el
  script con `data-mode="page"`: el chat rellena ese contenedor, con todo el alto de
  la ventana. Es lo que dice la pista «El chat ocupa toda la página» de la sección
  **Instalación** del panel. Ver [Instalación en HTML](widget/instalacion-html.md#forma-3-página-completa).

```html
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js"
        data-site-key="pk_..." data-mode="bubble" defer></script>
```

La dirección del backend sale de `PUBLIC_BASE_URL` o, si no está definida, de la
dirección con la que se abrió el panel. Detrás de un proxy, define
`PUBLIC_BASE_URL` con la dirección pública.

#### Vista previa: `preview-config`

Recibe los mismos campos que la configuración pública del widget: `display_name`,
`greeting`, `suggestions`, `tone`, `theme` y `sources_display`. Devuelve
`{"config": ...}` con la configuración combinada (los colores, completos), o `422`
con el motivo si no es válida, por ejemplo si un par de colores no alcanza el
contraste AA. No guarda nada: el panel la usa para la vista previa en vivo.

### Registro de cambios: `GET /audit?limit=&offset=&scope=`

Los cambios más recientes primero. `limit` entre 1 y 200 (50 por defecto), `offset`
para paginar y `scope` para filtrar por ámbito exacto: `global`, `site:<id>` o
`admin` (administradores). Nunca incluye contraseñas ni sus huellas.

### Administradores

| Ruta | Qué hace |
|---|---|
| `GET /users` | Lista los administradores (usuario, alta, último acceso, desactivado, bloqueado). |
| `POST /users` `{"username", "password"}` | Crea un administrador (`201`). |
| `PATCH /users/{usuario}` `{"disabled": true}` | Desactiva o activa. No puedes desactivarte a ti mismo ni desactivar al último administrador activo (`409`). Desactivar cierra sus sesiones. |

### Contenido

| Ruta | Qué hace |
|---|---|
| `POST /content/ingest` | Sube un PDF (`multipart/form-data`, campo `file`; opcionales `ocr` y `force` con `true`). Usa la misma ingesta que `/ingest`: omite duplicados y reconstruye BM25 si está activado. |
| `POST /content/rebuild-bm25` | Reconstruye el índice léxico BM25. |
| `GET /content/status` | Estado del índice BM25. |

- El tamaño máximo del PDF es `ADMIN_MAX_UPLOAD_MB` (100 MB por defecto). Se
  comprueba **mientras se recibe**: un archivo mayor recibe `413` y no se procesa.
- Si algo falla, la respuesta no incluye detalles internos: trae un mensaje y un
  `error_id`. Búscalo en el log del backend.

## 4. Seguridad

- **Cookie de sesión** `admin_session`: `HttpOnly` (el JavaScript de la página no
  puede leerla), `SameSite=Strict` (el navegador no la envía desde otros sitios),
  `Path=/admin` y `Secure` (solo por HTTPS). En la base se guarda solo una huella
  (SHA-256) del valor, nunca el valor.
- **CSRF:** cada petición que cambia algo debe llevar la cabecera
  `X-CSRF-Token` con el valor que devuelven `/login` y `/me`. Sin ella, o con otro
  valor, la respuesta es `403` y no se cambia nada. También se rechaza (`403`) una
  petición cuyo `Origin` no sea este servidor.
- **Contraseñas:** se guardan con `scrypt` y sal aleatoria; nunca en claro.
- **Bloqueo:** 5 fallos seguidos bloquean la cuenta 15 minutos.
- **Cabeceras:** el panel se sirve con una política de contenido estricta (CSP), no
  se puede incrustar en otras páginas (`X-Frame-Options: DENY`) y las respuestas de
  la API no se guardan en caché (`Cache-Control: no-store`).
- **`ADMIN_COOKIE_INSECURE=1` solo para desarrollo local.** Quita el atributo
  `Secure` para poder entrar por `http://localhost`. **Nunca** lo uses en un
  servidor accesible desde fuera: la cookie viajaría sin cifrar.
- **Una sola réplica:** el límite de intentos por IP vive en la memoria del proceso,
  igual que los del widget.
- **Detrás de un proxy:** la imagen del backend arranca uvicorn con
  `--proxy-headers`; define `FORWARDED_ALLOW_IPS=<IP del proxy>` en `.env` (por
  defecto `127.0.0.1`) para que el límite por IP use la IP real, y sirve el panel por
  HTTPS. Ver [Puesta en marcha](widget/puesta-en-marcha.md#https-y-proxy-inverso).

`/admin/web-search` (con `WEB_SEARCH_ADMIN_TOKEN`) y los endpoints de mantenimiento
con `ADMIN_API_TOKEN` (`/ingest`, `/rebuild_bm25`, ...) siguen funcionando igual;
el panel es una alternativa con usuarios, no los sustituye.

## 5. Variables de entorno

| Variable | Defecto | Uso |
|---|---|---|
| `SETTINGS_DB_PATH` | `/app/data/settings.db` | Base SQLite con ajustes, sitios, administradores, sesiones y registro de cambios. Sin ella, `/admin/v1` responde `503`. |
| `ADMIN_COOKIE_INSECURE` | (vacío) | `1` quita `Secure` de la cookie. **Solo** para `http://localhost`. |
| `PUBLIC_BASE_URL` | (dirección de la petición) | Dirección pública del backend para el código de incrustación, por ejemplo `https://chat.ejemplo.es`. |
| `ADMIN_MAX_UPLOAD_MB` | `100` | Tamaño máximo de un PDF subido desde el panel (1-10000). Un valor no válido impide arrancar. |
| `ADMIN_DIST_DIR` | `<repositorio>/admin/dist` | Carpeta con el panel compilado (`index.html` y `assets/`). |

## 6. Base de datos

Al arrancar, el backend actualiza la base de ajustes al **esquema v3**: añade las
tablas `admin_users` y `admin_sessions` sin tocar los ajustes, los sitios ni el
registro existentes. Una versión anterior del backend (que solo conoce el esquema
v2) no abre una base v3: al arrancar registra el aviso «base de ajustes no
disponible», **no la modifica** y funciona solo con las variables de entorno. Mientras
tanto, los cambios de ajustes no se guardan y, sin base, no hay sitios: el widget
responde `404` en todas sus rutas. Al volver a la versión nueva todo sigue donde estaba.
