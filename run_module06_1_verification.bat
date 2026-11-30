@echo off
REM Module 06.1 - one-click verification (calls the PowerShell runner). NOT_TESTED on Windows.
REM Usage: run_module06_1_verification.bat [-Mode all^|joint^|regression^|production^|holdout^|benchmark^|review^|rebuild-cache^|no-cache] [-Joint elbow_far]
REM Optional: set GODOT_PATH=C:\Godot\Godot_v4.7.2-stable_win64_console.exe
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module06_1_verification.ps1" %*
echo.
pause
