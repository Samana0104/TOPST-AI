@echo off
rem TOPST Windows tool
rem   no args -> menu, commands: see :usage at the bottom
rem   set DRYRUN=1   -> deploy / deploy-model print ssh/scp commands only
rem   D3-G gets code with git pull, so deploy does not send code to D3-G.
rem   AI-G has no compiler: deploy builds the AI-G binary on D3-G (same aarch64 / glibc) from PUSHED code.
rem   On AI-G:  ~/TOPST-AI/TOPST/run.sh  (see run.sh for options)
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem never put passwords here (key login is set up by: run.bat setup)
set "BOARD_USER=topst"
set "AIG_HOST=10.10.16.106"
set "D3G_HOST=10.10.16.136"
rem relative to the board user's home
set "REMOTE_ROOT=TOPST-AI"

rem check https://download.pytorch.org/whl/ for other CUDA versions (cu130, cu128 ...)
set "TORCH_CUDA=cu132"

set "EXPORT_DIR=export"
set "DEFAULT_ONNX=%EXPORT_DIR%\model.onnx"
set "DEFAULT_NPU=%EXPORT_DIR%\npu"
rem AI-G models\<folder> that ai-g.json reads (ai-g-fire.json reads npu_fire)
set "DEFAULT_DEPLOY_NAME=npu_construction"
rem TOPST AI-G NPU Toolkit: redistribution not allowed, so it is downloaded, never committed (toolkit\ is gitignored)
set "TOOLKIT_URL=https://topst-downloads.s3.ap-northeast-2.amazonaws.com/Education/Motrex/tc-nn-toolkit.zip"
set "PY38_URL=https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-amd64.zip"
set "TPY=toolkit\python38\python.exe"
set "PKG=%TEMP%\topst-deploy.tgz"
set "TAR=%SystemRoot%\System32\tar.exe"
set "SSH_OPTS=-o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new"
rem Python for creating .venv: py launcher if present (a plain "python" can resolve to MSYS2 python,
rem whose venv has no Scripts\python.exe), otherwise python. Override with: set PY=...
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY set "PY=python"
if not defined VPY set "VPY=.venv\Scripts\python.exe"
set "RUN="
if "%DRYRUN%"=="1" set "RUN=echo [dry-run]"

set "EMPTY=0"
if "%~1"=="" goto :menu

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
if /i "%CMD%"=="setup"   call :setup   & goto :end
if /i "%CMD%"=="train"   call :train   & goto :end
if /i "%CMD%"=="export"  call :export  & goto :end
if /i "%CMD%"=="convert" call :convert & goto :end
if /i "%CMD%"=="deploy"  call :deploy & goto :end
if /i "%CMD%"=="release" call :release & goto :end
if /i "%CMD%"=="deploy-model" call :deploy_model & goto :end
call :usage
exit /b 2
:end
exit /b %errorlevel%

:menu
echo.
echo ================ TOPST ================
echo   1. setup        venv + libraries + SSH key
echo   2. train
echo   3. release      export + convert + deploy -^> AI-G
echo   4. deploy-model selected NPU model only -^> AI-G ^(no build^)
echo   0. exit
echo =======================================
set "SEL="
set /p "SEL=select: "
if defined SEL goto :menu_sel
rem empty input: show menu again; 3 in a row (input closed) -> exit
set /a EMPTY+=1
if %EMPTY% geq 3 exit /b 0
goto :menu
:menu_sel
set "EMPTY=0"
set "ARGS="
set "ARG1="
if "%SEL%"=="0" exit /b 0
if "%SEL%"=="1" (call :setup & goto :menu_done)
if "%SEL%"=="2" (call :menu_train & goto :menu_done)
if "%SEL%"=="3" (call :menu_release & goto :menu_done)
if "%SEL%"=="4" (call :menu_deploy_model & goto :menu_done)
echo invalid: %SEL%
goto :menu
:menu_done
echo.
pause
goto :menu

