@echo off
rem Actualiza y levanta el sistema RAG con los ultimos cambios (rama dev).
rem Uso: doble clic, o desde una consola:  actualizar-sistema.bat [-SinGpu] [-SinComfyUI] [-Rama main]
rem Los pasos estan en actualizar-sistema.ps1; el registro queda en <repo>\logs\.
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0actualizar-sistema.ps1" %*
set RESULTADO=%ERRORLEVEL%
echo.
if %RESULTADO% neq 0 (echo La actualizacion termino con errores. Revisa el registro indicado arriba.) else (echo Listo.)
pause
exit /b %RESULTADO%
