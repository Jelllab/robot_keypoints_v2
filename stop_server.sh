#!/bin/bash

# Go2 Animation Platform - 停止脚本

echo "🛑 正在停止 Go2 Animation Platform..."

pkill -f "python -m server.app" 2>/dev/null
pkill -f "go2_ik_animator" 2>/dev/null
pkill -f ngrok 2>/dev/null

sleep 1

echo "✅ 服务已停止"

