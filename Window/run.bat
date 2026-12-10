@echo off
rem TOPST Windows tool
rem   Double-click   -> menu
rem   run.bat setup                                   venv + libraries + SSH key on boards
rem   run.bat train  --data datasets\mydata\data.yaml [--epochs 100 ...]
rem   run.bat export [--weights runs\exp\weights\best.pt]   (default: latest best.pt)
rem   run.bat deploy                                  run.sh + boards + model + binary -> AI-G (scp; AI-G has no git)
rem   set DRYRUN=1   -> deploy prints ssh/scp commands only
rem   D3-G gets code with git pull, so deploy does not send code to D3-G.
rem   AI-G has no compiler: deploy builds the AI-G binary on D3-G (same aarch64 / glibc) from PUSHED code.
rem   On AI-G:  ~/TOPST-AI/TOPST/run.sh  (see run.sh for options)
setlocal
cd /d "%~dp0"

rem ---- board settings (never put passwords here) ----
set "BOARD_USER=topst"
set "AIG_HOST=10.10.16.106"
set "D3G_HOST=10.10.16.136"
rem relative to the board user's home
set "REMOTE_ROOT=TOPST-AI"

rem ---- PyTorch CUDA build (used by setup when an NVIDIA GPU is found) ----
rem check https://download.pytorch.org/whl/ for other CUDA versions (cu130, cu128 ...)
set "TORCH_CUDA=cu132"

set "ONNX=export\model.onnx"
set "NPU=export\model_npu.bin"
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

rem ---- command line: CMD + remaining args ----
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
if /i "%CMD%"=="setup"  call :setup  & goto :end
if /i "%CMD%"=="train"  call :train  & goto :end
if /i "%CMD%"=="export" call :export & goto :end
if /i "%CMD%"=="deploy" call :deploy & goto :end
call :usage
exit /b 2
:end
exit /b %errorlevel%

rem ================= menu (double-click) =================
:menu
echo.
echo ================ TOPST ================
echo   1. setup        venv + libraries + SSH key
echo   2. train
echo   3. export       latest best.pt -^> export\model.onnx
echo   4. deploy       binary + model + run.sh -^> AI-G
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
if "%SEL%"=="3" (call :export & goto :menu_done)
if "%SEL%"=="4" (call :deploy & goto :menu_done)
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

rem ================= setup =================
:setup
if not exist "%VPY%" (
    echo === create .venv
    %PY% -m venv .venv || goto :setup_fail
)
"%VPY%" -m pip install --upgrade pip || goto :setup_fail
call :torch_cuda || goto :setup_fail
echo === install requirements
"%VPY%" -m pip install -r requirements.txt || goto :setup_fail

set "KEY=%USERPROFILE%\.ssh\id_ed25519"
if not exist "%KEY%" (
    echo === create SSH key
    if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
    ssh-keygen -q -t ed25519 -N "" -f "%KEY%" || goto :setup_fail
)
call :register %AIG_HOST%
call :register %D3G_HOST%
echo [OK] setup done
exit /b 0
:setup_fail
echo [FAIL] setup failed
exit /b 1

rem ---- :torch_cuda  (NVIDIA GPU -> CUDA torch before requirements, so pip keeps it) ----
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

rem ---- :register <host>  (skips if key already works; board offline -> warn only) ----
:register
ssh %SSH_OPTS% -o BatchMode=yes %BOARD_USER%@%1 exit >nul 2>&1 && (
    echo === %1 : SSH key already registered
    exit /b 0
)
echo === %1 : enter the board password once to register the SSH key
type "%KEY%.pub" | ssh %SSH_OPTS% %BOARD_USER%@%1 "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
if errorlevel 1 echo [WARN] %1 : key not registered - board off or unreachable? run setup again later
exit /b 0

rem ================= train / export =================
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
"%VPY%" export.py %ARGS%
if errorlevel 1 (
    echo [FAIL] export failed
    exit /b 1
)
exit /b 0

