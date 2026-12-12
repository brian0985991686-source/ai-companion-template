@echo off
cd /d "%~dp0"
title Dafeiyu - cloud test
python stage_chat.py --remote-test
echo.
echo ===== Finished. Press any key to close this window. =====
pause >nul
