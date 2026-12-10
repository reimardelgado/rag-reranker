@echo off
rem Registra (una sola vez) la tarea programada RAG-ComfyUI: arranca ComfyUI al
rem iniciar sesion y lo reinicia si se cae. Parametros opcionales, p. ej.:
rem   instalar-tarea-comfyui.bat -ComfyUIPath "D:\ComfyUI\ComfyUI_windows_portable" -ArgumentosExtra "--lowvram"
rem   instalar-tarea-comfyui.bat -Desinstalar
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar-tarea-comfyui.ps1" %*
set RESULTADO=%ERRORLEVEL%
pause
exit /b %RESULTADO%
