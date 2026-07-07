@echo off
cd /d "%~dp0"
title Motor Inspection

echo ========================================
echo  Motor Inspection - Iniciando servicios
echo ========================================
echo.

echo [BACKEND] Arrancando API en http://localhost:8000
start /B python backend\app\main.py > backend\server.log 2>&1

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
powershell -NoProfile -Command "Get-WmiObject Win32_Process -Filter \"Name='python.exe' AND CommandLine like '%%app.main%%'\" | ForEach-Object { $_.Terminate() }" >nul 2>&1
echo [INFO] Listo.
timeout /t 2 /nobreak >nul
