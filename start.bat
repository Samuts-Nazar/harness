@echo off
rem The game in the browser. Double-click: offline, free, scripted answers.
rem   start.bat --live                    real models (key in .env, costs money, capped at 1 USD)
rem   start.bat --live --host 0.0.0.0     the same, also reachable from the phone
call "%~dp0run.bat" -m app --open %*
if errorlevel 1 pause
