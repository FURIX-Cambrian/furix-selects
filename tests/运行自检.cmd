@echo off
cd /d "%~dp0.."
python tests\smoke.py %*
echo.
pause
