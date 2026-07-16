@echo off
cd /d "%~dp0"
title Motor Inspection - Limpiar Datos
echo ========================================
echo  Limpiando base de datos y archivos
echo ========================================
echo.

:: Verificar PostgreSQL
set "PG_BIN=%USERPROFILE%\srv\pgsql\pgsql\bin"
"%PG_BIN%\pg_isready.exe" -q 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] PostgreSQL no esta corriendo
    echo Ejecuta primero start_pg.bat
    pause
    exit /b 1
)

:: Limpiar tablas de la base de datos
set "PGPASSWORD=postgres"
echo [DB] Limpiando inspection_records...
"%PG_BIN%\psql.exe" -U postgres -d motor_inspection -c "TRUNCATE TABLE inspection_records;"
if %errorlevel% equ 0 ( echo [OK] Tabla inspection_records limpia ) else ( echo [WARN] Error al limpiar inspection_records )

echo [DB] Limpiando validation_sessions...
"%PG_BIN%\psql.exe" -U postgres -d motor_inspection -c "TRUNCATE TABLE validation_sessions;"
if %errorlevel% equ 0 ( echo [OK] Tabla validation_sessions limpia ) else ( echo [WARN] Error al limpiar validation_sessions )

:: Limpiar directorios
echo [DIR] Limpiando uploads...
if exist "%~dp0\uploads" (
    del /f /s /q "%~dp0\uploads\*" >nul 2>&1
    for /d %%d in ("%~dp0\uploads\*") do rd /s /q "%%d" 2>nul
    echo [OK] Uploads limpio
) else (
    echo [WARN] No existe uploads/
)

echo [DIR] Limpiando outputs...
if exist "%~dp0\outputs" (
    del /f /s /q "%~dp0\outputs\*" >nul 2>&1
    for /d %%d in ("%~dp0\outputs\*") do rd /s /q "%%d" 2>nul
    echo [OK] Outputs limpio
) else (
    echo [WARN] No existe outputs/
)

echo.
echo ========================================
echo  Limpieza completada
echo ========================================
echo.
echo NOTA: Si el backend esta corriendo, reinicialo
echo para que los cambios tengan efecto.
pause
