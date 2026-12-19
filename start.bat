@echo off
cd /d "%~dp0"
title Motor Inspection

call start_pg.bat

echo ========================================
echo  Motor Inspection - Iniciando servicios
echo ========================================
echo.

for /f "tokens=1,* delims==" %%a in ('findstr /b "PORT=" .env ^| findstr /v "^#"') do set PORT=%%b
if "%PORT%"=="" set PORT=8000

REM --- Matar procesos existentes en el puerto ---
echo [INFO] Limpiando procesos anteriores en puerto %PORT%...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% "') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 1 /nobreak >nul

call limpiar.bat

REM --- Usar Python del entorno virtual local si existe; si no, python del PATH ---
if exist ".venv\Scripts\python.exe" (
    set HERMES_PYTHON=.venv\Scripts\python.exe
) else (
    set HERMES_PYTHON=python
)

echo [BACKEND] Arrancando API en http://localhost:%PORT%
start /B "" "%HERMES_PYTHON%" backend\app\main.py

timeout /t 3 /nobreak >nul

echo [FRONTEND] Arrancando dev server en http://localhost:5173
echo.
echo Presiona Ctrl+C para detener ambos servicios
echo ========================================
pushd frontend
npm run dev
popd

echo.
echo [INFO] Deteniendo backend...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% "') do (
    taskkill /F /PID %%a >nul 2>&1
)
echo [INFO] Listo.
timeout /t 2 /nobreak >nul
