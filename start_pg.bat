@echo off
cd /d "%~dp0"
echo ========================================
echo  Iniciando PostgreSQL portatil
echo ========================================
echo.

set "PG_BIN=%USERPROFILE%\srv\pgsql\pgsql\bin"
set "PG_DATA=%USERPROFILE%\srv\pgsql\data"

"%PG_BIN%\pg_isready.exe" -q 2>nul
if %errorlevel%==0 (
    echo [OK] PostgreSQL ya esta corriendo en puerto 5432
    goto :done
)

echo [INFO] Iniciando PostgreSQL...
"%PG_BIN%\pg_ctl.exe" start -D "%PG_DATA%" -l "%PG_DATA%\pg.log" -o "-p 5432" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] PostgreSQL iniciado correctamente
) else (
    echo [WARN] Revisa si ya hay una instancia corriendo
)

:done
echo.
echo Para detener: "%PG_BIN%\pg_ctl.exe" stop -D "%PG_DATA%"
echo.
pause
