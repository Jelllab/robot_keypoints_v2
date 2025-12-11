# Go2 PyRoki Keyframe Animation System

<div align="center">

**基于 PyRoki IK 的 Go2 四足机器人关键帧动画制作工具**

[English](#english) | [中文](#chinese)

</div>

---

## <a name="chinese"></a>🇨🇳 中文文档

### 📖 项目简介

这是一个基于 [PyRoki](https://github.com/kevinzakka/pyroki) 逆运动学求解器开发的 **Go2 四足机器人关键帧动画制作系统**。通过直观的 GUI 界面，用户可以手动拖动机器人位置、记录关键帧，并生成平滑的动画序列。

**核心价值**：
- 🎯 **数据集生成**：为机器人模仿学习（Imitation Learning）提供高质量的动作数据
- 🤖 **强化学习应用**：生成用于强化学习训练的参考轨迹
- 🎬 **动画原型设计**：快速验证和可视化机器人运动方案
- 🔬 **研究工具**：支持步态设计、动作优化等研究任务

### ✨ 主要特性

#### 🎮 双模式交互控制
1. **基座控制模式**
   - 拖动白色控制器移动/旋转机身
   - 足端世界坐标保持不变（作为锚点）
   - 通过 IK 自动求解关节角度，腿部自动适应
   - 适合调整机身高度、俯仰、侧倾等姿态

2. **足部 IK 控制模式**
   - 拖动彩色足部控制器（FL/FR/RL/RR）
   - 实时 IK 求解，精确控制足部位置
   - 基座固定，适合精细姿态调整

#### 🎬 完整的关键帧动画系统
- ✅ 添加/更新/删除关键帧
- ✅ 多种插值方法（Linear / Cubic / Slerp）
- ✅ 实时播放预览（支持循环和速度调整）
- ✅ Ghost 残影显示（检查动作衔接）
- ✅ JSON 格式导出（便于后续处理）

#### 🎛️ 直观的 GUI 面板
- **Timeline 控制**：播放/暂停/时间轴拖动
- **Joint Controls**：关节角度微调（12 个自由度）
- **File I/O**：保存/加载动画文件

### 🚀 快速开始

#### 1. 安装依赖

```bash
# 克隆仓库
git clone https://github.com/Jelllab/go2_pyroki_keyframe.git
cd go2_pyroki_keyframe

# 创建并激活 conda 环境（推荐）
conda create -n go2_pyroki python=3.10 -y
conda activate go2_pyroki

# 安装 pyroki（从 GitHub）
pip install git+https://github.com/chungmin99/pyroki.git

# 安装其他依赖
pip install -r requirements.txt
```

#### 2. 运行程序

**注意**：每次使用前请先激活 conda 环境：
```bash
conda activate go2_pyroki
```

##### 选项 A：完整动画编辑器（推荐）
```bash
python examples/go2_ik_animator.py
```

##### 选项 B：基础 IK 控制
```bash
python examples/go2_foot_ik.py
```

#### 3. 打开浏览器
访问 `http://localhost:8080`，开始创作你的动画！

---

### 🌐 在线平台部署（多用户协作）

如果您希望让其他人也能访问动画编辑器，可以部署在线平台版本：

#### 1. 首次配置 ngrok（内网穿透）

```bash
# 1. 访问 https://dashboard.ngrok.com/signup 注册账号（免费）
# 2. 登录后获取 authtoken: https://dashboard.ngrok.com/get-started/your-authtoken
# 3. 配置 authtoken：
~/bin/ngrok config add-authtoken <your-token>
```

#### 2. 启动服务（后台运行）

**启动服务器：**
```bash
cd /home/ubuntu/Documents/codes/go2_pyroki_keyframe
conda activate go2_pyroki
nohup python -m server.app > /tmp/server.log 2>&1 &
```

**启动隧道并获取公网地址：**
```bash
setsid ~/bin/ngrok http 8080 &>/dev/null &
sleep 5
curl -s http://localhost:4040/api/tunnels | python3 -c "import sys, json; data = json.load(sys.stdin); [print(t.get('public_url')) for t in data.get('tunnels', [])]"
```

**一键启动（复制整行）：**
```bash
cd /home/ubuntu/Documents/codes/go2_pyroki_keyframe && conda activate go2_pyroki && nohup python -m server.app > /tmp/server.log 2>&1 & sleep 3 && setsid ~/bin/ngrok http 8080 &>/dev/null & sleep 5 && curl -s http://localhost:4040/api/tunnels | python3 -c "import sys, json; data = json.load(sys.stdin); [print(t.get('public_url')) for t in data.get('tunnels', [])]"
```

#### 3. 停止服务

```bash
pkill -f "python -m server.app" && pkill -f ngrok
```

#### 4. 访问地址

启动后会显示公网地址（如 `https://felton-lamiaceous-sloane.ngrok-free.dev/`），把这个地址发给其他人即可访问。

- **本机编辑器**: `http://localhost:8080`
- **管理后台**: `http://localhost:8081/admin`（仅本机）

#### 3. 默认密码

| 类型 | 密码 | 环境变量 |
|-----|------|---------|
| 用户访问 | `go2animation2024` | `GO2_ACCESS_PASSWORD` |
| 管理员 | `admin2024` | `GO2_ADMIN_PASSWORD` |

修改密码：
```bash
export GO2_ACCESS_PASSWORD="your-password"
export GO2_ADMIN_PASSWORD="your-admin-password"
```

#### 4. 管理上传的动画

- 管理后台：`http://localhost:8081/admin`
- 动画存储目录：`data/go2_animations/`
- 按用户名分类存储

详细部署文档请参考：[部署指南](docs/DEPLOYMENT.md)

---

### 📚 使用教程

#### ⭐ 推荐工作流程

1. **设置起始和结束关键帧**（最重要！）
   - 将时间轴拖到 **位置 0**，调整姿态，点击 "Add Keyframe"
   - 将时间轴拖到 **位置 10**，调整姿态，点击 "Add Keyframe"
   - 这样定义了完整的动画循环

2. **填充中间关键帧**
   - 依次调整 **位置 1-9** 的中间姿态
   - 每个位置都添加关键帧

3. **姿态调整技巧**
   - **大幅度动作**：拖动 3D 视图中的 Gizmo 控制器
   - **精细微调**：使用 GUI Joint Controls，**点击数字 + 键盘 ↑↓ 键**

4. **预览和保存**
   - 点击 ▶ Play 播放动画
   - 开启 Loop 查看循环效果
   - 使用 Ghost 检查动作衔接
   - 保存为 JSON 文件

#### ⚠️ 重要提示
- **不建议拖动滑块**：当前版本滑块存在交互 bug，推荐使用点击数值 + 键盘调整
- **版本说明**：功能已完整且稳定，已知小问题不影响使用，保持当前版本

### 📦 输出格式

#### JSON动画文件（稀疏关键帧）

动画保存为 JSON 格式，包含完整的关键帧数据：

```json
{
  "duration": 10.0,
  "interpolation_method": "linear",
  "keyframes": [
    {
      "time": 0.0,
      "joints": {
        "FL_hip_joint": 0.0,
        "FL_thigh_joint": 0.8,
        "FL_calf_joint": -1.6,
        ...
      },
      "base_pos": [0.0, 0.0, 0.3],
      "base_wxyz": [1.0, 0.0, 0.0, 0.0]
    }
  ]
}
```

#### NPZ轨迹文件（50Hz密集采样）

**自动生成**：保存JSON时自动生成对应的NPZ轨迹文件，包含：

```python
# NPZ文件内容
{
  'time': (T,),           # 时间序列 [0.00, 0.02, 0.04, ...]
  'joint_names': (12,),   # 关节名称列表
  'q': (T, 12),          # 关节角度轨迹
  'base_pos': (T, 3),    # 基座位置轨迹 [x, y, z]
  'base_quat': (T, 4)    # 基座四元数轨迹 [w, x, y, z]
}
```

**应用场景**：
- 直接用于模仿学习训练数据
- 转换为强化学习的参考轨迹
- 导入到机器人仿真环境（Mujoco/Isaac Gym）
- 生成轨迹优化的初始猜测

### 📖 详细文档

- [Go2 IK Animator 完整使用指南](docs/GO2_IK_ANIMATOR_README.md)
- [Go2 Foot IK 技术文档](docs/GO2_IK_README.md)

### 🛠️ 技术栈

- **PyRoki**: JAX 加速的逆运动学求解器
- **Viser**: Web 端 3D 可视化和交互
- **yourdfpy**: URDF 解析和前向运动学
- **SciPy**: 插值算法（Linear/Cubic/Slerp）
- **NumPy & JAX**: 数值计算

### 📁 项目结构

```
go2_pyroki_keyframe/
├── examples/
│   ├── go2_ik_animator.py           # 本地版动画编辑器
│   ├── go2_ik_animator_online.py    # 在线版动画编辑器（多用户）
│   ├── go2_foot_ik.py               # 基础 IK 控制
│   └── pyroki_snippets/             # IK 求解辅助函数
├── server/                          # 在线平台服务器
│   ├── app.py                       # 主服务器入口
│   ├── config.py                    # 配置文件
│   ├── auth.py                      # 用户认证
│   ├── upload_handler.py            # 上传处理
│   ├── npz_generator.py             # NPZ轨迹生成器 (50Hz采样)
│   └── templates/                   # Web 页面模板
├── data/
│   └── go2_animations/              # 用户上传的动画存储
├── assets/
│   └── go2_description/             # Go2 URDF 模型和网格
├── docs/
│   ├── DEPLOYMENT.md                # 部署指南
│   └── ...                          # 其他文档
├── start_server.sh                  # 服务器启动脚本
├── start_tunnel.sh                  # 内网穿透启动脚本
├── requirements.txt                 # Python 依赖
└── README.md                        # 本文件
```

### 🤝 贡献与反馈

欢迎提交 Issue 和 Pull Request！

### 📄 许可证

MIT License

### 🙏 致谢

- [PyRoki](https://github.com/kevinzakka/pyroki) - 优秀的 IK 求解器
- [Unitree Go2](https://www.unitree.com/go2) - 机器人平台

---

## <a name="english"></a>🇬🇧 English Documentation

### 📖 Overview

A **Go2 Quadruped Robot Keyframe Animation System** built on top of [PyRoki](https://github.com/kevinzakka/pyroki) inverse kinematics solver. Create smooth robot animations through an intuitive GUI by manually dragging robot positions and recording keyframes.

**Key Applications**:
- 🎯 **Dataset Generation**: High-quality motion data for robot imitation learning
- 🤖 **Reinforcement Learning**: Reference trajectories for RL training
- 🎬 **Animation Prototyping**: Rapid visualization of robot motion plans
- 🔬 **Research Tool**: Gait design, motion optimization, and more

### ✨ Key Features

#### 🎮 Dual-Mode Interactive Control
1. **Base Control Mode**
   - Drag white gizmo to move/rotate robot body
   - Foot world positions stay fixed (as anchor points)
   - IK automatically solves joint angles, legs adapt accordingly
   - Ideal for adjusting body height, pitch, roll, etc.

2. **Foot IK Control Mode**
   - Drag colored foot controllers (FL/FR/RL/RR)
   - Real-time IK solving for precise foot placement
   - Fixed base, perfect for fine pose adjustments

#### 🎬 Complete Keyframe Animation System
- ✅ Add/Update/Delete keyframes
- ✅ Multiple interpolation methods (Linear / Cubic / Slerp)
- ✅ Real-time playback preview (loop & speed control)
- ✅ Ghost visualization (check motion continuity)
- ✅ JSON export (easy post-processing)
- ✅ **Automatic NPZ trajectory generation** (50Hz sampling for training/simulation)

#### 🎛️ Intuitive GUI Panel
- **Timeline Control**: Play/Pause/Scrub timeline
- **Joint Controls**: Fine-tune 12 DOF joint angles
- **File I/O**: Save/Load animation files

### 🚀 Quick Start

#### 1. Installation

```bash
# Clone repository
git clone https://github.com/Jelllab/go2_pyroki_keyframe.git
cd go2_pyroki_keyframe

# Create and activate conda environment (recommended)
conda create -n go2_pyroki python=3.10 -y
conda activate go2_pyroki

# Install pyroki (from GitHub)
pip install git+https://github.com/chungmin99/pyroki.git

# Install other dependencies
pip install -r requirements.txt
```

#### 2. Run the Program

**Note**: Always activate the conda environment before use:
```bash
conda activate go2_pyroki
```

##### Option A: Full Animation Editor (Recommended)
```bash
python examples/go2_ik_animator.py
```

##### Option B: Basic IK Control
```bash
python examples/go2_foot_ik.py
```

#### 3. Open Browser
Visit `http://localhost:8080` and start creating animations!

---

### 🌐 Online Platform Deployment (Multi-user Collaboration)

To let others access the animation editor, deploy the online platform version:

#### 1. First-time ngrok Setup (Tunneling)

```bash
# 1. Register at https://dashboard.ngrok.com/signup (free)
# 2. Get authtoken: https://dashboard.ngrok.com/get-started/your-authtoken
# 3. Configure authtoken:
~/bin/ngrok config add-authtoken <your-token>
```

#### 2. Start Services (Background)

**Start Server:**
```bash
cd /home/ubuntu/Documents/codes/go2_pyroki_keyframe
conda activate go2_pyroki
nohup python -m server.app > /tmp/server.log 2>&1 &
```

**Start Tunnel and Get Public URL:**
```bash
setsid ~/bin/ngrok http 8080 &>/dev/null &
sleep 5
curl -s http://localhost:4040/api/tunnels | python3 -c "import sys, json; data = json.load(sys.stdin); [print(t.get('public_url')) for t in data.get('tunnels', [])]"
```

**One-liner (copy entire line):**
```bash
cd /home/ubuntu/Documents/codes/go2_pyroki_keyframe && conda activate go2_pyroki && nohup python -m server.app > /tmp/server.log 2>&1 & sleep 3 && setsid ~/bin/ngrok http 8080 &>/dev/null & sleep 5 && curl -s http://localhost:4040/api/tunnels | python3 -c "import sys, json; data = json.load(sys.stdin); [print(t.get('public_url')) for t in data.get('tunnels', [])]"
```

#### 3. Stop Services

```bash
pkill -f "python -m server.app" && pkill -f ngrok
```

#### 4. Access URLs

After starting, you'll get a public URL (e.g., `https://xxx.ngrok-free.app`) to share with others.

- **Local Editor**: `http://localhost:8080`
- **Admin Panel**: `http://localhost:8081/admin` (local only)

#### 3. Default Passwords

| Type | Password | Environment Variable |
|-----|----------|---------------------|
| User Access | `go2animation2024` | `GO2_ACCESS_PASSWORD` |
| Admin | `admin2024` | `GO2_ADMIN_PASSWORD` |

#### 4. Manage Uploaded Animations

- Admin panel: `http://localhost:8081/admin`
- Storage directory: `data/go2_animations/`
- Organized by username
- **Automatic NPZ generation**: Each uploaded JSON animation automatically generates a corresponding 50Hz NPZ trajectory file for training/simulation

See [Deployment Guide](docs/DEPLOYMENT.md) for details.

---

### 📚 Usage Guide

#### ⭐ Recommended Workflow

1. **Set Start & End Keyframes** (Most Important!)
   - Drag timeline to **Position 0**, adjust pose, click "Add Keyframe"
   - Drag timeline to **Position 10**, adjust pose, click "Add Keyframe"
   - This defines a complete animation loop

2. **Fill Middle Keyframes**
   - Adjust poses at **Positions 1-9**
   - Add keyframe at each position

3. **Pose Adjustment Tips**
   - **Large Motions**: Drag 3D Gizmo controllers in viewport
   - **Fine Tuning**: Use GUI Joint Controls, **Click value + Keyboard ↑↓**

4. **Preview & Save**
   - Click ▶ Play to preview animation
   - Enable Loop to check cycle
   - Use Ghost to verify continuity
   - Save as JSON file

#### ⚠️ Known Issues
- **Avoid slider dragging**: Current version has slider interaction bugs. Use click + keyboard instead.
- **Version Note**: Functionality is complete and stable. Known minor issues don't affect usage.

### 📦 Output Format

Animations are saved in JSON format with complete keyframe data:

```json
{
  "duration": 10.0,
  "interpolation_method": "linear",
  "keyframes": [
    {
      "time": 0.0,
      "joints": { "FL_hip_joint": 0.0, ... },
      "base_pos": [0.0, 0.0, 0.3],
      "base_wxyz": [1.0, 0.0, 0.0, 0.0]
    }
  ]
}
```

**Use Cases**:
- Direct training data for imitation learning
- Reference trajectories for RL
- Import to robot simulators (Mujoco/Isaac Gym)
- Initial guess for trajectory optimization

### 📖 Documentation

- [Go2 IK Animator Full Guide](docs/GO2_IK_ANIMATOR_README.md) (Chinese)
- [Go2 Foot IK Technical Doc](docs/GO2_IK_README.md) (Chinese)

### 🛠️ Tech Stack

- **PyRoki**: JAX-accelerated inverse kinematics
- **Viser**: Web-based 3D visualization and interaction
- **yourdfpy**: URDF parsing and forward kinematics
- **SciPy**: Interpolation algorithms
- **NumPy & JAX**: Numerical computing

### 🤝 Contributing

Issues and Pull Requests are welcome!

### 📄 License

MIT License

### 🙏 Acknowledgments

- [PyRoki](https://github.com/kevinzakka/pyroki) - Excellent IK solver
- [Unitree Go2](https://www.unitree.com/go2) - Robot platform

---

**Version**: 2.0.0 | **Date**: 2025-12-08

**v2.0.0 更新**：
- ✨ 新增在线平台支持（多用户协作）
- ✨ 新增动画上传功能
- ✨ 新增管理后台
- ✨ 新增内网穿透支持
- ✨ **新增NPZ轨迹自动生成**：保存JSON动画时自动生成50Hz采样的NPZ轨迹文件
- 🔧 基座控制模式改进：移动机身时足端保持固定

