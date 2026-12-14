@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not defined ADMIN_PASSWORD set ADMIN_PASSWORD=xmas2026
if not defined PORT set PORT=8080
if not defined MAX_PLAYERS set MAX_PLAYERS=64

echo ==================================================
echo   聖誕雀魂盃 2026 報名系統啟動中
echo   前台報名表單：http://localhost:%PORT%/
echo   主辦管理後台：http://localhost:%PORT%/admin
echo   目前後台密碼：%ADMIN_PASSWORD%
echo   正取人數上限：%MAX_PLAYERS% 人
echo ==================================================
echo.

where uv >nul 2>nul
if %errorlevel%==0 (
    uv run --python 3.11 server.py
    goto :eof
)

python server.py
