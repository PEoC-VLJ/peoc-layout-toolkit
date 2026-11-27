@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
echo ============================================================
echo PEoC Power Switch Extractor - Windows installer
echo ============================================================
echo This installer uses Windows PowerShell; external Python is NOT required.
echo It will NOT install XSection or NumPy automatically.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%install_windows.ps1" %*
set "STATUS=%ERRORLEVEL%"
echo.
if not "%STATUS%"=="0" (echo [ERROR] Installation failed.) else (echo [OK] Installation completed.)
echo Press any key to close this window...
pause >nul
exit /b %STATUS%
