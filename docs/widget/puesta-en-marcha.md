# Puesta en marcha del servidor del asistente

Esta guía es para quien instala y mantiene el **servidor** del asistente (el backend en
Docker). Al terminar tendrás:

- el chat incrustable (`/widget/v1`) activado;
- el panel de administración (`/admin/`) con su primer administrador;
- el primer sitio creado, con su código listo para enviar a quien lo va a instalar.

Referencias técnicas: [API del widget](../widget-api.md) y
[Administración](../admin.md). La guía para quien instala el chat en su web está en
[docs/widget/README.md](README.md).

## 1. Requisitos

- **Docker** con **Docker Compose v2** (el servidor ya funciona con
  `docker compose up -d`; ver el [README](../../README.md)).
- **Node.js** `20.19` o posterior, o `22.12` o posterior (incluye `npm`), solo para
  **compilar** el chat y el panel. Comprueba la versión con `node -v`.
- Para producción, un **nombre de dominio con HTTPS** (ver
  [HTTPS y proxy inverso](#https-y-proxy-inverso)).

## 2. Variables de entorno

Se ponen en el archivo `.env` de la raíz del repositorio (el que lee
`docker-compose.yml`). **Nunca** subas ese archivo al repositorio.

| Variable | Obligatoria | Defecto | Para qué |
|---|---|---|---|
| `WIDGET_SESSION_SECRET` | **Sí**, para el chat | vacío | Firma los permisos temporales del chat. **Sin ella, todo `/widget/v1` responde `404`** (el chat no aparece en ninguna web). |
| `ADMIN_API_TOKEN` | Recomendada | vacío | Token de los endpoints de mantenimiento (`/ingest`, `/rebuild_bm25`, `/retrieve_debug`, `/rerank_test`). Sin él responden `404`. El panel no lo necesita. |
| `PUBLIC_BASE_URL` | Sí, en producción | la dirección de la petición | Dirección pública del servidor, por ejemplo `https://chat.ejemplo.es` (sin `/` final). El panel la usa para el **código de instalación**. |
| `ADMIN_COOKIE_INSECURE` | Solo en local | vacío | `1` permite entrar al panel por `http://localhost`. **Nunca en un servidor accesible desde fuera.** |
| `ADMIN_MAX_UPLOAD_MB` | No | `100` | Tamaño máximo de un PDF subido desde el panel (1-10000). Un valor no válido impide arrancar. |
| `WIDGET_IP_RATE_PER_MINUTE` | No | `60` | Aperturas del chat por minuto y por IP en todo el servidor (1-10000). Un valor no válido impide arrancar. |
| `CORS_ALLOW_ORIGINS` | No | vacío | Déjala **vacía**. El chat no la necesita (funciona dentro de un `iframe` del propio servidor). Solo sirve para llamar a la API del backend directamente desde otra web. |

`docker-compose.yml` ya fija, para el contenedor del backend, `SETTINGS_DB_PATH`
(`/app/data/settings.db`), `WIDGET_DIST_DIR` (`/app/widget/dist`) y `ADMIN_DIST_DIR`
(`/app/admin/dist`). No hace falta ponerlas en `.env`.

### Generar los secretos

`WIDGET_SESSION_SECRET` y `ADMIN_API_TOKEN` deben ser **largos y aleatorios**, y
distintos entre sí. Genera uno para cada variable.

**Linux o macOS** (terminal):

```bash
openssl rand -base64 48 | tr '+/' '-_' | tr -d '=\n'; echo
```

o, con Python:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

**Windows** (PowerShell, sin instalar nada):

```powershell
$b = New-Object byte[] 48; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b).TrimEnd('=').Replace('+','-').Replace('/','_')
```

o, si tienes Python:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copia el resultado en `.env`:

```env
WIDGET_SESSION_SECRET=pega-aquí-el-primer-valor
ADMIN_API_TOKEN=pega-aquí-el-segundo-valor
PUBLIC_BASE_URL=https://chat.ejemplo.es
```

En local, para probar por `http://localhost:8088`:

```env
WIDGET_SESSION_SECRET=pega-aquí-el-primer-valor
ADMIN_COOKIE_INSECURE=1
```

> Cambiar `WIDGET_SESSION_SECRET` cierra al momento todas las conversaciones abiertas
> (el chat pide permisos nuevos solo). No cambia nada más.

## 3. Compilar el chat y el panel

El chat (`widget/`) y el panel (`admin/`) son aplicaciones web que hay que compilar una
vez, y de nuevo cada vez que se actualicen. Desde la raíz del repositorio:

**Windows** (PowerShell):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-frontend.ps1
```

**Linux o macOS**:

```bash
bash scripts/build-frontend.sh
```

Cada script ejecuta `npm ci` y `npm run build` en `widget/` y, si existe
`admin/package.json`, en `admin/`. Se detiene con un mensaje en español si algo falla.

**Qué vas a ver:** al final, `Listo.` y dos carpetas nuevas: `widget/dist` y
`admin/dist`.

`docker-compose.yml` monta esas carpetas, **en solo lectura**, dentro del contenedor del
backend. Si recompilas con el backend arrancado, los cambios se ven sin reiniciar. Si no
se vieran, ejecuta `docker compose restart backend`.

> Compila **antes** de arrancar el backend por primera vez. Si `widget/dist` o
> `admin/dist` no existen, Docker crea carpetas vacías y el servidor muestra páginas
> provisionales («El asistente todavía no está disponible en este servidor», «El panel
> de administración todavía no está compilado en este servidor»).

## 4. Arrancar (o aplicar los cambios del `.env`)

```bash
docker compose up -d --build backend
```

> `docker compose restart` **no** vuelve a leer el `.env`. Después de cambiar una
> variable, usa siempre `docker compose up -d backend`, que recrea el contenedor.

**Comprueba** que el chat está activo: abre
`http://localhost:8088/widget/v1/assets/widget.js` (o la dirección pública). Debe
mostrarse un archivo de código JavaScript. Si sale `{"detail":"Not Found"}`, falta
`WIDGET_SESSION_SECRET` o falta compilar el chat.

## 5. Crear el primer administrador

```bash
docker compose exec backend python -m admin_users create ana
```

Pide la contraseña dos veces, sin mostrarla (mínimo 12 caracteres). Responde
`Administrador creado: ana`.

Entra en `https://chat.ejemplo.es/admin/` (en local, `http://localhost:8088/admin/` con
`ADMIN_COOKIE_INSECURE=1`) con ese usuario. Más comandos y reglas en
[Administración](../admin.md#1-crear-el-primer-administrador).

## 6. Crear el primer sitio

Un **sitio** es cada web que va a mostrar el chat. Tiene su clave y sus dominios
permitidos.

**Desde el panel** (recomendado):

1. Pulsa **Nuevo sitio**.
2. Rellena **Identificador** (por ejemplo `museo-jaen`; no se puede cambiar después),
   **Nombre** (por ejemplo `Museo de Jaén`) y **Dominios permitidos** (uno por línea,
   por ejemplo `https://www.museo.es`).
3. Pulsa **Crear sitio**.
4. En la sección **Instalación** del sitio tienes el código listo para copiar, en las
   tres formas (Burbuja, Incrustado y Página completa).

**Desde la línea de comandos:**

```bash
docker compose exec backend python -m sites create museo-jaen --name "Museo de Jaén" --origin https://www.museo.es --origin https://museo.es
```

Responde:

```
Sitio creado: museo-jaen (Museo de Jaén)
Clave pública: pk_...
Orígenes permitidos: https://www.museo.es, https://museo.es
```

La **clave la genera el servidor**: no se elige. Con ella, el código de instalación es:

```html
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_..." data-mode="bubble" defer></script>
```

Otros comandos (`list`, `origins`, `disable`, `enable`, `rotate-key`) en
[API del widget](../widget-api.md#cli-de-operadores). Dentro del contenedor el módulo se
llama `sites` y `admin_users`; fuera del contenedor, desde la raíz del repositorio,
`backend.sites` y `backend.admin_users`.

**Qué vas a ver:** el sitio en la lista del panel. Envía a quien instala el chat el código
y el enlace a la [guía de integración](README.md).

## HTTPS y proxy inverso

Las webs con `https://` solo pueden cargar el chat si el servidor del asistente también
usa `https://`. Lo habitual es poner delante un **proxy inverso** (nginx, Caddy,
Traefik...) que tiene el certificado y reenvía al backend (`8088`).

1. **El proxy** debe pasar la cabecera `Host` original y no guardar en búfer las
   respuestas del chat, que llegan poco a poco. Ejemplo para nginx:

   ```nginx
   location / {
       proxy_pass http://127.0.0.1:8088;
       proxy_http_version 1.1;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
       proxy_buffering off;
       proxy_read_timeout 300s;
   }
   ```

2. **`PUBLIC_BASE_URL`** con la dirección pública: `PUBLIC_BASE_URL=https://chat.ejemplo.es`.
3. **La IP real de cada visitante.** Los límites de preguntas cuentan por IP. Detrás de un
   proxy, todas las peticiones llegan desde la IP del proxy. La imagen del backend ya
   arranca uvicorn con `--proxy-headers`, que toma la IP real de la cabecera
   `X-Forwarded-For`, pero **solo** si la petición viene de una IP de confianza. Esa
   lista sale de la variable `FORWARDED_ALLOW_IPS`, que por defecto vale `127.0.0.1`
   (nadie de fuera del contenedor: la cabecera se ignora). Añade a tu `.env` la IP
   desde la que el proxy llega al contenedor:

   ```bash
   FORWARDED_ALLOW_IPS=172.18.0.1
   ```

   Si el proxy corre en la misma máquina, es la puerta de enlace (`Gateway`) de la red
   de Compose: `docker network inspect rag-reranker_default` (el nombre de la red es el
   de la carpeta del proyecto seguido de `_default`). Varias IP van separadas por comas.
   Aplica con `docker compose up -d --build backend` (`--build` solo hace falta la
   primera vez, para que la imagen incluya este arranque).

   **No pongas `*`** salvo que el puerto 8088 solo sea accesible desde el proxy: con `*`,
   cualquiera podría inventarse su IP en `X-Forwarded-For` y saltarse los límites.
4. **No dejes el puerto 8088 abierto a internet** si el proxy está en la misma máquina:
   que solo se llegue al backend a través del proxy (cortafuegos, o publica el puerto
   como `127.0.0.1:8088:8088` con un archivo `docker-compose.override.yml` junto a
   `docker-compose.yml`).
5. **No uses `ADMIN_COOKIE_INSECURE`** en este servidor.

## Una sola réplica

Ejecuta **un único** contenedor del backend. Los límites de preguntas por IP y los
intentos de entrada al panel se cuentan en la memoria del proceso: con varias réplicas
cada una contaría por su cuenta. Un reinicio pone esos contadores a cero (las
conversaciones siguen, porque viven en el navegador).

## Copia de seguridad

Todo lo que se configura en el panel (sitios, claves, apariencia, ajustes,
administradores y registro de cambios) está en un único archivo SQLite:
`backend_data/settings.db` en el equipo (dentro del contenedor,
`/app/data/settings.db`).

**Copia en caliente** (sin parar el backend):

```bash
docker compose exec backend python -c "import sqlite3; s = sqlite3.connect('/app/data/settings.db'); d = sqlite3.connect('/app/data/settings-backup.db'); s.backup(d); d.close(); s.close()"
```

Deja la copia en `backend_data/settings-backup.db`. Guárdala fuera del servidor (con
fecha en el nombre) y protégela: contiene las huellas de las contraseñas de los
administradores.

**Restaurar:**

1. `docker compose stop backend`
2. Sustituye `backend_data/settings.db` por la copia.
3. `docker compose up -d backend`

Los documentos indexados (`chroma_data/` y `backend/docs/`) se respaldan aparte.

## Actualizar

1. Descarga la nueva versión del código.
2. Vuelve a compilar el chat y el panel (paso 3).
3. `docker compose up -d --build backend`.

Al arrancar, el backend actualiza solo la base de ajustes si hace falta, sin perder lo
guardado. Haz una copia de seguridad antes, por si hubiera que volver atrás: una versión
anterior del backend no abre una base más nueva.
