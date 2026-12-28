# Demo de integración del widget

`index.html` simula la web de un museo que instala el asistente de tres formas:

1. una **burbuja** flotante, que también se abre con un botón de la página
   (`window.AsistenteIbero.open()`);
2. un bloque **incrustado** con el estilo por defecto;
3. un bloque **incrustado** de otro sitio con una **paleta institucional** propia.

La demo usa el backend en `http://localhost:8088` y se sirve en
`http://localhost:5500`. Los comandos se ejecutan desde la raíz del repositorio.

## 1. Compilar el widget (y el panel)

Windows (PowerShell):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-frontend.ps1
```

Linux o macOS:

```bash
bash scripts/build-frontend.sh
```

**Qué vas a ver:** `Listo.` al final y la carpeta `widget/dist`.

## 2. Arrancar el backend con el widget activado

1. En el `.env` de la raíz, define `WIDGET_SESSION_SECRET` con un valor largo y aleatorio
   (cómo generarlo: [puesta en marcha](../../docs/widget/puesta-en-marcha.md#generar-los-secretos)).
   Para entrar al panel por `http://localhost`, añade también `ADMIN_COOKIE_INSECURE=1`
   (solo en tu equipo).
2. Arranca (o recrea) el backend:

   ```bash
   docker compose up -d --build backend
   ```

**Qué vas a ver:** `http://localhost:8088/widget/v1/assets/widget.js` muestra código
JavaScript (no `{"detail":"Not Found"}`).

## 3. Crear los dos sitios de la demo

La clave de cada sitio **la genera el backend**: no se puede elegir. Crea los sitios con
la CLI y apunta la clave que imprime cada comando:

```bash
docker compose exec backend python -m sites create demo --name "Demo local" --origin http://localhost:5500
docker compose exec backend python -m sites create demo-institucional --name "Demo paleta institucional" --origin http://localhost:5500
```

Cada comando responde algo así:

```
Sitio creado: demo (Demo local)
Clave pública: pk_Xq3...   <- esta es la clave
Orígenes permitidos: http://localhost:5500
```

Si ya los creaste antes, `docker compose exec backend python -m sites list` muestra sus
claves.

> **El origen tiene que coincidir exactamente** con la dirección desde la que abres la
> demo. `http://localhost:5500` y `http://127.0.0.1:5500` son distintos. Si usas otro
> puerto, añádelo:
> `docker compose exec backend python -m sites origins demo http://localhost:5500 http://localhost:8000`
> (el comando sustituye la lista entera).

## 4. Poner las claves en la demo

Abre `widget/demo/index.html` y sustituye:

- `pk_demo` (aparece **dos veces**: la burbuja y el primer bloque) por la clave del sitio
  `demo`;
- `pk_demo_institucional` (una vez, en el `<script>` del último bloque) por la clave del
  sitio `demo-institucional`.

No subas esas claves al repositorio: deja los marcadores `pk_demo` al terminar.

## 5. Dar la paleta institucional al segundo sitio (opcional)

**Desde el panel:** entra en `http://localhost:8088/admin/`, abre el sitio
`demo-institucional`, ve a **Apariencia**, elige el estilo **Lo habitual** y pon los
colores que aparecen en `index.html`. Guarda.

**Desde la línea de comandos** (Linux, macOS o Git Bash):

```bash
docker compose exec -T backend python - <<'EOF'
from settings_store import SettingsStore
SettingsStore("/app/data/settings.db").set("site.theme", {
    "preset": "habitual",
    "colors": {
        "primary": "#0b5d3b", "on_primary": "#ffffff",
        "header_bg": "#0b3d2e", "header_text": "#f4f1e8",
        "background": "#fafaf7", "surface": "#eaefe8", "text": "#14201a",
        "user_bubble": "#0b5d3b", "user_text": "#ffffff",
    },
}, actor="demo", scope="site:demo-institucional")
print("Paleta guardada")
EOF
```

En PowerShell, el mismo código entre `@'` y `'@`, enviado con una tubería:

```powershell
@'
from settings_store import SettingsStore
SettingsStore("/app/data/settings.db").set("site.theme", {
    "preset": "habitual",
    "colors": {
        "primary": "#0b5d3b", "on_primary": "#ffffff",
        "header_bg": "#0b3d2e", "header_text": "#f4f1e8",
        "background": "#fafaf7", "surface": "#eaefe8", "text": "#14201a",
        "user_bubble": "#0b5d3b", "user_text": "#ffffff",
    },
}, actor="demo", scope="site:demo-institucional")
print("Paleta guardada")
'@ | docker compose exec -T backend python -
```

Sin este paso, el tercer bloque se ve con el estilo por defecto (Cerámica íbera).

## 6. Servir la página y abrirla

```bash
python -m http.server 5500 --directory widget/demo
```

Abre `http://localhost:5500/` en el navegador.

**Qué vas a ver:**

- el botón redondo en la esquina inferior derecha;
- el botón «Abrir el asistente» de la sección 1, que abre ese mismo panel;
- un bloque de chat con el estilo Cerámica íbera (sección 2);
- un bloque con cabecera verde oscuro (sección 3), si hiciste el paso 5.

Si algo no aparece, mira los [problemas frecuentes](../../docs/widget/problemas-frecuentes.md).
Lo más habitual en la demo: la clave sin sustituir (el chat muestra
`{"detail":"Not Found"}`) o el origen distinto (el navegador rechaza la conexión).
