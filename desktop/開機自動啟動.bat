@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=Join-Path ([Environment]::GetFolderPath('Startup')) 'Pet_desktop.lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); $s.TargetPath=(Join-Path (Get-Location) 'start_ui.bat'); $s.WorkingDirectory=(Get-Location).Path; $s.WindowStyle=7; $s.Save(); Write-Host OK: $p"
echo.
echo 好了：之後開機會自動叫醒她（黑視窗會縮小在工作列）。
echo 不想要了就雙擊「取消開機自動啟動.bat」。
pause
