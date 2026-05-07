@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 调试2 - 解析搜狗链接的真实地址
echo.
py debug_links2.py
pause