:menu_train
set "DATA="
set /p "DATA=data yaml (e.g. datasets\mydata\data.yaml): "
if not defined DATA (
    echo [FAIL] data yaml is required
    exit /b 1
)
set "DATA=%DATA:"=%"
set "EP="
set /p "EP=epochs [100]: "
if not defined EP set "EP=100"
set ARGS=--data "%DATA%" --epochs %EP%
call :train
exit /b %errorlevel%

:menu_release
set "EXPORT_ARGS="
set "PT="
set /p "PT=weights pt path [latest best.pt]: "
if defined PT set "PT=%PT:"=%"
if defined PT set EXPORT_ARGS=--weights "%PT%"
call :ask_deploy_name
call :release
exit /b %errorlevel%

:menu_deploy_model
call :ask_deploy_name
call :deploy_model
exit /b %errorlevel%

:ask_deploy_name
set /p "ARG1=AI-G NPU model folder [%DEFAULT_DEPLOY_NAME%] (e.g. npu_fire): "
exit /b 0

:setup
if not exist "%VPY%" (
    echo === create .venv
    %PY% -m venv .venv || goto :setup_fail
)
"%VPY%" -m pip install --upgrade pip || goto :setup_fail
call :torch_cuda || goto :setup_fail
echo === install requirements
"%VPY%" -m pip install -r requirements.txt || goto :setup_fail
call :ssh_keys || goto :setup_fail
echo [OK] setup done
exit /b 0
:setup_fail
echo [FAIL] setup failed
exit /b 1

rem NVIDIA GPU -> CUDA torch before requirements, so pip keeps it
:torch_cuda
where nvidia-smi >nul 2>&1 || (
    echo === no NVIDIA GPU - CPU torch will be installed
    exit /b 0
)
"%VPY%" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1 && (
    echo === CUDA torch already installed - skip
    exit /b 0
)
echo === install CUDA torch ^(%TORCH_CUDA%^)
rem --force-reinstall: replace a CPU build of the same version / --no-deps: deps come from requirements.txt
"%VPY%" -m pip install --force-reinstall --no-deps torch torchvision --index-url https://download.pytorch.org/whl/%TORCH_CUDA%
exit /b %errorlevel%

rem without a registered key every ssh/scp asks the board password (deploy runs many of them),
rem so commands that talk to the boards check once and register with a single password prompt
:ssh_keys
if defined KEYS_CHECKED exit /b 0
if "%DRYRUN%"=="1" exit /b 0
set "KEY=%USERPROFILE%\.ssh\id_ed25519"
if not exist "%KEY%" (
    echo === create SSH key
    if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
    ssh-keygen -q -t ed25519 -N "" -f "%KEY%" || exit /b 1
)
call :register %AIG_HOST%
call :register %D3G_HOST%
set "KEYS_CHECKED=1"
exit /b 0

:register
ssh %SSH_OPTS% -o BatchMode=yes %BOARD_USER%@%1 exit >nul 2>&1 && (
    echo === %1 : SSH key already registered
    exit /b 0
)
echo === %1 : enter the board password once to register the SSH key
type "%KEY%.pub" | ssh %SSH_OPTS% %BOARD_USER%@%1 "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
if errorlevel 1 echo [WARN] %1 : key not registered - board off or unreachable? run setup again later
exit /b 0

:train
call :need_venv || exit /b 1
"%VPY%" train.py %ARGS%
if errorlevel 1 (
    echo [FAIL] train failed
    exit /b 1
)
exit /b 0

