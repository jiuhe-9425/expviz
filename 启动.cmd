@echo off
rem ============================================================
rem  Experimental Data Visualization Tool - Windows launcher
rem
rem  Double-click this file. The first time it opens a guide page
rem  in your browser; after that it just starts the app.
rem
rem  IMPORTANT: This file must stay **pure ASCII**.
rem  cmd.exe reads a batch file using the console ANSI code page
rem  (936 on Chinese Windows). UTF-8 Chinese literals inside the
rem  file get mis-decoded, which desynchronises cmd's line
rem  splitting and produces truncated commands like:
rem      'rrorlevel' is not recognized ...
rem      nor was unexpected at this time.
rem  All Chinese user-facing text lives in guide\index.html
rem  (UTF-8, rendered by the browser) and in logs\launcher.log.
rem
rem  Also: no "chcp 65001" here - changing the code page mid-file
rem  does not reliably change how the rest of the file is parsed.
rem
rem  Runtime-expanded paths (%~dp0) are safe even when the folder
rem  name contains Chinese characters.
rem ============================================================
setlocal EnableExtensions
set "HERE=%~dp0"

rem ---------- 1. locate Python ----------
rem  PYEXE = program name; PYARGS = arguments. They MUST be kept apart:
rem  putting "py -3" into PYEXE and then calling "%PYEXE%" makes cmd look
rem  for a program literally named "py -3", which fails with
rem      '"py -3"' is not recognized as an internal or external command
rem  The official python.org Windows installer ALWAYS ships py.exe, so every
rem  user who followed the guide page would hit this. Keep them separate.
set "PYEXE="
set "PYARGS="

py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PYEXE=py"
if not errorlevel 1 set "PYARGS=-3"
if defined PYEXE goto :run

rem Skip the Microsoft Store app alias (it is a fake "not installed")
where python 2>nul | find /i /v "\\WindowsApps\\" >nul
if not errorlevel 1 goto :try_python
goto :nopython

:try_python
python -c "import sys" >nul 2>&1
if errorlevel 1 goto :nopython
set "PYEXE=python"

rem ---------- 2. start ----------
:run
"%PYEXE%" %PYARGS% "%HERE%launcher.py" --first-run
if errorlevel 1 goto :failed
endlocal
exit /b 0

rem ---------- 3. no Python: open the illustrated guide ----------
:nopython
start "" "%HERE%guide\index.html"
timeout /t 12 >nul
endlocal
exit /b 0

rem ---------- 4. failed: leave a trace ----------
:failed
echo.
echo Failed to start. Details are in the log file:
echo   %HERE%logs\launcher.log
echo.
pause
endlocal
exit /b 1
