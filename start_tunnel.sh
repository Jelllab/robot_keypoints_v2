#!/bin/bash

# Go2 Animation Platform - 内网穿透启动脚本
# 使用 ngrok 将服务暴露到公网

echo "=========================================="
echo "🌐 Go2 Animation - 内网穿透"
echo "=========================================="

# 检查 ngrok
NGROK_PATH="$HOME/bin/ngrok"
if [ ! -f "$NGROK_PATH" ]; then
    echo "❌ ngrok 未找到，请先安装"
    exit 1
fi

# 检查是否已配置 authtoken
if ! $NGROK_PATH config check 2>/dev/null | grep -qi "valid"; then
    echo ""
    echo "⚠️  首次使用需要配置 ngrok authtoken"
    echo ""
    echo "步骤："
    echo "1. 访问 https://dashboard.ngrok.com/signup 注册账号（免费）"
    echo "2. 登录后访问 https://dashboard.ngrok.com/get-started/your-authtoken"
    echo "3. 复制您的 authtoken"
    echo "4. 运行: $NGROK_PATH config add-authtoken <your-token>"
    echo ""
    echo "配置完成后重新运行此脚本"
    exit 1
fi

echo ""
echo "🚀 启动 ngrok 隧道..."
echo ""
echo "将创建两个隧道："
echo "  - 8081 (Web 登录页)"
echo "  - 8080 (3D 编辑器)"
echo ""
echo "💡 启动后请查看终端输出的公网地址"
echo "=========================================="
echo ""

# 创建 ngrok 配置文件（同时暴露两个端口）
cat > /tmp/ngrok.yml << EOF
version: 2
tunnels:
  web:
    addr: 8081
    proto: http
  editor:
    addr: 8080
    proto: http
EOF

# 启动 ngrok
$NGROK_PATH start --config /tmp/ngrok.yml --all

