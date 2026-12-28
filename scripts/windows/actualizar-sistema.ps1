<#
.SYNOPSIS
  Actualiza y levanta el sistema RAG con los últimos cambios de la rama de integración.

.DESCRIPTION
  Pasos:
    1. Comprueba git, Docker (arranca Docker Desktop si hace falta) y el .env.
    2. Descarga los últimos cambios de la rama (por defecto: dev), sin pisar cambios locales.
    3. Reconstruye el backend y levanta todos los servicios (con GPU por defecto).
    4. Espera a que el backend responda y lo precalienta (carga embedder y reranker).
    5. Arranca ComfyUI si no está en marcha (tarea programada o proceso directo).
    6. Comprueba Open WebUI y muestra un resumen.
  Deja un registro completo en <repo>\logs\.

.EXAMPLE
  .\actualizar-sistema.ps1
  .\actualizar-sistema.ps1 -SinGpu -SinComfyUI          # PC sin GPU NVIDIA, sin imágenes
  .\actualizar-sistema.ps1 -Rama main                   # otra rama
#>
[CmdletBinding()]
param(
    # Vacío = el repositorio que contiene este script.
    [string]$Repo = "",
    [string]$Rama = "dev",
    [string]$ComfyUIPath = "E:\ComfyUI\ComfyUI_windows_portable",
    [switch]$SinGpu,
    [switch]$SinComfyUI,
    [switch]$SinPrecalentar,
    [int]$PuertoBackend = 8088,
    [int]$PuertoOpenWebUI = 8081,
    [int]$PuertoComfyUI = 8188
)

# Continue: git y docker escriben progreso en stderr aunque vayan bien; los
# fallos se detectan con $LASTEXITCODE y con -ErrorAction Stop en los cmdlets.
$ErrorActionPreference = "Continue"
# $PSScriptRoot llega vacío en los valores por defecto de param() en PowerShell 5.1.
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Repo) { $Repo = (Resolve-Path (Join-Path $aqui "..\..")).Path }
$inicio = Get-Date
$logDir = Join-Path $Repo "logs"
New-Item -ItemType Directory -Force -Path $logDir -ErrorAction Stop | Out-Null
$log = Join-Path $logDir ("actualizacion-{0:yyyyMMdd-HHmmss}.log" -f $inicio)
Start-Transcript -Path $log | Out-Null

function Write-Paso([string]$texto) { Write-Host ""; Write-Host "==> $texto" -ForegroundColor Cyan }
function Write-Ok([string]$texto) { Write-Host "    OK  $texto" -ForegroundColor Green }
function Write-Aviso([string]$texto) { Write-Host "    AVISO  $texto" -ForegroundColor Yellow }
function Stop-ConError([string]$texto) {
    Write-Host ""
    Write-Host "ERROR: $texto" -ForegroundColor Red
    Write-Host "Registro: $log"
    Stop-Transcript | Out-Null
    exit 1
}

# Ejecuta un programa externo y detiene el script si falla.
function Invoke-Externo([string]$programa, [string[]]$argumentos, [string]$descripcion) {
    & $programa @argumentos
    if ($LASTEXITCODE -ne 0) { Stop-ConError "$descripcion (código $LASTEXITCODE)." }
}

function Test-Url([string]$url, [int]$timeout = 5) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $timeout -ErrorAction Stop
        return ($r.StatusCode -ge 200 -and $r.StatusCode -lt 300)
    } catch { return $false }
}

function Wait-Url([string]$url, [int]$segundos, [string]$nombre) {
    $limite = (Get-Date).AddSeconds($segundos)
    while ((Get-Date) -lt $limite) {
        if (Test-Url $url) { Write-Ok "$nombre responde ($url)"; return $true }
        Start-Sleep -Seconds 5
    }
    return $false
}

Write-Host "Actualización del sistema RAG - $inicio" -ForegroundColor White
Write-Host "Repositorio: $Repo | Rama: $Rama | GPU: $(-not $SinGpu) | ComfyUI: $(-not $SinComfyUI)"

