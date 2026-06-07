@echo off
setlocal enabledelayedexpansion
title DTF Halftone Studio - Instalador Automatico
color 0A

echo.
echo  =====================================================
echo    DTF HALFTONE STUDIO - Instalador Automatico v1.0
echo  =====================================================
echo.

:: ── 1. Verificar si Python ya esta instalado ─────────────────────────────
python --version >nul 2>&1
if not errorlevel 1 (
    echo  [OK] Python ya esta instalado.
    goto :instalar_deps
)

:: ── 2. Descargar Python ──────────────────────────────────────────────────
echo  [..] Python no encontrado. Descargando Python 3.11...
echo       (esto puede tardar unos minutos segun tu conexion)
echo.

:: Usar PowerShell para descargar
set PYTHON_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe
set PYTHON_INSTALLER=%TEMP%\python_installer.exe

powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%PYTHON_URL%' -OutFile '%PYTHON_INSTALLER%' -UseBasicParsing}" 2>nul
if errorlevel 1 (
    echo  [!] Error descargando Python. Verifica tu conexion a internet.
    pause
    exit /b 1
)

echo  [OK] Python descargado. Instalando silenciosamente...
:: Instalar Python silenciosamente con PATH habilitado
"%PYTHON_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=1

:: Esperar y refrescar PATH
timeout /t 5 /nobreak >nul

:: Actualizar variables de entorno para esta sesion
for /f "tokens=*" %%i in ('powershell -Command "[System.Environment]::GetEnvironmentVariable(\"PATH\",\"User\")"') do set PATH=%%i;%PATH%

:: Verificar instalacion
python --version >nul 2>&1
if errorlevel 1 (
    echo  [!] Python se instalo pero no se encontro en PATH.
    echo      Por favor reinicia esta ventana y vuelve a ejecutar instalar.bat
    pause
    exit /b 1
)
echo  [OK] Python instalado correctamente.

:: ── 3. Instalar dependencias ──────────────────────────────────────────────
:instalar_deps
echo.
echo  [..] Instalando librerias necesarias (Pillow, numpy, pyinstaller)...
python -m pip install --upgrade pip --quiet
python -m pip install Pillow numpy pyinstaller --quiet
if errorlevel 1 (
    echo  [!] Error instalando librerias. Verifica tu conexion a internet.
    pause
    exit /b 1
)
echo  [OK] Librerias instaladas.

:: ── 4. Compilar el ejecutable ─────────────────────────────────────────────
echo.
echo  [..] Compilando DTF_Halftone_Studio.exe...
echo       (puede tardar 1-3 minutos, por favor espera)
echo.

pyinstaller --onefile --windowed ^
    --name "DTF_Halftone_Studio" ^
    --hidden-import PIL ^
    --hidden-import PIL.Image ^
    --hidden-import PIL.ImageFilter ^
    --hidden-import PIL.ImageEnhance ^
    --hidden-import PIL.ImageDraw ^
    --hidden-import PIL.ImageOps ^
    --hidden-import numpy ^
    --hidden-import tkinter ^
    halftone_dtf.py

if errorlevel 1 (
    echo.
    echo  [!] Error al compilar el ejecutable.
    pause
    exit /b 1
)

:: ── 5. Limpiar archivos temporales de PyInstaller ─────────────────────────
if exist build rmdir /s /q build
if exist DTF_Halftone_Studio.spec del /q DTF_Halftone_Studio.spec

:: ── 6. Mover el exe a la carpeta actual ──────────────────────────────────
if exist dist\DTF_Halftone_Studio.exe (
    copy /y dist\DTF_Halftone_Studio.exe DTF_Halftone_Studio.exe >nul
    rmdir /s /q dist
)

echo.
echo  =====================================================
echo   [OK] !Listo! El ejecutable fue creado exitosamente.
echo.
echo        DTF_Halftone_Studio.exe
echo.
echo        Puedes moverlo a cualquier carpeta o
echo        escritorio. No necesita instalacion.
echo  =====================================================
echo.

:: Preguntar si abrir el programa
set /p ABRIR= ^> ^?Abrir DTF Halftone Studio ahora? (S/N): 
if /i "!ABRIR!"=="S" start "" "DTF_Halftone_Studio.exe"

echo.
pause
