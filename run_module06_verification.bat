@echo off
REM Module 06 - one-click auto weight verification (calls the PowerShell runner)
REM Optional: set GODOT_PATH=C:\Godot\Godot_v4.7.2-stable_win64_console.exe
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module06_verification.ps1" %*
echo.
pause
