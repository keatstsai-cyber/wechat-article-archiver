@echo off
chcp 65001 >nul
echo ====================================
echo  还原 DNS 为自动获取
echo ====================================
echo.
netsh interface ip show config | findstr /i "以太网 WiFi 无线" >nul
if %errorlevel% equ 0 (
    for /f "tokens=1 delims=:" %%a in ('netsh interface ip show config ^| findstr /i "以太网 WiFi 无线"') do (
        set "adapter=%%a"
    )
    echo 找到网络适配器: %adapter%
    netsh interface ip set dns "%adapter%" dhcp
    echo.
    ipconfig /flushdns
    echo.
    echo  已还原为自动获取 DNS
) else (
    echo 未找到网络适配器，请手动设置。
)
echo.
pause
