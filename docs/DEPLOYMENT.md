# Go2 Animation Platform 部署指南

本文档介绍如何将 Go2 Animation Platform 部署到您的服务器（如 4090 主机），使其可以从外网访问。

## 目录

1. [系统要求](#系统要求)
2. [快速部署](#快速部署)
3. [配置说明](#配置说明)
4. [外网访问设置](#外网访问设置)
5. [后台运行](#后台运行)
6. [安全建议](#安全建议)
7. [常见问题](#常见问题)

---

## 系统要求

- **操作系统**: Linux (推荐 Ubuntu 20.04+) 或 Windows 10/11
- **Python**: 3.10+
- **GPU**: NVIDIA GPU (可选，用于 JAX 加速)
- **内存**: 8GB+ RAM
- **网络**: 需要开放端口 8080 和 8081

---

## 快速部署

### 1. 克隆项目

```bash
git clone https://github.com/Jelllab/go2_pyroki_keyframe.git
cd go2_pyroki_keyframe
```

### 2. 创建 Conda 环境

```bash
conda create -n go2_pyroki python=3.10 -y
conda activate go2_pyroki
```

### 3. 安装依赖

```bash
# 安装 pyroki
pip install git+https://github.com/chungmin99/pyroki.git

# 安装其他依赖
pip install -r requirements.txt

# 安装 Flask（服务器需要）
pip install flask
```

### 4. 启动服务器

**Linux/Mac:**
```bash
chmod +x start_server.sh
./start_server.sh
```

**Windows:**
```cmd
start_server.bat
```

**或直接使用 Python:**
```bash
conda activate go2_pyroki
python -m server.app
```

### 5. 访问平台

- **用户登录页**: `http://YOUR_IP:8081`
- **3D 编辑器**: `http://YOUR_IP:8080`
- **管理后台**: `http://YOUR_IP:8081/admin`

---

## 配置说明

### 密码设置

默认密码可通过环境变量修改：

```bash
# 用户访问密码（默认: go2animation2024）
export GO2_ACCESS_PASSWORD="your-custom-password"

# 管理员密码（默认: admin2024）
export GO2_ADMIN_PASSWORD="your-admin-password"

# 会话密钥（生产环境建议修改）
export GO2_SESSION_SECRET="your-random-secret-key"
```

### 端口设置

编辑 `server/config.py`:

```python
VISER_PORT = 8080  # 3D 编辑器端口
API_PORT = 8081    # Web 接口端口
```

### 数据存储

动画文件保存在: `data/go2_animations/`

目录结构:
```
data/go2_animations/
├── 用户名1/
│   ├── 2024-12-08_15-30_动画名1.json
│   └── 2024-12-08_16-10_动画名2.json
└── 用户名2/
    └── ...
```

---

## 外网访问设置

### 方案 A: 公网 IP + 路由器端口转发

如果您有公网 IP：

1. 登录路由器管理界面
2. 设置端口转发规则：
   - 外部端口 8080 → 内网 IP:8080
   - 外部端口 8081 → 内网 IP:8081
3. 使用公网 IP 访问

### 方案 B: 内网穿透（推荐）

#### 使用 frp

1. 下载 frp: https://github.com/fatedier/frp/releases

2. 服务端配置 (`frps.toml`):
```toml
bindPort = 7000
```

3. 客户端配置 (`frpc.toml`):
```toml
serverAddr = "你的服务器IP"
serverPort = 7000

[[proxies]]
name = "go2-web"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8081
remotePort = 8081

[[proxies]]
name = "go2-editor"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8080
remotePort = 8080
```

4. 启动:
```bash
# 服务端
./frps -c frps.toml

# 客户端
./frpc -c frpc.toml
```

#### 使用 ngrok

```bash
# 安装 ngrok
# https://ngrok.com/download

# 启动隧道
ngrok http 8081
ngrok http 8080
```

#### 使用 Cloudflare Tunnel

```bash
# 安装 cloudflared
# https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/

cloudflared tunnel --url http://localhost:8081
```

---

## 后台运行

### Linux: 使用 tmux

```bash
# 安装 tmux
sudo apt install tmux

# 创建新会话
tmux new -s go2server

# 在 tmux 中启动服务器
./start_server.sh

# 按 Ctrl+B 然后按 D 分离会话

# 重新连接会话
tmux attach -t go2server
```

### Linux: 使用 screen

```bash
# 创建新会话
screen -S go2server

# 启动服务器
./start_server.sh

# 按 Ctrl+A 然后按 D 分离会话

# 重新连接
screen -r go2server
```

### Linux: 使用 systemd（生产环境推荐）

创建服务文件 `/etc/systemd/system/go2-animation.service`:

```ini
[Unit]
Description=Go2 Animation Platform
After=network.target

[Service]
Type=simple
User=your-username
WorkingDirectory=/path/to/go2_pyroki_keyframe
Environment="PATH=/home/your-username/miniconda3/envs/go2_pyroki/bin"
ExecStart=/home/your-username/miniconda3/envs/go2_pyroki/bin/python -m server.app
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启用服务:
```bash
sudo systemctl daemon-reload
sudo systemctl enable go2-animation
sudo systemctl start go2-animation

# 查看状态
sudo systemctl status go2-animation

# 查看日志
journalctl -u go2-animation -f
```

### Windows: 使用任务计划程序

1. 打开"任务计划程序"
2. 创建基本任务
3. 设置触发器为"计算机启动时"
4. 操作选择"启动程序"
5. 程序路径指向 `start_server.bat`

---

## 安全建议

### 1. 修改默认密码

```bash
export GO2_ACCESS_PASSWORD="your-strong-password"
export GO2_ADMIN_PASSWORD="your-admin-strong-password"
```

### 2. 使用 HTTPS

建议在生产环境使用 Nginx 反向代理并配置 SSL：

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location / {
        proxy_pass http://127.0.0.1:8081;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
    
    location /editor {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

### 3. 防火墙设置

只开放必要端口：

```bash
# Ubuntu/Debian
sudo ufw allow 8080/tcp
sudo ufw allow 8081/tcp
sudo ufw enable
```

### 4. 定期备份

```bash
# 备份动画数据
cp -r data/go2_animations /backup/go2_animations_$(date +%Y%m%d)
```

---

## 常见问题

### Q: 无法访问服务器？

1. 检查服务是否正在运行
2. 检查防火墙是否开放端口
3. 检查路由器端口转发设置
4. 尝试本地访问 `localhost:8081`

### Q: 上传失败？

1. 检查动画是否有关键帧
2. 检查网络连接
3. 查看服务器日志: `server/server.log`

### Q: 多用户同时使用会卡顿？

1. 检查服务器 CPU/内存使用率
2. 考虑限制同时在线用户数
3. 优化 IK 求解频率

### Q: 如何查看服务器日志？

```bash
tail -f server/server.log
```

---

## 支持

如有问题，请提交 Issue: https://github.com/Jelllab/go2_pyroki_keyframe/issues

