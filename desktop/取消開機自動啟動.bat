@echo off
chcp 65001 >nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Pet_desktop.lnk" 2>nul
echo 已取消：開機不會再自動叫醒她。
pause