# ---------------------------------------------------------------- 1. requisitos
Write-Paso "1/6 Comprobando requisitos"
Set-Location $Repo -ErrorAction Stop
foreach ($cmd in @("git", "docker")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Stop-ConError "No se encuentra '$cmd' en el PATH." }
}
if (-not (Test-Path (Join-Path $Repo ".env"))) {
    Stop-ConError "Falta el archivo .env en $Repo (copiar .env.example y completarlo)."
}
Write-Ok "git, docker y .env presentes"

# Docker Desktop: arrancarlo si el motor no responde.
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    $dd = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $dd)) { Stop-ConError "Docker no responde y no se encuentra Docker Desktop en $dd." }
    Write-Aviso "Docker no responde: arrancando Docker Desktop..."
    Start-Process $dd
    $limite = (Get-Date).AddMinutes(4)
    do {
        Start-Sleep -Seconds 5
        & docker info *> $null
    } while ($LASTEXITCODE -ne 0 -and (Get-Date) -lt $limite)
    if ($LASTEXITCODE -ne 0) { Stop-ConError "Docker Desktop no arrancó en 4 minutos." }
}
Write-Ok "Docker en marcha"

$topK = Select-String -Path (Join-Path $Repo ".env") -Pattern "^\s*GROUNDED_IMAGE_TOP_K\s*=\s*(\d+)" | Select-Object -First 1
if ($null -ne $topK -and [int]$topK.Matches[0].Groups[1].Value -lt 8) {
    Write-Aviso "GROUNDED_IMAGE_TOP_K=$($topK.Matches[0].Groups[1].Value) en .env: con menos de 8 se rechazan temas documentados (recomendado 8-16)."
}

# ---------------------------------------------------------------- 2. código
Write-Paso "2/6 Descargando los últimos cambios (rama $Rama)"
$cambios = & git status --porcelain --untracked-files=no
if ($LASTEXITCODE -ne 0) { Stop-ConError "git status falló: ¿$Repo es un repositorio git?" }
if ($cambios) {
    Write-Host ($cambios -join "`n")
    Stop-ConError "Hay archivos del repositorio modificados en este equipo. Revísalos (git diff) antes de actualizar; no se pisan cambios locales."
}
$antes = (& git rev-parse --short HEAD).Trim()
Invoke-Externo git @("fetch", "--prune", "origin") "git fetch falló"
Invoke-Externo git @("checkout", $Rama) "No se pudo cambiar a la rama $Rama"
Invoke-Externo git @("pull", "--ff-only", "origin", $Rama) "git pull falló (¿la rama local diverge de origin/$Rama?)"
$despues = (& git rev-parse --short HEAD).Trim()
if ($antes -eq $despues) { Write-Ok "Ya estaba al día ($despues)" }
else {
    Write-Ok "Actualizado $antes -> $despues"
    & git log --oneline "$antes..$despues" | Select-Object -First 20 | ForEach-Object { Write-Host "      $_" }
}

# ---------------------------------------------------------------- 3. servicios
Write-Paso "3/6 Reconstruyendo el backend y levantando los servicios"
$compose = @("compose", "-f", "docker-compose.yml")
if (-not $SinGpu) { $compose += @("-f", "docker-compose.gpu.yml") }
Invoke-Externo docker ($compose + @("up", "-d", "--build")) "docker compose up falló"
& docker ($compose + @("ps"))

# ---------------------------------------------------------------- 4. backend
Write-Paso "4/6 Esperando al backend y precalentando"
$backend = "http://localhost:$PuertoBackend"
if (-not (Wait-Url "$backend/health" 300 "Backend")) {
    & docker logs rag-backend --tail 40
    Stop-ConError "El backend no respondió en 5 minutos (ver log arriba)."
}
& docker logs rag-backend --tail 200 2>&1 | Select-String -Pattern "\[grounded-image\] composed|\[web-search\]|\[LLM\]" | ForEach-Object { Write-Host "      $($_.Line)" }

