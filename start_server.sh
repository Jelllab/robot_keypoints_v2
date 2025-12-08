#!/bin/bash

# Go2 Animation Platform - 启动脚本
# 用法: ./start_server.sh

echo "=========================================="
echo "🤖 Go2 Animation Online Platform"
echo "=========================================="

# 检查 conda 环境
if ! command -v conda &> /dev/null; then
    echo "❌ Error: conda not found. Please install Miniconda or Anaconda."
    exit 1
fi

# 激活 conda 环境
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate go2_pyroki

if [ $? -ne 0 ]; then
    echo "❌ Error: Failed to activate go2_pyroki environment."
    echo "Please create it first: conda create -n go2_pyroki python=3.10"
    exit 1
fi

echo "✅ Conda environment activated: go2_pyroki"

# 切换到项目目录
cd "$(dirname "$0")"

# 设置环境变量（可选，用于自定义密码）
# export GO2_ACCESS_PASSWORD="your-custom-password"
# export GO2_ADMIN_PASSWORD="your-admin-password"

# 安装依赖（如果需要）
if ! python -c "import flask" &> /dev/null; then
    echo "📦 Installing Flask..."
    pip install flask
fi

# 启动服务器
echo ""
echo "🚀 Starting server..."
echo ""
echo "📍 Web Interface:  http://0.0.0.0:8081"
echo "📍 3D Editor:      http://0.0.0.0:8080"
echo "📍 Admin Panel:    http://0.0.0.0:8081/admin"
echo ""
echo "💡 Press Ctrl+C to stop the server"
echo "=========================================="
echo ""

python -m server.app

