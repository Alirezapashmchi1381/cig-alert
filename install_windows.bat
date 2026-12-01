@echo off
setlocal
rem ============================================================
rem  install_windows.bat - Windows installer for cig-alert
rem
rem  Probe Python launcher, check Tk, pip install the package,
rem  drop a Start Menu shortcut, open inbound UDP 50505 best-effort.
rem  Exit codes: 0 success, 2 installed-but-no-Tk, >=1 hard failure.
rem  Plain ASCII only (legacy cmd.exe codepage safe).
rem ============================================================

rem Work relative to the directory this script lives in (spaces/UAC-safe).
pushd "%~dp0"

set "PY="

rem --- Probe Python launcher: first that prints a version wins ---
rem Candidate order locked: %PYTHON% -> py -3 -> python -> python3
if defined PYTHON for /f "delims=" %%v in ('"%PYTHON%" -c "import sys;print(sys.version)" 2^>nul') do set "PY=%PYTHON%"
if not defined PY for /f "delims=" %%v in ('py -3 -c "import sys;print(sys.version)" 2^>nul') do set "PY=py -3"
if not defined PY for /f "delims=" %%v in ('python -c "import sys;print(sys.version)" 2^>nul') do set "PY=python"
if not defined PY for /f "delims=" %%v in ('python3 -c "import sys;print(sys.version)" 2^>nul') do set "PY=python3"

if not defined PY (
    echo.
    echo FAIL: no Python launcher found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/,
    echo or set %%PYTHON%% to your python.exe path, then re-run this script.
    exit /b 1
)

echo Using Python launcher: %PY%

rem --- Check Tcl/Tk is available (hard runtime requirement) ---
%PY% -c "import tkinter" >nul 2>&1
if errorlevel 1 (
    echo.
    echo FAIL: Python was found, but the Tcl/Tk GUI toolkit is not installed.
    echo HINT: re-run the Python installer and tick 'tcl/tk and IDLE' optional feature, or `winget install Python.Python.3.12`
    echo.
    exit /b 2
)
echo OK: Tcl/Tk is available.

rem --- Stop any running instance so files are not locked ---
taskkill /IM cig-alert.exe /F >nul 2>&1
if not errorlevel 1 echo OK: stopped a running cig-alert.

rem --- Install the package ---
echo Installing cig-alert with pip...
%PY% -m pip install --force-reinstall .
if errorlevel 1 (
    echo.
    echo FAIL: pip install failed.
    echo HINT: if %%PY%% -m pip is missing or broken, install pip via
    echo   %%PY%% -m ensurepip --upgrade
    echo or reinstall Python 3.10+ with pip, then re-run this script.
    echo.
    exit /b 1
)
echo OK: package installed.

rem --- Create Start Menu shortcut (idempotent) ---
for /f "delims=" %%d in ('"%PY%" -c "import os,sys;print(os.path.join(os.path.dirname(sys.executable),'Scripts'))" 2^>nul') do set "SCRIPTS=%%d"
set "CIGLNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\cig-alert.lnk"
set "CIGEXE=%SCRIPTS%\cig-alert.exe"
set "CIGWORK=%CD%"
if exist "%CIGLNK%" del /q "%CIGLNK%" >nul 2>&1
if not exist "%SCRIPTS%\cig-alert.exe" (
    echo WARN: expected console entry at "%SCRIPTS%\cig-alert.exe" but it is missing.
    echo WARN: skipping Start Menu shortcut.
) else (
    powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CIGLNK); $s.TargetPath=$env:CIGEXE; $s.WorkingDirectory=$env:CIGWORK; $s.Save()"
    if errorlevel 1 (
        echo WARN: could not create Start Menu shortcut.
    ) else (
        echo OK: Start Menu shortcut created.
    )
)

rem --- Open inbound UDP 50505 best-effort (never fails the install) ---
netsh advfirewall firewall add rule name="cig-alert UDP 50505" dir=in action=allow protocol=UDP localport=50505 >nul 2>&1
if errorlevel 1 (
    echo.
    echo WARN: could not add the inbound UDP 50505 firewall rule.
    echo This usually means the shell is not elevated or a Group Policy blocks it.
    echo To add it manually, run as Administrator:
    echo   netsh advfirewall firewall add rule name="cig-alert UDP 50505" dir=in action=allow protocol=UDP localport=50505
    echo.
)

echo.
echo Done. cig-alert is installed. Launch it with "cig-alert" from a Terminal,
echo or run check_windows.bat all to verify the installation.
echo.
popd
exit /b 0
