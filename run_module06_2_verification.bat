@echo off
REM Module 06.2 verification (Windows). Usage: run_module06_2_verification.bat [all^|validate^|regression^|review]   STATUS: NOT_TESTED on Windows
set MODE=%1
if "%MODE%"=="" set MODE=all
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module06_2_verification.ps1" -Mode %MODE%
exit /b %ERRORLEVEL%
