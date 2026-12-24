@echo off
rem The game in its own window. Double-click it.
rem   start.bat --live                    in the browser instead: real models, capped at 1 USD
rem   start.bat --live --host 0.0.0.0     the same, also reachable from the phone
if not "%~1"=="" goto browser
call "%~dp0run.bat" -c "import webview"
if errorlevel 1 goto failed
set PYTHONUTF8=1
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe -m app.window
exit /b 0
:browser
call "%~dp0run.bat" -m app --open %*
if errorlevel 1 goto failed
exit /b 0
:failed
pause
exit /b 1