:export
call :need_venv || exit /b 1
call :next_file_path "%EXPORT_DIR%" "model_" ".onnx" OUT_ONNX
echo === export target: !OUT_ONNX!
"%VPY%" export.py %ARGS%
if errorlevel 1 (
    echo [FAIL] export failed
    exit /b 1
)
if exist "%DEFAULT_ONNX%" (
    if /i not "%DEFAULT_ONNX%"=="!OUT_ONNX!" (
        move /y "%DEFAULT_ONNX%" "!OUT_ONNX!" >nul || goto :export_fail
    )
) else if not exist "!OUT_ONNX!" (
    echo [FAIL] %DEFAULT_ONNX% not found after export
    exit /b 1
)
echo === saved: !OUT_ONNX!
exit /b 0
:export_fail
echo [FAIL] failed to move %DEFAULT_ONNX% to !OUT_ONNX!
exit /b 1

rem the folder name is checked first so a typo does not waste a long export/convert
:release
call :deploy_name || exit /b 1
call :ssh_keys || exit /b 1
echo ===== [1/3] export
set "ARGS=%EXPORT_ARGS%"
call :export || goto :release_fail
echo ===== [2/3] convert
set "ARGS="
call :convert || goto :release_fail
echo ===== [3/3] deploy -^> models/%DEPLOY_NAME%
call :deploy || goto :release_fail
exit /b 0
:release_fail
echo [FAIL] release stopped ^(re-run the failed step alone: export / convert / deploy^)
exit /b 1

:convert
call :ssh_keys || exit /b 1
call :toolkit || exit /b 1
call :latest_file_path "%EXPORT_DIR%" "model_" ".onnx" "%DEFAULT_ONNX%" SRC_ONNX
if not exist "!SRC_ONNX!" (
    echo [FAIL] no ONNX model found. Run export first
    exit /b 1
)
call :next_dir_path "%EXPORT_DIR%" "npu_" OUT_NPU
echo === convert source: !SRC_ONNX! -^> !OUT_NPU!
"%TPY%" convert.py --d3g %BOARD_USER%@%D3G_HOST% --onnx "!SRC_ONNX!" %ARGS%
if errorlevel 1 (
    echo [FAIL] convert failed
    exit /b 1
)
if exist "%DEFAULT_NPU%\net.so" (
    if /i not "%DEFAULT_NPU%"=="!OUT_NPU!" (
        move /y "%DEFAULT_NPU%" "!OUT_NPU!" >nul || goto :convert_fail
    )
) else if not exist "!OUT_NPU!\net.so" (
    echo [FAIL] %DEFAULT_NPU%\net.so not found after convert
    exit /b 1
)
echo === saved: !OUT_NPU!
exit /b 0
:convert_fail
echo [FAIL] failed to move %DEFAULT_NPU% to !OUT_NPU!
exit /b 1

rem NPU toolkit needs Python 3.8 + torch 1.12: separate embeddable Python, not .venv
:toolkit
if not exist toolkit mkdir toolkit
if exist "toolkit\tc-nn-toolkit\EnlightSDK" goto :toolkit_py
echo === download TOPST AI-G NPU Toolkit
curl -fL -o toolkit\tc-nn-toolkit.zip "%TOOLKIT_URL%" || goto :toolkit_fail
"%TAR%" -xf toolkit\tc-nn-toolkit.zip -C toolkit || goto :toolkit_fail
del toolkit\tc-nn-toolkit.zip
:toolkit_py
rem installed = python runs and the packages import (a broken half install is retried)
if exist "%TPY%" "%TPY%" -c "import onnx, torch" >nul 2>&1 && exit /b 0
echo === install Python 3.8 + toolkit packages into toolkit\python38
if not exist "%TPY%" (
    curl -fL -o toolkit\py38.zip "%PY38_URL%" || goto :toolkit_fail
    mkdir toolkit\python38
    "%TAR%" -xf toolkit\py38.zip -C toolkit\python38 || goto :toolkit_fail
    del toolkit\py38.zip
)
rem embeddable Python reads sys.path only from this file: add site-packages and the toolkit SDK
(
    echo python38.zip
    echo .
    echo Lib\site-packages
    echo ..\tc-nn-toolkit\EnlightSDK
    echo import site
) > toolkit\python38\python38._pth
"%TPY%" -m pip --version >nul 2>&1 && goto :toolkit_pkgs
curl -fL -o toolkit\python38\get-pip.py https://bootstrap.pypa.io/pip/3.8/get-pip.py || goto :toolkit_fail
"%TPY%" toolkit\python38\get-pip.py --no-warn-script-location || goto :toolkit_fail
:toolkit_pkgs
"%TPY%" -m pip install --no-warn-script-location -r toolkit\tc-nn-toolkit\requirements.txt torch==1.12.0 torchvision==0.13.0 onnx==1.12.0 || goto :toolkit_fail
exit /b 0
:toolkit_fail
echo [FAIL] toolkit install failed
exit /b 1

