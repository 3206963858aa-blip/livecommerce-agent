@echo off
chcp 65001 >nul
title 直播带货运营Agent - 系统启动中...

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║     🎬  直 播 带 货 运 营 Agent  系 统              ║
echo ║     Live Commerce Multi-Agent System                 ║
echo ╚══════════════════════════════════════════════════════╝
echo.

cd /d "%~dp0"

:: Check venv
if not exist ".venv\Scripts\python.exe" (
    echo ❌ 虚拟环境未找到，请先运行: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo 📦 初始化数据库...
.venv\Scripts\python -m backend.database
echo.

echo 🚀 启动后端 API (端口 8001)...
start "直播电商-后端API" .venv\Scripts\python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload

echo 🎬 启动运营系统前端 (端口 8501)...
start "直播运营系统-8501" .venv\Scripts\streamlit run frontend/app.py --server.port 8501 --server.headless true

echo 🎙️ 启动主播操作台 (端口 8502)...
start "主播操作台-8502" .venv\Scripts\streamlit run streamer_console.py --server.port 8502 --server.headless true

echo 📊 启动产品经理后台 (端口 8503)...
start "产品经理后台-8503" .venv\Scripts\streamlit run pm_admin.py --server.port 8503 --server.headless true

echo.
echo ⏳ 等待服务启动...
timeout /t 8 /nobreak >nul

echo.
echo 🌐 打开浏览器面板...
start http://localhost:8501
timeout /t 1 /nobreak >nul
start http://localhost:8502
timeout /t 1 /nobreak >nul
start http://localhost:8503

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║  ✅ 系统启动完成！                                 ║
echo ╠══════════════════════════════════════════════════════╣
echo ║  🎬 运营系统    http://localhost:8501              ║
echo ║  🎙️ 主播操作台  http://localhost:8502              ║
echo ║  📊 管理后台    http://localhost:8503              ║
echo ║  🚀 后端 API    http://localhost:8001              ║
echo ╠══════════════════════════════════════════════════════╣
echo ║  👤 测试账号: admin / admin123                     ║
echo ║  📋 关闭此窗口不会影响运行中的服务               ║
echo ╚══════════════════════════════════════════════════════╝
echo.
echo 按任意键关闭此窗口（服务继续运行）...
pause >nul
