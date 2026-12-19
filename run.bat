@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "FISHING_PYTHON=python"
if exist "C:\Python312\python.exe" set "FISHING_PYTHON=C:\Python312\python.exe"
"%FISHING_PYTHON%" gui.py
if errorlevel 1 pause
