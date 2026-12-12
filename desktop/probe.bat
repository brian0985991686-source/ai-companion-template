@echo off
cd /d "%~dp0"
title Dafeiyu - probe
python stage_chat.py --probe
echo.
echo ===== Finished. Press any key to close this window. =====
pause >nul
