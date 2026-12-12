@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 安裝出圖工具（梗圖壓字、千問模型）
echo [1/2] 安裝 Pillow（梗圖壓字）…
python -m pip install --upgrade pillow
echo.
echo [2/2] 檢查 ComfyUI 和千問模型…
python setup_qwen.py %*
echo.
echo ===== 完成，按任意鍵關閉 =====
pause >nul
