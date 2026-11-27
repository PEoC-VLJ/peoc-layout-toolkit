@echo off
setlocal EnableExtensions DisableDelayedExpansion
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0manage_versions.ps1" %*
set "STATUS=%ERRORLEVEL%"
pause
exit /b %STATUS%
