@echo off
REM Module 07 verification (Windows). Usage: run_module07_verification.bat [all^|validate^|render^|benchmark^|regression^|review]   STATUS: NOT_TESTED on Windows
set MODE=%1
if "%MODE%"=="" set MODE=all
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module07_verification.ps1" -Mode %MODE%
exit /b %ERRORLEVEL%
