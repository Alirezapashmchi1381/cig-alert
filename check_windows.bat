@echo off
setlocal enabledelayedexpansion
rem ============================================================
rem  check_windows.bat - verification / backtest runner for cig-alert
rem
rem  Usage:
rem    check_windows.bat          (same as "all")
rem    check_windows.bat all
rem    check_windows.bat install
rem    check_windows.bat launcher
rem    check_windows.bat tk
rem    check_windows.bat run
rem    check_windows.bat firewall
rem
rem  Prints exactly one "PASS: <check>" or "FAIL: <check>" line per
rem  requested check. Aggregate exit code: 0 success, 2 installed-but-
rem  no-Tk, >=1 hard failure. Plain ASCII only.
rem ============================================================

pushd "%~dp0"

set "SCOPE=%~1"
if "%SCOPE%"=="" set "SCOPE=all"
set "HARD_FAIL=0"
set "NO_TK=0"

rem ---------- Probe launcher (locked order) ----------
set "PY="
if defined PYTHON for /f "delims=" %%v in ('"%PYTHON%" -c "import sys;print(sys.version)" 2^>nul') do set "PY=%PYTHON%"
if not defined PY for /f "delims=" %%v in ('py -3 -c "import sys;print(sys.version)" 2^>nul') do set "PY=py -3"
if not defined PY for /f "delims=" %%v in ('python -c "import sys;print(sys.version)" 2^>nul') do set "PY=python"
if not defined PY for /f "delims=" %%v in ('python3 -c "import sys;print(sys.version)" 2^>nul') do set "PY=python3"
if not defined PY set "HARD_FAIL=1"

if not "%SCOPE%"=="all" if not "%SCOPE%"=="launcher" if not "%SCOPE%"=="install" if not "%SCOPE%"=="tk" if not "%SCOPE%"=="run" if not "%SCOPE%"=="firewall" (
    echo FAIL: unknown subcommand "%SCOPE%".
    echo USAGE: all ^| install ^| launcher ^| tk ^| run ^| firewall
    exit /b 1
)

rem ---------- check: launcher ----------
if "%SCOPE%"=="all" goto :do_launcher
if "%SCOPE%"=="launcher" goto :do_launcher
goto :after_launcher
:do_launcher
if defined PY (
    echo PASS: launcher "%PY%" found.
) else (
    echo FAIL: launcher no Python (3.10+) found; set %%PYTHON%% or install Python.
    set "HARD_FAIL=1"
)
:after_launcher

rem ---------- check: install ----------
if "%SCOPE%"=="all" goto :do_install
if "%SCOPE%"=="install" goto :do_install
goto :after_install
:do_install
if not defined PY (
    echo FAIL: install cannot proceed without a Python launcher.
    set "HARD_FAIL=1"
) else (
    %PY% -m pip show cig-alert >nul 2>&1
    if errorlevel 1 (
        echo FAIL: install package cig-alert is not installed. Run install_windows.bat first.
        set "HARD_FAIL=1"
    ) else (
        echo PASS: install package cig-alert is installed.
    )
)
:after_install

rem ---------- check: tk ----------
if "%SCOPE%"=="all" goto :do_tk
if "%SCOPE%"=="tk" goto :do_tk
goto :after_tk
:do_tk
if not defined PY (
    echo FAIL: tk cannot be checked without a Python launcher.
    set "HARD_FAIL=1"
) else (
    %PY% -c "import tkinter" >nul 2>&1
    if errorlevel 1 (
        echo FAIL: tk Tcl/Tk is not installed.
        echo HINT: re-run the Python installer and tick 'tcl/tk and IDLE' optional feature, or `winget install Python.Python.3.12`
        set "NO_TK=1"
    ) else (
        echo PASS: tk Tcl/Tk is available.
    )
)
:after_tk

rem ---------- check: run (headless import/smoke, no peer required) ----------
if "%SCOPE%"=="all" goto :do_run
if "%SCOPE%"=="run" goto :do_run
goto :after_run
:do_run
if not defined PY (
    echo FAIL: run cannot be checked without a Python launcher.
    set "HARD_FAIL=1"
) else (
    %PY% -c "import cig_alert.main, cig_alert.network, cig_alert.models.events" >nul 2>&1
    if errorlevel 1 (
        echo FAIL: run package imports failed. Re-run install_windows.bat.
        set "HARD_FAIL=1"
    ) else (
        echo PASS: run package imports cleanly.
    )
)
:after_run

rem ---------- check: firewall (informational, never fails) ----------
if "%SCOPE%"=="all" goto :do_firewall
if "%SCOPE%"=="firewall" goto :do_firewall
goto :after_firewall
:do_firewall
netsh advfirewall firewall show rule name="cig-alert UDP 50505" >nul 2>&1
if errorlevel 1 (
    echo WARN: firewall rule "cig-alert UDP 50505" not found (may not be elevated).
    echo HINT: run as Administrator: netsh advfirewall firewall add rule name="cig-alert UDP 50505" dir=in action=allow protocol=UDP localport=50505
) else (
    echo PASS: firewall rule "cig-alert UDP 50505" present.
)
:after_firewall

rem ---------- aggregate exit code ----------
if "%NO_TK%"=="1" (
    exit /b 2
)
if "%HARD_FAIL%"=="1" (
    exit /b 1
)
exit /b 0