:need_venv
if exist "%VPY%" exit /b 0
where "%VPY%" >nul 2>&1 && exit /b 0
echo [FAIL] .venv not found. Run setup first
exit /b 1

rem :next_file_path <dir> <prefix> <ext> <outVar>
:next_file_path
set "_DIR=%~1"
set "_PRE=%~2"
set "_EXT=%~3"
set "_VAR=%~4"
if not exist "!_DIR!" mkdir "!_DIR!"
set /a "_N=1"
:next_file_loop
set "_CAND=!_DIR!\!_PRE!!_N!!_EXT!"
if exist "!_CAND!" (
    set /a "_N+=1"
    goto :next_file_loop
)
set "%_VAR%=%_CAND%"
exit /b 0

rem :next_dir_path <dir> <prefix> <outVar>
:next_dir_path
set "_DIR=%~1"
set "_PRE=%~2"
set "_VAR=%~3"
if not exist "!_DIR!" mkdir "!_DIR!"
set /a "_N=1"
:next_dir_loop
set "_CAND=!_DIR!\!_PRE!!_N!"
if exist "!_CAND!" (
    set /a "_N+=1"
    goto :next_dir_loop
)
set "%_VAR%=%_CAND%"
exit /b 0

rem :latest_file_path <dir> <prefix> <ext> <fallback> <outVar>
:latest_file_path
set "_DIR=%~1"
set "_PRE=%~2"
set "_EXT=%~3"
set "_FB=%~4"
set "_VAR=%~5"
set /a "_N=1"
:latest_file_scan
set "_CAND=!_DIR!\!_PRE!!_N!!_EXT!"
if exist "!_CAND!" (
    set /a "_N+=1"
    goto :latest_file_scan
)
set /a "_PREV=_N-1"
if !_PREV! geq 1 (
    set "_RES=!_DIR!\!_PRE!!_PREV!!_EXT!"
) else (
    set "_RES=!_FB!"
)
set "%_VAR%=%_RES%"
exit /b 0

rem :latest_npu_dir <dir> <prefix> <fallback> <outVar>
:latest_npu_dir
set "_DIR=%~1"
set "_PRE=%~2"
set "_FB=%~3"
set "_VAR=%~4"
set /a "_N=1"
:latest_npu_scan
set "_CAND=!_DIR!\!_PRE!!_N!"
if exist "!_CAND!\net.so" (
    set /a "_N+=1"
    goto :latest_npu_scan
)
set /a "_PREV=_N-1"
if !_PREV! geq 1 (
    set "_RES=!_DIR!\!_PRE!!_PREV!"
) else (
    set "_RES=!_FB!"
)
set "%_VAR%=%_RES%"
exit /b 0

