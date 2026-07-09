@echo off
chcp 65001 >nul
title 直播带货运营Agent - 关闭所有服务

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║           🛑  关闭直播带货系统所有服务              ║
echo ╚══════════════════════════════════════════════════════╝
echo.

:: Kill backend
echo 🛑 关闭后端 API (8001)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8001" ^| findstr "LISTENING" 2^>nul') do (
    taskkill /F /PID %%a 2>nul && echo    ✅ 后端已关闭
)

:: Kill Streamlit processes
echo 🛑 关闭 Streamlit 前端...
taskkill /F /FI "WINDOWTITLE eq 直播运营系统-8501*" 2>nul
taskkill /F /FI "WINDOWTITLE eq 主播操作台-8502*" 2>nul
taskkill /F /FI "WINDOWTITLE eq 产品经理后台-8503*" 2>nul

:: Also kill any remaining python/streamlit on these ports
for %%p in (8501 8502 8503) do (
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%%p" ^| findstr "LISTENING" 2^>nul') do (
        taskkill /F /PID %%a 2>nul
    )
)

echo.
echo ✅ 所有服务已关闭
echo.
timeout /t 3 /nobreak >nul
