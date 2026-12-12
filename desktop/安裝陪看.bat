@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 安裝陪看（讀影片字幕）
echo 安裝讀字幕的工具 rapidocr（只要裝一次，約 60 MB）…
python -m pip install --upgrade rapidocr_onnxruntime pillow numpy
echo.
echo ===== 完成。重開 start_ui.bat 之後按 📺 就能陪看，按任意鍵關閉 =====
pause >nul
