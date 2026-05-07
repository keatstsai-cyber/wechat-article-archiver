@echo off
chcp 65001 >nul
echo ====================================
echo  设置 DNS 为 114.114.114.114
echo ====================================
echo.
echo 正在查找当前活动的网络适配器...
netsh interface ip show config | findstr /i "以太网 WiFi 无线" >nul
if %errorlevel% equ 0 (
    for /f "tokens=1 delims=:" %%a in ('netsh interface ip show config ^| findstr /i "以太网 WiFi 无线"') do (
        set "adapter=%%a"
    )
    echo 找到网络适配器: %adapter%
    echo 设置 DNS...
    netsh interface ip set dns "%adapter%" static 114.114.114.114 primary
    netsh interface ip add dns "%adapter%" 223.5.5.5 index=2
    echo.
    echo 刷新 DNS 缓存...
    ipconfig /flushdns
    echo.
    echo ====================================
    echo  DNS 设置完成！
    echo  主 DNS: 114.114.114.114（114DNS）
    echo  备 DNS: 223.5.5.5（阿里DNS）
    echo ====================================
) else (
    echo 未找到网络适配器，请手动设置。
)
echo.
pause
