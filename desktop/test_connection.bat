@echo off
cd /d "%~dp0"
title Dafeiyu - connection test
python stage_chat.py --say "[[emotion|害羞]]測試成功，我聽得到你"
echo.
echo ===== Finished. Press any key to close this window. =====
pause >nul
