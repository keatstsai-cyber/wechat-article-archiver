@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 调试模式 - 查看页面链接
echo.
py debug_links.py
pause