:deploy
call :deploy_name || exit /b 1
call :ssh_keys || exit /b 1
call :latest_file_path "%EXPORT_DIR%" "model_" ".onnx" "%DEFAULT_ONNX%" DEPLOY_ONNX
call :latest_npu_dir "%EXPORT_DIR%" "npu_" "%DEFAULT_NPU%" DEPLOY_NPU
call :aig_build || goto :deploy_fail
echo === pack run files (AI-G only runs bin/topst: no make, python or compiler there)
if exist "%PKG%" del "%PKG%"
rem board settings are TOPST/*.json (tar.exe does not expand wildcards, so list them here)
set "BOARD_FILES="
for %%F in ("..\TOPST\*.json") do set "BOARD_FILES=!BOARD_FILES! TOPST/%%~nxF"
if not defined BOARD_FILES (
    echo [FAIL] no board json in TOPST/
    goto :deploy_fail
)
"%TAR%" -czf "%PKG%" -C .. TOPST/run.sh !BOARD_FILES!
if errorlevel 1 goto :deploy_fail
call :send %AIG_HOST% || goto :deploy_fail
del "%PKG%"
echo [OK] deploy done
exit /b 0
:deploy_fail
if exist "%PKG%" del "%PKG%"
echo [FAIL] deploy failed
exit /b 1

rem rm -rf runs on models/<DEPLOY_NAME>: an empty or path-like name would delete more than one model
:deploy_name
set "DEPLOY_NAME=%ARG1%"
if not defined DEPLOY_NAME set "DEPLOY_NAME=%DEFAULT_DEPLOY_NAME%"
powershell.exe -NoProfile -Command "if ($env:DEPLOY_NAME -notmatch '^[A-Za-z0-9_-]+$') { exit 1 }" >nul 2>&1
if errorlevel 1 (
    echo [FAIL] model folder name must contain only letters, numbers, _ or -
    exit /b 1
)
exit /b 0

:deploy_model
call :deploy_name || exit /b 1
call :ssh_keys || exit /b 1
call :latest_file_path "%EXPORT_DIR%" "model_" ".onnx" "%DEFAULT_ONNX%" DEPLOY_ONNX
call :latest_npu_dir "%EXPORT_DIR%" "npu_" "%DEFAULT_NPU%" DEPLOY_NPU
if not exist "!DEPLOY_ONNX!" if not exist "!DEPLOY_NPU!\net.so" (
    echo [FAIL] no model to send. Run export / convert first
    exit /b 1
)
echo === ai-g (%AIG_HOST%) models only -^> models/%DEPLOY_NAME%
call :send_models %AIG_HOST%
if errorlevel 1 (
    echo [FAIL] deploy-model failed
    exit /b 1
)
echo [OK] deploy-model done ^(restart ./run.sh on AI-G to load the new model^)
exit /b 0

:send
echo === ai-g (%1)
%RUN% scp %SSH_OPTS% "%PKG%" %BOARD_USER%@%1:/tmp/topst-deploy.tgz || exit /b 1
rem remove files dropped from the repo (boards/, samples/, ai-g-cpu.json) so run.sh does not see stale settings
set "OLD=%REMOTE_ROOT%/TOPST"
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "rm -rf %OLD%/boards %OLD%/samples %OLD%/ai-g-cpu.json && mkdir -p %REMOTE_ROOT% && tar -xzf /tmp/topst-deploy.tgz -C %REMOTE_ROOT% && rm -f /tmp/topst-deploy.tgz && mkdir -p %OLD%/bin" || exit /b 1
echo   files -^> ~/%REMOTE_ROOT%/TOPST  ^(run.sh, *.json^)
rem -3: copy D3-G -> AI-G through this PC (the boards have no keys to each other)
set "DIST=%BOARD_USER%@%D3G_HOST%:%REMOTE_ROOT%/TOPST/dist-aig"
%RUN% scp %SSH_OPTS% -3 %DIST%/topst %DIST%/libonnxruntime.so.1 %BOARD_USER%@%1:%REMOTE_ROOT%/TOPST/bin/ || exit /b 1
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "chmod +x %REMOTE_ROOT%/TOPST/run.sh %REMOTE_ROOT%/TOPST/bin/topst" || exit /b 1
echo   bin   -^> ~/%REMOTE_ROOT%/TOPST/bin  ^(run: ./run.sh^)
call :send_models %1
exit /b %errorlevel%

:send_models
set "OLD=%REMOTE_ROOT%/TOPST"
set "MODEL_DIR=%OLD%/models/%DEPLOY_NAME%"
rem back up old models\ into numbered models.prev\<n>\ so backups never overwrite each other
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "if [ -d %OLD%/models ]; then mkdir -p %OLD%/models.prev && IDX=1 && while [ -e %OLD%/models.prev/$IDX ]; do IDX=$((IDX+1)); done && cp -a %OLD%/models %OLD%/models.prev/$IDX; fi && mkdir -p %OLD%/models" || exit /b 1
echo   old models -^> ~/%OLD%/models.prev/^<n^>
if exist "!DEPLOY_ONNX!" (
    %RUN% scp %SSH_OPTS% "!DEPLOY_ONNX!" %BOARD_USER%@%1:%REMOTE_ROOT%/TOPST/models/model.onnx || exit /b 1
    echo   model -^> ~/%REMOTE_ROOT%/TOPST/models/model.onnx ^(from !DEPLOY_ONNX!^)
) else (
    echo [WARN] !DEPLOY_ONNX! not found - model not sent ^(run export first^)
)
if exist "!DEPLOY_NPU!\net.so" (
    %RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "rm -rf %MODEL_DIR%" || exit /b 1
    %RUN% scp %SSH_OPTS% -r "!DEPLOY_NPU!" %BOARD_USER%@%1:%MODEL_DIR% || exit /b 1
    echo   model -^> ~/%MODEL_DIR% ^(from !DEPLOY_NPU!^)
) else (
    echo [WARN] !DEPLOY_NPU!\net.so not found - NPU model not sent ^(run convert first^)
)
rem the AI-G has rebooted under load before: flush the copied files to disk
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 sync
exit /b 0

:aig_build
set "D3G=%BOARD_USER%@%D3G_HOST%"
set "AIG=%BOARD_USER%@%AIG_HOST%"
set "AIG_LIBS=%REMOTE_ROOT%/TOPST/third_party/aig-libs"
rem first time only: link against AI-G's own OpenCV (+ its deps), D3-G's OpenCV is a different version
rem the last file of the list below marks a complete copy
ssh %SSH_OPTS% -o BatchMode=yes %D3G% "test -f %AIG_LIBS%/libtcndnpu.so.1" >nul 2>&1 && goto :aig_build_make
echo === copy AI-G OpenCV libs -^> d3-g ^(first time^)
%RUN% ssh %SSH_OPTS% %D3G% "mkdir -p %AIG_LIBS%" || exit /b 1
%RUN% scp %SSH_OPTS% -3 %AIG%:/usr/lib/libopencv_core.so.405 %AIG%:/usr/lib/libopencv_imgproc.so.405 %AIG%:/usr/lib/libopencv_imgcodecs.so.405 %AIG%:/lib/libz.so.1 %AIG%:/usr/lib/libtbb.so.12 %AIG%:/usr/lib/libjpeg.so.62 %AIG%:/usr/lib/libwebp.so.7 %AIG%:/usr/lib/libpng16.so.16 %AIG%:/usr/lib/libtiff.so.5 %AIG%:/usr/lib/liblzma.so.5 %AIG%:/usr/lib/libtcndnpu.so.1 %D3G%:%AIG_LIBS%/ || exit /b 1
:aig_build_make
echo === build AI-G binary on d3-g (%D3G_HOST%) - pushed code only (git pull)
%RUN% ssh %SSH_OPTS% %D3G% "cd %REMOTE_ROOT% && git pull --ff-only && make -C TOPST build-aig" || exit /b 1
exit /b 0

:usage
echo usage: run.bat                       ^(menu^)
echo        run.bat setup
echo        run.bat train  --data datasets\mydata\data.yaml [options]
echo        run.bat release [model-folder]       ^(export + convert + deploy -^> AI-G models\^<folder^>, default: %DEFAULT_DEPLOY_NAME%^)
echo        run.bat deploy-model [model-folder]  ^(AI-G, models only^)
exit /b 0