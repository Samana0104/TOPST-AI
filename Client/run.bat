@echo off
rem Client camera on a Windows PC (the Makefile is for the Raspberry Pi)
rem   run.bat                  menu: camera type (web / virtual) -> MQTT (D3-G) with preview window (--show)
rem   run.bat run [options]    no menu, options go to main.py (e.g. --camera-type virtual --camera samples\fire.mp4)
rem   run.bat install          (re)install .venv: opencv-python (with window) + paho-mqtt
rem requirements.txt has opencv-python-headless for the Pi: it cannot open a window, so it is not used here.
setlocal
cd /d "%~dp0"
set "VPY=.venv\Scripts\python.exe"
set "STAMP=.venv\.installed"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY set "PY=python"

if /i "%~1"=="install" goto :reinstall
if "%~1"=="" goto :menu
set "ARGS=%*"
if /i "%~1"=="run" set "ARGS=%ARGS:~3%"
call :install || goto :fail
"%VPY%" main.py --show %ARGS%
exit /b %errorlevel%

rem ================= menu (double-click) =================
:menu
echo.
echo ============ camera type ============
echo   1. web       webcam (number or /dev/ device)
echo   2. virtual   video file, loops (e.g. samples\fire.mp4)
echo   0. exit
echo =====================================
set "SEL="
set /p "SEL=select [1]: "
if not defined SEL set "SEL=1"
if "%SEL%"=="0" exit /b 0
if "%SEL%"=="1" goto :menu_web
if "%SEL%"=="2" goto :menu_virtual
echo invalid: %SEL%
goto :menu

:menu_web
set "ARGS=--camera-type web"
set "SRC="
set /p "SRC=camera number [config.json]: "
if defined SRC set "ARGS=%ARGS% --camera %SRC%"
goto :menu_topic

:menu_virtual
set "SRC="
set /p "SRC=video file (e.g. samples\fire.mp4): "
if not defined SRC (
    echo [FAIL] video file is required
    goto :menu
)
set "SRC=%SRC:"=%"
set ARGS=--camera-type virtual --camera "%SRC%"
goto :menu_topic

:menu_topic
set "TOPIC="
set /p "TOPIC=topic (camera 2: topst/camera2/frame) [config.json]: "
if defined TOPIC set "ARGS=%ARGS% --topic %TOPIC%"
call :install || goto :fail
"%VPY%" main.py --show %ARGS%
set "RC=%errorlevel%"
rem keep the window open so an error can be read
if not "%RC%"=="0" pause
exit /b %RC%

:reinstall
if exist "%STAMP%" del "%STAMP%"
call :install
exit /b %errorlevel%

:install
if exist "%STAMP%" exit /b 0
if not exist "%VPY%" (
    echo === create .venv
    %PY% -m venv .venv || exit /b 1
)
"%VPY%" -m pip install --upgrade pip || exit /b 1
"%VPY%" -m pip install opencv-python "paho-mqtt>=2" || exit /b 1
type nul > "%STAMP%"
echo [OK] install done
exit /b 0

:fail
echo [FAIL] install failed
rem double-click: keep the window open so the error can be read
if "%~1"=="" pause
exit /b 1
