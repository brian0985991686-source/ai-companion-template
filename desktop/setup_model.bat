@echo off
cd /d "%~dp0"
title Dafeiyu - setup model
python setup_model.py %*
echo.
echo ===== Finished. Press any key to close this window. =====
pause >nul
