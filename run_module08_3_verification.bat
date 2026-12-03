@echo off
rem Module 08.3 - Transition Finalization & Visual Acceptance (Windows). NOT_TESTED on Windows: forwards to the PowerShell runner.
powershell -ExecutionPolicy Bypass -File "%~dp0run_module08_3_verification.ps1" -Option %1
exit /b %ERRORLEVEL%
