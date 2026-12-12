@echo off
cd /d "%~dp0"
title list models
python stage_chat.py --list-models
echo.
echo ===== Finished. Press any key to close this window. =====
pause >nul
