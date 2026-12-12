@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 整理貼圖
python sticker_tool.py
echo.
echo ===== 按任意鍵關閉 =====
pause >nul
