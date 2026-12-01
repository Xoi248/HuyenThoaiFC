@echo off
rem Module 08.1 verification (Windows). NOT_TESTED on Windows. Forwards to PowerShell.
powershell -ExecutionPolicy Bypass -File "%~dp0run_module08_1_verification.ps1" -Option %1
exit /b %ERRORLEVEL%
