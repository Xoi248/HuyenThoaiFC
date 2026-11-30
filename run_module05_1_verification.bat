@echo off
REM Module 05.1 - one-click hip_near repair verification (calls the PowerShell runner)
REM Optional: set GODOT_PATH=C:\Godot\Godot_v4.7.2-stable_win64_console.exe
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module05_1_verification.ps1" %*
echo.
pause
