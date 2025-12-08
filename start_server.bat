@echo off
REM Go2 Animation Platform - Windows 启动脚本
REM 用法: 双击运行或在命令行执行 start_server.bat

echo ==========================================
echo Go2 Animation Online Platform
echo ==========================================

REM 激活 conda 环境
call conda activate go2_pyroki
if errorlevel 1 (
    echo Error: Failed to activate go2_pyroki environment.
    echo Please create it first: conda create -n go2_pyroki python=3.10
    pause
    exit /b 1
)

echo Conda environment activated: go2_pyroki

REM 切换到项目目录
cd /d "%~dp0"

REM 安装 Flask（如果需要）
python -c "import flask" 2>nul
if errorlevel 1 (
    echo Installing Flask...
    pip install flask
)

echo.
echo Starting server...
echo.
echo Web Interface:  http://0.0.0.0:8081
echo 3D Editor:      http://0.0.0.0:8080
echo Admin Panel:    http://0.0.0.0:8081/admin
echo.
echo Press Ctrl+C to stop the server
echo ==========================================
echo.

python -m server.app

pause

