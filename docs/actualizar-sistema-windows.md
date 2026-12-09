# Actualizar y levantar el sistema en Windows (servidor o PC)

Scripts en `scripts/windows/`. La rama de despliegue es **`dev`** (solución
completa e integrada); `main` es la versión estable.

## Actualizar (cada vez que haya cambios)

Doble clic en `scripts\windows\actualizar-sistema.bat`, o desde una consola:

```bat
E:\rag_reranker\scripts\windows\actualizar-sistema.bat
```

Hace, en orden, y se detiene con un mensaje claro si algo falla:

1. **Requisitos:** git, Docker (si Docker Desktop no responde, lo arranca y
   espera) y el `.env`. Avisa si `GROUNDED_IMAGE_TOP_K` es menor que 8.
2. **Código:** `git fetch` + `checkout dev` + `pull --ff-only`. Si hay archivos
   del repositorio modificados en el equipo, **no actualiza** (no pisa cambios
   locales). Muestra los commits nuevos.
3. **Servicios:** `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build`
   (reconstruye el backend y levanta Chroma, Ollama y Open WebUI).
4. **Backend:** espera a `/health`, muestra el modo (`[LLM]`, `[grounded-image]`,
   `[web-search]`) y **precalienta** con `/retrieve_hybrid` (carga embedder y
   reranker; hasta 3 intentos). Comprueba que el índice BM25 está listo.
5. **ComfyUI:** si no responde en `:8188`, arranca la tarea `RAG-ComfyUI` (o, si
   no existe, lo lanza en una ventana minimizada).
6. **Comprobación final:** Open WebUI en `:8081` y resumen.

El registro completo queda en `logs\actualizacion-AAAAMMDD-HHMMSS.log`.

Opciones (se pasan al `.bat` igual):

| Opción | Uso |
|---|---|
| `-SinGpu` | Equipo sin GPU NVIDIA (no usa `docker-compose.gpu.yml`) |
| `-SinComfyUI` | No arrancar ComfyUI (solo texto) |
| `-SinPrecalentar` | Saltar el precalentamiento |
| `-Rama main` | Desplegar otra rama |
| `-ComfyUIPath "D:\…\ComfyUI_windows_portable"` | Otra ruta de ComfyUI (defecto `E:\ComfyUI\ComfyUI_windows_portable`) |

PC de desarrollo (sin GPU NVIDIA): `actualizar-sistema.bat -SinGpu -ComfyUIPath "D:\MASTER\Prácticas\ComfyUI\ComfyUI_windows_portable"`.

## ComfyUI como tarea programada (una sola vez por equipo)

```bat
E:\rag_reranker\scripts\windows\instalar-tarea-comfyui.bat
```

Registra la tarea **RAG-ComfyUI** para el usuario actual: arranca ComfyUI un
minuto después de iniciar sesión, lo reinicia si se cae (hasta 5 veces) y lo
arranca ya. La salida queda en `<ComfyUI>\comfyui-rag.log`.

- Otra ruta o poca VRAM: `instalar-tarea-comfyui.bat -ComfyUIPath "…" -ArgumentosExtra "--lowvram"`.
- Quitarla: `instalar-tarea-comfyui.bat -Desinstalar`.
- Si da «acceso denegado», ejecutar el `.bat` como administrador.
- Ver o parar: *Programador de tareas → RAG-ComfyUI*.

Como Docker Desktop, la tarea vive en la sesión del usuario: al salir del
escritorio remoto, **desconectar, no cerrar sesión**. Tras reiniciar el
servidor, basta con iniciar sesión una vez.

## Una sola vez en Open WebUI

*Default Features → Image Generation* en el modelo, para que 🖼️ venga activo en
cada chat (ver [grounded-image-activation.md](grounded-image-activation.md)).
