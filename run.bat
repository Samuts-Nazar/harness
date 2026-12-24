@echo off
rem Runs Python with everything this project needs. The first run makes .venv (a minute or two).
rem   run.bat -m app.timings
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
if exist .venv\Scripts\python.exe goto deps
set "PY=python"
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 goto nopython
echo First run: preparing Python packages...
%PY% -m venv .venv
if errorlevel 1 goto failed
:deps
fc /b requirements.txt .venv\installed.txt >nul 2>nul
if not errorlevel 1 goto run
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt .venv\installed.txt >nul
:run
.venv\Scripts\python.exe %*
exit /b %errorlevel%
:nopython
echo Python 3.11 or newer is needed: https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" in the installer, then start this again.
exit /b 1
:failed
echo Setup failed, see the message above. Delete the .venv folder and try again.
exit /b 1
