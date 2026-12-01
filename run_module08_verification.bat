@echo off
REM Module 08 verification (Windows). Usage: run_module08_verification.bat [all^|core^|extended^|generate-one ID^|validate-one ID^|validate-all^|ground^|ik^|transitions^|events^|visual^|regression^|benchmark^|render^|package]
REM STATUS: NOT_TESTED on Windows
set MODE=%1
if "%MODE%"=="" set MODE=all
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_module08_verification.ps1" -Mode %MODE% -Id "%2"
exit /b %ERRORLEVEL%
