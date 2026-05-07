@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在测试，请稍候...
echo ==================== > test_log.txt
echo 测试时间: %DATE% %TIME% >> test_log.txt
echo ==================== >> test_log.txt
py --version >> test_log.txt 2>&1
echo ---- >> test_log.txt
py test_browser.py >> test_log.txt 2>&1
echo ---- >> test_log.txt
echo 测试完成 >> test_log.txt
echo 请打开 test_log.txt 查看结果
pause
