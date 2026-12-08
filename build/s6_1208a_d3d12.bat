@echo off
REM ============================================================
REM  s6_1208a.bat -- full engine build for THIS repo (Qwen3.8-27B-Coder390 line)
REM
REM  Ownership (2026-10-12 decoupling, T-NO-FOREIGN-WRITE):
REM    this script reads/writes ONLY inside this repo.
REM   . SRC   : J:\ninfer-kvmem\engine-src\src-tree\fusion-engine-src
REM             repo-owned source tree, branch line-coder390
REM             base = upstream 1314521gjy/ninfer-fusion-kvmem + Bonsai-line cherry-picks
REM                    + this line's patches (see patches/ and build history 3.19 / 3.20)
REM   . BUILD : J:\ninfer-kvmem\build-out\build-1208a-d3d12   (repo-owned build dir, gitignored)
REM   . LOG   : J:\ninfer-kvmem\build-out\build_engine.log
REM   . VSLANG=1033 : kept for legibility only. MEASURED 2026-10-12 03:5x:
REM             (a) it does NOT switch cl to English here (build log = 29857 Chinese
REM                 include lines / 0 English ones), so it fixes nothing;
REM             (b) it is NOT needed for dependency tracking anyway: CMake auto-detects
REM                 the localized prefix (CMakeFiles/rules.ninja -> msvc_deps_prefix =
REM                 "<localized>") and the rules use "deps = msvc", and .ninja_deps
REM                 does grow during the build => header deps ARE recorded.
REM             => earlier claim "ledger45 root cause = Chinese /showIncludes prefix"
REM                is RETRACTED (see build history section 3.21 correction).
REM             => discipline "edit a header => full rebuild" STAYS until the decisive
REM                test (touch a header, then "ninja -n") confirms consumers requeue.
REM   . parallel 20 : this box is an i7-14700K (20 cores / 28 threads, 128 GiB); 16 was below its core count.
REM  ASCII-only on purpose: cmd parses a .bat in the OEM/ANSI codepage.
REM ============================================================
setlocal
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 (echo VCVARS-FAILED & exit /b 1)
set "VSLANG=1033"
set "PATH=J:\vcpkg\downloads\tools\ninja-1.13.2-windows;J:\Bonsai\landing\cuda-13.3\bin;C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%PATH%"
set "VCPKG_VISUAL_STUDIO_PATH=C:\Program Files\Microsoft Visual Studio\2022\Community"
set "VCPKG_ROOT=J:\vcpkg"
set "VCPKG_TARGET_TRIPLET=x64-windows"
set "SRC=J:\ninfer-kvmem\engine-src\src-tree\fusion-engine-src"
if not defined BUILD set "BUILD=J:\ninfer-kvmem\build-out\build-1208a-d3d12"
if not defined LOG set "LOG=J:\ninfer-kvmem\build-out\build_engine.log"
if not exist "%BUILD%" mkdir "%BUILD%"

REM append (not overwrite): every resumed run leaves a trace
echo === build started %DATE% %TIME% === >> "%LOG%"
REM ---- 2026-11-17 machine gate 0a: platform topology must match PLATFORM.json (T#0088) ----
powershell -NoProfile -ExecutionPolicy Bypass -File "J:\ninfer-kvmem\build\topology_check.ps1" -Log "%LOG%"
if errorlevel 1 exit /b 9
REM ---- 2026-11-17 machine gate 0b: any .h change forces full rebuild (T#0086) ----
powershell -NoProfile -ExecutionPolicy Bypass -File "J:\ninfer-kvmem\build\header_guard.ps1" -Src "%SRC%" -Build "%BUILD%" -Log "%LOG%"
if errorlevel 1 exit /b 10
REM IMPORTANT: this file must stay LF-safe: NO caret continuations, NO "( )" blocks,
REM NO goto/labels. 2026-10-12 lesson: this file is written with LF endings; cmd
REM mis-splits "^" continuations and parenthesised blocks => stray tokens executed
REM ("'D_TYPE' is not recognized") and a bogus CONFIGURE-FAILED echo, while the real
REM cmake calls still ran. Keep every command on ONE line.
echo [configure if needed] ... >> "%LOG%"
if not exist "%BUILD%\CMakeCache.txt" cmake -G Ninja -S "%SRC%" -B "%BUILD%" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120a -DCMAKE_CUDA_COMPILER=J:/Bonsai/landing/cuda-13.3/bin/nvcc.exe -DNINFER_SM120_NATIVE=ON -DCMAKE_PREFIX_PATH=J:/vcpkg/installed/x64-windows -DCMAKE_TOOLCHAIN_FILE=J:/vcpkg/scripts/buildsystems/vcpkg.cmake -DVCPKG_TARGET_TRIPLET=x64-windows -DVCPKG_MANIFEST_INSTALL=OFF -DVCPKG_MANIFEST_MODE=OFF -DVCPKG_INSTALLED_DIR=J:/vcpkg/installed -DNINFER_BUILD_APPS=ON -DBUILD_TESTING=OFF -DNINFER_BUILD_BENCHMARKS=OFF -DNINFER_D3D12_RESIDENCY=ON >> "%LOG%" 2>&1
if not exist "%BUILD%\build.ninja" echo CONFIGURE-MISSING-BUILD-NINJA >> "%LOG%"
if exist "%BUILD%\build.ninja" echo CONFIGURE-OK >> "%LOG%"
echo [build] full graph, 20 jobs ... >> "%LOG%"
cmake --build "%BUILD%" --parallel 20 >> "%LOG%" 2>&1
set "BUILD_RC=%ERRORLEVEL%"
echo BUILD-EXIT=%BUILD_RC% %DATE% %TIME% >> "%LOG%"
echo BUILD-EXIT=%BUILD_RC%
if not "%BUILD_RC%"=="0" echo BUILD-FAILED rc=%BUILD_RC% skip arch-gate/deploy/archive >> "%LOG%"
if not "%BUILD_RC%"=="0" exit /b %BUILD_RC%
REM ---- 2026-10-30 machine gate 1: product arch must be all sm_120a (recipe step 4) ----
if exist "%BUILD%\apps\ninfer-serve.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "J:\ninfer-kvmem\build\gates_arch_product.ps1" -Exe "%BUILD%\apps\ninfer-serve.exe" -Log "%LOG%"
if errorlevel 1 exit /b 2
REM ---- 2026-10-30 machine gate 2: deploy runtime DLLs next to exe (sha verified) ----
if exist "%BUILD%\apps\ninfer-serve.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "J:\ninfer-kvmem\build\deploy_dlls.ps1" -To "%BUILD%\apps"
if errorlevel 1 exit /b 3
if exist "%BUILD%\apps\ninfer-serve.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "J:\ninfer-kvmem\tools\archive_build_output.ps1" -Source "%BUILD%\apps\ninfer-serve.exe" -Log "%LOG%"
exit /b %BUILD_RC%
