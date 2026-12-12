@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 看她的觸碰紀錄
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0touch_check.ps1"
echo.
pause
