<#
.SYNOPSIS
  Registra la tarea programada RAG-ComfyUI: arranca ComfyUI al iniciar sesión
  y lo reinicia si se cae.

.DESCRIPTION
  La tarea se ejecuta con el usuario actual al iniciar sesión, igual que Docker
  Desktop: por eso, al salir del escritorio remoto hay que DESCONECTAR, no
  cerrar sesión. Se puede volver a ejecutar para cambiar la ruta o los
  argumentos (reemplaza la tarea existente).

.EXAMPLE
  .\instalar-tarea-comfyui.ps1
  .\instalar-tarea-comfyui.ps1 -ArgumentosExtra "--lowvram"      # PC con 4 GB de VRAM
  .\instalar-tarea-comfyui.ps1 -Desinstalar
#>
[CmdletBinding()]
param(
    [string]$ComfyUIPath = "E:\ComfyUI\ComfyUI_windows_portable",
    [int]$Puerto = 8188,
    [string]$ArgumentosExtra = "",
    [switch]$Desinstalar,
    [switch]$NoArrancarAhora
)

$ErrorActionPreference = "Continue"
$nombre = "RAG-ComfyUI"

if ($Desinstalar) {
    Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarea $nombre eliminada." -ForegroundColor Green
    exit 0
}

if (-not (Test-Path (Join-Path $ComfyUIPath "python_embeded\python.exe"))) {
    Write-Host "No se encuentra ComfyUI portable en $ComfyUIPath (usa -ComfyUIPath)." -ForegroundColor Red
    exit 1
}

$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "iniciar-comfyui.ps1"
$argumentos = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -ComfyUIPath `"$ComfyUIPath`" -Puerto $Puerto"
if ($ArgumentosExtra) { $argumentos += " -ArgumentosExtra `"$ArgumentosExtra`"" }

$usuario = "$env:USERDOMAIN\$env:USERNAME"
$accion = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argumentos -WorkingDirectory $ComfyUIPath
$disparador = New-ScheduledTaskTrigger -AtLogOn -User $usuario
$disparador.Delay = "PT1M"   # deja arrancar antes el escritorio y los drivers
$ajustes = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited

try {
    Register-ScheduledTask -TaskName $nombre -Action $accion -Trigger $disparador -Settings $ajustes `
        -Principal $principal -Description "Arranca ComfyUI (puerto $Puerto) para el sistema RAG; ver scripts/windows en el repositorio." `
        -Force -ErrorAction Stop | Out-Null
} catch {
    Write-Host "No se pudo registrar la tarea: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Prueba a ejecutar como administrador (clic derecho -> Ejecutar como administrador)."
    exit 1
}
Write-Host "Tarea $nombre registrada para $usuario (al iniciar sesión, con reinicio automático)." -ForegroundColor Green

if (-not $NoArrancarAhora) {
    Start-ScheduledTask -TaskName $nombre -ErrorAction Stop
    Write-Host "Arrancando ComfyUI..."
    $limite = (Get-Date).AddMinutes(4)
    while ((Get-Date) -lt $limite) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Puerto/system_stats" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($r.StatusCode -eq 200) { Write-Host "ComfyUI responde en http://127.0.0.1:$Puerto" -ForegroundColor Green; exit 0 }
        } catch { }
        Start-Sleep -Seconds 5
    }
    Write-Host "ComfyUI no respondió en 4 minutos: revisa $ComfyUIPath\comfyui-rag.log" -ForegroundColor Yellow
}
exit 0
