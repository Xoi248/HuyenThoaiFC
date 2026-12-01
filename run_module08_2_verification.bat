@echo off
rem Module 08.2 - Golden Motion Quality Gate (Windows). NOT_TESTED on Windows: forwards to the PowerShell runner.
powershell -ExecutionPolicy Bypass -File "%~dp0run_module08_2_verification.ps1" -Option %1
exit /b %ERRORLEVEL%
