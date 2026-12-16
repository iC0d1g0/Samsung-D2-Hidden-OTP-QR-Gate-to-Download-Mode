@echo off
setlocal
REM D2 QR Lab Tool - Windows launcher wrapper
REM Place this .bat next to D2_QR_Lab_Tool.zip and D2_QR_Lab_Tool_setup.ps1, then double-click.

set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%D2_QR_Lab_Tool_setup.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%D2_QR_Lab_Tool_setup.ps1"
) else (
  echo [setup][ERROR] No se encontro D2_QR_Lab_Tool_setup.ps1 en %SCRIPT_DIR%
  echo Coloca el .bat junto al .ps1 y al .zip.
  pause
  exit /b 1
)
if errorlevel 1 (
  echo.
  echo [setup][ERROR] La instalacion/ejecucion fallo.
  pause
)
endlocal
