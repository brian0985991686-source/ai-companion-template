@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 聊天視窗（縮小就好，不要關）
python stage_ui.py
echo.
pause
