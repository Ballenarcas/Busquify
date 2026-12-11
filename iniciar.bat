@echo off
rem Arranca Busquify completo: conversor de coordenadas, los tres wrappers, la API y la web.
rem Doble clic, o: iniciar.bat [--sin-red]   (--sin-red: no abre el navegador para geocodificar, solo usa la cache)
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando el entorno virtual...
    python -m venv .venv || goto :error
)
set "PY=%~dp0.venv\Scripts\python.exe"

"%PY%" -c "import fastapi, selenium, pyproj" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias...
    "%PY%" -m pip install -q -r backend\requirements.txt || goto :error
)

if /i "%~1"=="--sin-red" set "GEOCODIFICACION_ACTIVA=false"

echo.
echo Servicios: conversor 8100, Wrapper_CAN 8101, Wrapper_CAT 8102, Wrapper_CV 8103, web 8000
echo Se abrira http://127.0.0.1:8000 en unos segundos. Ctrl+C para pararlo todo.
echo.
start "" /b cmd /c "ping -n 7 127.0.0.1 >nul & start "" http://127.0.0.1:8000/load.html"

cd backend
"%PY%" -m app.lanzador
exit /b %errorlevel%

:error
echo.
echo Algo ha fallado. Comprueba que Python 3.11 o superior esta instalado y en el PATH.
pause
exit /b 1