if (-not $SinPrecalentar) {
    # La primera consulta carga el embedder y el reranker (varios minutos la primera vez).
    $body = '{"query":"Giribaile","top_k":4}'
    $ok = $false
    for ($intento = 1; $intento -le 3 -and -not $ok; $intento++) {
        try {
            Write-Host "    Precalentando (intento $intento/3, puede tardar varios minutos)..."
            $r = Invoke-RestMethod -Method Post -Uri "$backend/retrieve_hybrid" -ContentType "application/json" -Body $body -TimeoutSec 900 -ErrorAction Stop
            Write-Ok "Precalentado: $(@($r.contexts).Count) fragmentos recuperados"
            $ok = $true
        } catch {
            Write-Aviso "Intento $intento falló: $($_.Exception.Message)"
            Start-Sleep -Seconds 30
        }
    }
    if (-not $ok) { Write-Aviso "No se pudo precalentar; la primera consulta real tardará más." }
}
try {
    $bm25 = Invoke-RestMethod -Uri "$backend/bm25_status" -TimeoutSec 10 -ErrorAction Stop
    if ($bm25.ready) { Write-Ok "Índice BM25 listo ($($bm25.docs_indexed) fragmentos)" }
    else { Write-Aviso "BM25 aún no está listo: se construye en segundo plano (o POST $backend/rebuild_bm25 con la cabecera 'Authorization: Bearer <ADMIN_API_TOKEN>')." }
} catch { Write-Aviso "No se pudo consultar /bm25_status." }

# ---------------------------------------------------------------- 5. ComfyUI
Write-Paso "5/6 ComfyUI (generación de imágenes)"
$comfy = "http://127.0.0.1:$PuertoComfyUI/system_stats"
if ($SinComfyUI) {
    Write-Aviso "Omitido (-SinComfyUI): las peticiones de imagen no funcionarán."
} elseif (Test-Url $comfy) {
    Write-Ok "ComfyUI ya estaba en marcha"
} else {
    $tarea = Get-ScheduledTask -TaskName "RAG-ComfyUI" -ErrorAction SilentlyContinue
    if ($null -ne $tarea) {
        Write-Host "    Arrancando la tarea programada RAG-ComfyUI..."
        Start-ScheduledTask -TaskName "RAG-ComfyUI"
    } else {
        Write-Aviso "No existe la tarea RAG-ComfyUI (instalar-tarea-comfyui.bat); se arranca en una ventana aparte."
        $iniciar = Join-Path $aqui "iniciar-comfyui.ps1"
        Start-Process powershell.exe -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$iniciar`"",
            "-ComfyUIPath", "`"$ComfyUIPath`"", "-Puerto", $PuertoComfyUI
        ) -WindowStyle Minimized
    }
    if (-not (Wait-Url $comfy 240 "ComfyUI")) {
        Write-Aviso "ComfyUI no respondió en 4 minutos: revisa $ComfyUIPath\comfyui-rag.log. El texto funciona igual."
    }
}

# ---------------------------------------------------------------- 6. resumen
Write-Paso "6/6 Comprobación final"
if (Wait-Url "http://localhost:$PuertoOpenWebUI/health" 180 "Open WebUI") { } else { Write-Aviso "Open WebUI no responde en el puerto $PuertoOpenWebUI." }

$duracion = (Get-Date) - $inicio
Write-Host ""
Write-Host "Sistema actualizado a $despues (rama $Rama) en $([int]$duracion.TotalMinutes) min $($duracion.Seconds) s." -ForegroundColor Green
Write-Host "  Open WebUI: http://localhost:$PuertoOpenWebUI"
Write-Host "  Registro:   $log"
Write-Host "  Una sola vez por modelo en Open WebUI: Default Features -> Image Generation (ver docs/grounded-image-activation.md)."
Stop-Transcript | Out-Null
exit 0
