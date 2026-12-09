<#
.SYNOPSIS
  Arranca ComfyUI para el sistema RAG (lo usa la tarea programada RAG-ComfyUI).

.DESCRIPTION
  Si ComfyUI ya responde en el puerto, no hace nada. Si no, lo lanza y deja su
  salida en <ComfyUIPath>\comfyui-rag.log. El proceso queda en primer plano
  para que la tarea programada lo vigile y lo reinicie si se cae.
#>
[CmdletBinding()]
param(
    [string]$ComfyUIPath = "E:\ComfyUI\ComfyUI_windows_portable",
    [int]$Puerto = 8188,
    # Ej.: "--lowvram" en equipos con poca memoria de vídeo (PC de 4 GB).
    [string]$ArgumentosExtra = ""
)

$ErrorActionPreference = "Continue"
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Puerto/system_stats" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    if ($r.StatusCode -eq 200) { Write-Host "ComfyUI ya está en marcha en el puerto $Puerto."; exit 0 }
} catch { }

$python = Join-Path $ComfyUIPath "python_embeded\python.exe"
$main = Join-Path $ComfyUIPath "ComfyUI\main.py"
if (-not (Test-Path $python) -or -not (Test-Path $main)) {
    Write-Error "No se encuentra ComfyUI portable en $ComfyUIPath."
    exit 1
}

$log = Join-Path $ComfyUIPath "comfyui-rag.log"
$argumentos = "-s `"$main`" --windows-standalone-build --listen 127.0.0.1 --port $Puerto"
if ($ArgumentosExtra) { $argumentos += " $ArgumentosExtra" }

Set-Location $ComfyUIPath
"==== $(Get-Date -Format s) arrancando ComfyUI: $python $argumentos" | Out-File -FilePath $log -Append -Encoding utf8
# cmd hace la redirección para que el log quede en UTF-8 (la de PowerShell 5.1
# escribe UTF-16). En primer plano: la tarea programada sigue "en ejecución"
# mientras ComfyUI viva y la reinicia si termina con error.
$env:PYTHONIOENCODING = "utf-8"
& cmd.exe /c "`"$python`" $argumentos >> `"$log`" 2>&1"
exit $LASTEXITCODE
