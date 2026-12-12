@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 匯入舊對話到記憶星圖（可以中途關掉，下次接著做）
python import_memory.py %*
echo.
echo ===== 按任意鍵關閉 =====
pause >nul