:need_venv
if exist "%VPY%" exit /b 0
where "%VPY%" >nul 2>&1 && exit /b 0
echo [FAIL] .venv not found. Run setup first
exit /b 1

rem ================= deploy =================
:deploy
rem "deploy" and "deploy ai-g" both go to AI-G
if defined ARG1 if /i not "%ARG1%"=="ai-g" (
    call :usage
    exit /b 2
)
call :aig_build || goto :deploy_fail
echo === pack run files (AI-G only runs bin/topst: no make, python or compiler there)
if exist "%PKG%" del "%PKG%"
"%TAR%" -czf "%PKG%" -C .. TOPST/run.sh TOPST/boards TOPST/samples
if errorlevel 1 goto :deploy_fail
call :send %AIG_HOST% || goto :deploy_fail
del "%PKG%"
echo [OK] deploy done
exit /b 0
:deploy_fail
if exist "%PKG%" del "%PKG%"
echo [FAIL] deploy failed
exit /b 1

rem ---- :send <host> ----
:send
echo === ai-g (%1)
%RUN% scp %SSH_OPTS% "%PKG%" %BOARD_USER%@%1:/tmp/topst-deploy.tgz || exit /b 1
rem also remove what older deploys sent (sources unusable on AI-G)
set "OLD=%REMOTE_ROOT%/TOPST"
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "rm -rf %OLD%/Makefile %OLD%/README.md %OLD%/cpp %OLD%/python && mkdir -p %REMOTE_ROOT% && tar -xzf /tmp/topst-deploy.tgz -C %REMOTE_ROOT% && rm -f /tmp/topst-deploy.tgz && mkdir -p %OLD%/models %OLD%/bin" || exit /b 1
echo   files -^> ~/%REMOTE_ROOT%/TOPST  ^(run.sh, boards, samples^)
rem -3: copy D3-G -> AI-G through this PC (the boards have no keys to each other)
set "DIST=%BOARD_USER%@%D3G_HOST%:%REMOTE_ROOT%/TOPST/dist-aig"
%RUN% scp %SSH_OPTS% -3 %DIST%/topst %DIST%/libonnxruntime.so.1 %BOARD_USER%@%1:%REMOTE_ROOT%/TOPST/bin/ || exit /b 1
%RUN% ssh %SSH_OPTS% %BOARD_USER%@%1 "chmod +x %REMOTE_ROOT%/TOPST/run.sh %REMOTE_ROOT%/TOPST/bin/topst" || exit /b 1
echo   bin   -^> ~/%REMOTE_ROOT%/TOPST/bin  ^(run: ./run.sh^)
if exist "%ONNX%" (
    %RUN% scp %SSH_OPTS% "%ONNX%" %BOARD_USER%@%1:%REMOTE_ROOT%/TOPST/models/ || exit /b 1
    echo   model -^> ~/%REMOTE_ROOT%/TOPST/models/model.onnx
) else (
    echo [WARN] %ONNX% not found - model not sent ^(run export first^)
)
if exist "%NPU%" (
    %RUN% scp %SSH_OPTS% "%NPU%" %BOARD_USER%@%1:%REMOTE_ROOT%/TOPST/models/ || exit /b 1
    echo   model -^> ~/%REMOTE_ROOT%/TOPST/models/model_npu.bin
) else (
    echo [WARN] %NPU% not found - NPU model not sent
)
exit /b 0

rem ---- :aig_build  AI-G binary built on D3-G -> D3-G ~/TOPST-AI/TOPST/dist-aig ----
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

rem ================= misc =================
:usage
echo usage: run.bat                       ^(menu^)
echo        run.bat setup
echo        run.bat train  --data datasets\mydata\data.yaml [options]
echo        run.bat export [--weights runs\exp\weights\best.pt]
echo        run.bat deploy                    ^(AI-G^)
exit /b 0
