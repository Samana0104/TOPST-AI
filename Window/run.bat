@echo off
rem TOPST Windows tool
rem   run.bat setup                                   venv + libraries + SSH key on boards
rem   run.bat train  --data datasets\mydata\data.yaml [--epochs 100 ...]
rem   run.bat export --weights runs\exp\weights\best.pt
rem   run.bat deploy ai-g ^| d3-g ^| all
rem   set DRYRUN=1   -> deploy prints commands only
setlocal
cd /d "%~dp0"

rem ---- board settings (never put passwords here) ----
set "BOARD_USER=topst"
set "AIG_HOST=10.10.16.106"
set "D3G_HOST=10.10.16.136"
rem relative to the board user's home (where TOPST-AI was git cloned)
set "REMOTE_MODELS=TOPST-AI/TOPST/models"

set "ONNX=export\model.onnx"
set "NPU=export\model_npu.bin"
set "SSH_OPTS=-o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new"
if not defined PY  set "PY=py -3"
if not defined VPY set "VPY=.venv\Scripts\python.exe"
set "RUN="
if "%DRYRUN%"=="1" set "RUN=echo [dry-run]"

rem ---- split: CMD + remaining args ----
set "CMD=%~1"
set "ARG1="
set "ARGS="
shift
:collect
if "%~1"=="" goto :dispatch
if not defined ARG1 set "ARG1=%~1"
set ARGS=%ARGS% %1
shift
goto :collect

:dispatch
if /i "%CMD%"=="setup"  goto :setup
if /i "%CMD%"=="train"  goto :train
if /i "%CMD%"=="export" goto :export
if /i "%CMD%"=="deploy" goto :deploy
goto :usage

rem ================= setup =================
:setup
if not exist "%VPY%" (
    echo === create .venv
    %PY% -m venv .venv || goto :fail
)
echo === install requirements
"%VPY%" -m pip install --upgrade pip || goto :fail
"%VPY%" -m pip install -r requirements.txt || goto :fail

set "KEY=%USERPROFILE%\.ssh\id_ed25519"
if not exist "%KEY%" (
    echo === create SSH key
    if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
    ssh-keygen -q -t ed25519 -N "" -f "%KEY%" || goto :fail
)
call :register %AIG_HOST%
call :register %D3G_HOST%
echo [OK] setup done
exit /b 0

rem ---- :register <host>  (skips if key already works; board offline -> warn only) ----
:register
ssh %SSH_OPTS% -o BatchMode=yes %BOARD_USER%@%1 exit >nul 2>&1 && (
    echo === %1 : SSH key already registered
    exit /b 0
)
echo === %1 : enter the board password once to register the SSH key
type "%KEY%.pub" | ssh %SSH_OPTS% %BOARD_USER%@%1 "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
if errorlevel 1 echo [WARN] %1 : key not registered - board off or unreachable? run "run.bat setup" again later
exit /b 0

rem ================= train / export =================
:train
call :need_venv || goto :fail
"%VPY%" train.py %ARGS% || goto :fail
exit /b 0

:export
call :need_venv || goto :fail
"%VPY%" export.py %ARGS% || goto :fail
exit /b 0

:need_venv
if exist "%VPY%" exit /b 0
where "%VPY%" >nul 2>&1 && exit /b 0
echo [FAIL] .venv not found. Run: run.bat setup
exit /b 1

rem ================= deploy =================
:deploy
if /i "%ARG1%"=="ai-g" (
    call :send %AIG_HOST% ai-g || goto :fail
    goto :deployed
)
if /i "%ARG1%"=="d3-g" (
    call :send %D3G_HOST% d3-g || goto :fail
    goto :deployed
)
if /i "%ARG1%"=="all" (
    call :send %AIG_HOST% ai-g || goto :fail
    call :send %D3G_HOST% d3-g || goto :fail
    goto :deployed
)
goto :usage
:deployed
echo [OK] deploy done
exit /b 0

rem ---- :send <host> <board> ----
:send
if not exist "%ONNX%" (
    echo [FAIL] %ONNX% not found. Run: run.bat export --weights ...
    exit /b 1
)
echo === %2 (%1)
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "mkdir -p %REMOTE_MODELS%" || exit /b 1
%RUN% scp %SSH_OPTS% "%ONNX%" %BOARD_USER%@%1:%REMOTE_MODELS%/ || exit /b 1
if /i not "%2"=="ai-g" exit /b 0
if exist "%NPU%" (
    %RUN% scp %SSH_OPTS% "%NPU%" %BOARD_USER%@%1:%REMOTE_MODELS%/ || exit /b 1
) else (
    echo [WARN] %NPU% not found - NPU model not sent
)
exit /b 0

rem ================= misc =================
:usage
echo usage: run.bat setup
echo        run.bat train  --data datasets\mydata\data.yaml [options]
echo        run.bat export --weights runs\exp\weights\best.pt [options]
echo        run.bat deploy ai-g ^| d3-g ^| all
exit /b 2

:fail
echo [FAIL] %CMD% failed
exit /b 1
