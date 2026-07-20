@echo off
cd /d "%~dp0"
title Motor Inspection - Limpiar Datos
echo ========================================
echo  Limpiando archivos temporales y datos
echo ========================================
echo.
set "ROOT=%~dp0"

:: ========== ARCHIVOS ==========

echo --- Directorios raiz ---
if exist "%ROOT%uploads" (
    del /f /s /q "%ROOT%uploads\*" 2>nul
    for /d %%d in ("%ROOT%uploads\*") do rd /s /q "%%d" 2>nul
    echo [OK] uploads
) else ( echo [--] uploads no existe )

if exist "%ROOT%outputs" (
    del /f /s /q "%ROOT%outputs\*" 2>nul
    for /d %%d in ("%ROOT%outputs\*") do rd /s /q "%%d" 2>nul
    echo [OK] outputs
) else ( echo [--] outputs no existe )

if exist "%ROOT%test_label.pdf" (
    del /f /q "%ROOT%test_label.pdf" 2>nul
    echo [OK] test_label.pdf
) else ( echo [--] test_label.pdf no existe )

echo.

echo --- Backend ---
if exist "%ROOT%backend\uploads" (
    del /f /s /q "%ROOT%backend\uploads\*" 2>nul
    for /d %%d in ("%ROOT%backend\uploads\*") do rd /s /q "%%d" 2>nul
    echo [OK] backend\uploads
) else ( echo [--] backend\uploads no existe )

if exist "%ROOT%backend\outputs" (
    del /f /s /q "%ROOT%backend\outputs\*" 2>nul
    for /d %%d in ("%ROOT%backend\outputs\*") do rd /s /q "%%d" 2>nul
    echo [OK] backend\outputs
) else ( echo [--] backend\outputs no existe )

del /f /q "%ROOT%backend\*.log" 2>nul
echo [OK] backend\*.log

if exist "%ROOT%backend\.vite" (
    rd /s /q "%ROOT%backend\.vite" 2>nul
    echo [OK] backend\.vite
) else ( echo [--] backend\.vite no existe )

echo.

echo --- Cache y build ---
if exist "%ROOT%.atl" (
    del /f /s /q "%ROOT%.atl\*" 2>nul
    for /d %%d in ("%ROOT%.atl\*") do rd /s /q "%%d" 2>nul
    echo [OK] .atl
) else ( echo [--] .atl no existe )

if exist "%ROOT%frontend\dist" (
    rd /s /q "%ROOT%frontend\dist" 2>nul
    echo [OK] frontend\dist
) else ( echo [--] frontend\dist no existe )

echo.
echo ========================================
echo  Limpieza de archivos completada
echo ========================================

:: ========== BASE DE DATOS ==========
echo.
echo ========================================
echo  Limpiando base de datos PostgreSQL
echo ========================================
set "PG_BIN=%USERPROFILE%\srv\pgsql\pgsql\bin"
"%PG_BIN%\pg_isready.exe" -q 2>nul
if %errorlevel% neq 0 (
    echo [WARN] PostgreSQL no esta corriendo - se omite limpieza de DB
    echo Para limpiar la DB, ejecuta start_pg.bat primero y luego este script
) else (
    set "PGPASSWORD=postgres"
    "%PG_BIN%\psql.exe" -U postgres -d motor_inspection -c "TRUNCATE TABLE inspection_records;" 2>nul
    if %errorlevel% equ 0 ( echo [OK] Tabla inspection_records ) else ( echo [WARN] Error en inspection_records - tal vez no existe )
    "%PG_BIN%\psql.exe" -U postgres -d motor_inspection -c "TRUNCATE TABLE validation_sessions;" 2>nul
    if %errorlevel% equ 0 ( echo [OK] Tabla validation_sessions ) else ( echo [WARN] Error en validation_sessions - tal vez no existe )
)
echo.
echo ========================================
echo  Limpieza completada
echo ========================================
