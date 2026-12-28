# Compila el chat incrustable (widget/) y, si existe, el panel de administración (admin/).
# Uso, desde cualquier carpeta (Windows PowerShell 5.1 o PowerShell 7):
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-frontend.ps1
# Ejecuta "npm ci" y "npm run build" en cada proyecto y se detiene en el primer error.

$ErrorActionPreference = 'Stop'

# Raíz del repositorio a partir de la ruta de este script (compatible con PowerShell 5.1).
$scriptPath = $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $scriptPath)

function Stop-Build([string]$message) {
    Write-Host ''
    Write-Host "Error: $message" -ForegroundColor Red
    exit 1
}

# npm.cmd evita que la política de ejecución bloquee npm.ps1.
$npm = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
if (-not $npm) { $npm = Get-Command 'npm' -ErrorAction SilentlyContinue }
if (-not $npm) {
    Stop-Build 'no se encontró npm. Instala Node.js 20.19 o posterior (o 22.12 o posterior) y vuelve a intentarlo.'
}
$npmPath = $npm.Source

function Invoke-Npm([string]$dir, [string[]]$npmArgs) {
    Push-Location (Join-Path $root $dir)
    try {
        # Out-Host: la salida de npm va a la consola y no al valor devuelto.
        & $npmPath @npmArgs | Out-Host
        return $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

function Build-Project([string]$dir, [string]$label) {
    Write-Host ''
    Write-Host "==> $label ($dir/)"
    if (-not (Test-Path (Join-Path $root "$dir\package.json"))) {
        Stop-Build "no existe $dir/package.json en $root."
    }
    Write-Host '--> npm ci'
    $code = Invoke-Npm $dir @('ci')
    if ($code -ne 0) {
        Stop-Build "falló 'npm ci' en $dir/. Revisa los mensajes de arriba (conexión a internet, versión de Node.js)."
    }
    Write-Host '--> npm run build'
    $code = Invoke-Npm $dir @('run', 'build')
    if ($code -ne 0) {
        Stop-Build "falló 'npm run build' en $dir/. Revisa los mensajes de arriba."
    }
    if (-not (Test-Path (Join-Path $root "$dir\dist\index.html"))) {
        Stop-Build "la compilación de $dir/ terminó sin crear $dir/dist/index.html."
    }
    Write-Host "OK: $dir/dist"
}

$nodeVersion = & node -v
Write-Host "Node.js $nodeVersion"
Build-Project 'widget' 'Chat incrustable'

if (Test-Path (Join-Path $root 'admin\package.json')) {
    Build-Project 'admin' 'Panel de administración'
} else {
    Write-Host ''
    Write-Host 'Aviso: no existe admin/package.json; se omite el panel de administración.'
}

Write-Host ''
Write-Host 'Listo.'
