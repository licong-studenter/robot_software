# RobotStudio

**面向 ROS 2 与 MuJoCo 的机器人通用软件工作台**

[![Platform](https://img.shields.io/badge/platform-Windows%2011%20x64-0071E3)](https://github.com/licong-studenter/robot_software)
[![ROS 2](https://img.shields.io/badge/ROS%202-Rolling-22314E)](https://docs.ros.org/en/rolling/)
[![Electron](https://img.shields.io/badge/Electron-React-47848F)](https://www.electronjs.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

RobotStudio 将 ROS 2 项目管理、图形化节点编程、代码生成、MuJoCo 仿真、强化学习训练、
机器人模型库、AI 编程和命令执行集中到一个 Windows 桌面应用中。

仓库地址：<https://github.com/licong-studenter/robot_software>

![RobotStudio 命令工作区](docs/final-0.7.1.png)

![RobotStudio MuJoCo 实时仿真](docs/final-0.7.1-mujoco.png)

## 主要功能

### 三栏机器人开发工作台

- 左侧：ROS 2 项目文件树、机器人模型库、扩展中心和环境检测。
- 中间：ROS 2 编程、图形化节点、Python/C++ 代码、仿真、训练和命令任务。
- 右侧：可读取当前项目与 ROS 图上下文的 AI 对话。
- 浅色玻璃质感界面、无边框窗口、可调整侧栏和 1180×720 最小窗口适配。

### ROS 2 项目创建

- 四步创建向导：模板 → 位置 → 信息 → 创建。
- 完整项目自动生成三个官方 ROS 2 包：
  - `<name>_description`：`ament_cmake`、URDF/Xacro、meshes、config。
  - `<name>_bringup`：`ament_cmake`、launch、RViz、SDF world。
  - `<name>_application`：`ament_python` 或 `ament_cmake` 应用包。
- 支持只创建基础目录：`src`、`build`、`install`、`log`、`urdf`、`config`、
  `launch`、`worlds`、`meshes`、`scripts`。
- 创建后自动打开项目并执行 `colcon build --symlink-install`。

### 图形化 ROS 编程与代码同步

- React Flow 节点编辑器支持 Publisher、Subscriber、Timer、Service、Action、
  Parameter 和 Python Function 节点。
- ROS 图和训练图按项目独立保存到 `.robotstudio/ros-graph.json` 和
  `.robotstudio/train-graph.json`。
- 图修改自动保存；图代码显式生成到当前项目的 application 包。
- Python/C++ Monaco 编辑器支持修改、保存和“代码→图”回写。
- 代码回写会保留匹配节点的位置，避免整张图重新布局。
- 启动时不自动加载示例节点或示例代码。

### MuJoCo 仿真

- 从模型库导入 URDF/Xacro/SDF 机器人并转换为 MuJoCo MJCF 缓存。
- 为没有 actuator 的 URDF 可动关节自动生成 motor actuator。
- 内置仿真页显示 MuJoCo 实时 JPEG 渲染帧。
- 根据 MJCF 动态生成关节状态和执行器控制滑杆。
- 支持播放、暂停、单步、重置、重新加载模型和外部 MuJoCo Viewer。
- 支持实时发布 `/joint_states` 和 `/clock`。

### 机器人模型库

- 扫描 URDF、Xacro、SDF、MJCF、mesh、纹理和 ROS description 包。
- 管理式资产库使用 SHA256 内容寻址和硬链接去重。
- 支持真实网格 3D 预览、Xacro 变体、关节控制、结构、依赖、许可和校验信息。
- 支持 ROS 导入、MuJoCo 导入、训练环境导入和 `robot_state_publisher` launch 生成。
- 缺少子模块或网格时会显示明确状态，而不是静默忽略。

### ROS 2 / MuJoCo 命令工作区

中央“命令”页按 **运行 / 诊断 / 新建** 分区：

- 运行：colcon build、ros2 launch、ros2 run、topic echo/hz、service call、
  MuJoCo 控制和外部 Viewer。
- 诊断：node/topic/service/action/interface/package/parameter 列表、
  `ros2 doctor`、daemon status 和 MuJoCo 版本检查。
- 新建：ROS package、Python/C++ 节点骨架、launch、MJCF 场景和命令任务。
- 所有命令均来自后端受控目录，以参数数组执行，不开放任意 shell 注入。
- 长期任务支持实时日志、停止、重启和清空日志；关闭软件时自动终止子进程。

### 训练与 AI

- 图形化配置 PPO、SAC、BC、MuJoCo Gym 环境和训练流程。
- 支持 dry-run 验证、实时指标、检查点和策略导出。
- AI 面板兼容 OpenAI API 和本地 Ollama，可读取当前项目、ROS 图和模型上下文。
- 提供 VS Code 扩展、MCP Server 和 AI 图修改提案。

## 系统架构

```mermaid
flowchart LR
    UI[Electron + React UI]
    GW[Local JSON-RPC Gateway]
    ROS[ROS 2 Rolling / rclpy]
    SIM[MuJoCo Simulation]
    LIB[Robot Model Library]
    TRAIN[Training Runtime]
    AI[OpenAI-compatible AI / Ollama]

    UI -->|WebSocket RPC| GW
    GW --> ROS
    GW --> SIM
    GW --> LIB
    GW --> TRAIN
    GW --> AI
    UI -->|HTTP assets| LIB
```

网关只监听 `127.0.0.1`，默认使用 WebSocket 端口 `8765`，模型预览资源使用端口
`8766`。

## 环境要求

推荐环境：

- Windows 11 x64
- Node.js 24+
- pnpm 10+
- Python 3.12（训练运行时）
- ROS 2 Rolling 或兼容发行版
- 可选：Visual Studio 2022 Build Tools（C++ ROS 包）
- 可选：NVIDIA GPU 和 CUDA PyTorch

默认 ROS 路径为 `C:\dev\rolling`。如果安装在其他位置，可设置：

```powershell
$env:ROBOTSTUDIO_ROS_ROOT = "D:\ros2\rolling"
```

默认数据目录：

- ROS 工作区：`C:\dev\robotstudio_workspaces`
- 训练输出：`C:\dev\robotstudio_runs`
- 开发模式模型库：`C:\dev\robotstudio_library`
- 安装版模型库：`%APPDATA%\robotstudio-desktop\library`

建议 ROS 工作区使用 ASCII 路径，以减少 Windows 下 colcon 和 CMake 的路径兼容问题。

## 从源码运行

### 1. 克隆仓库

```powershell
git clone https://github.com/licong-studenter/robot_software.git
cd robot_software
```

### 2. 安装前端依赖

```powershell
corepack enable
pnpm --dir frontend install
pnpm --dir extension install
pnpm --dir desktop install
```

### 3. 启动网关和前端

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-gateway.ps1
pnpm --dir frontend dev
```

浏览器访问 <http://127.0.0.1:5173>。

### 4. 启动 Electron 桌面版

```powershell
pnpm --dir frontend build
pnpm --dir desktop start
```

### 5. 安装训练运行时

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-runtime.ps1
```

仅使用 CPU PyTorch：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-runtime.ps1 -CpuOnly
```

## 首次使用

1. 打开左侧“环境”，确认 ROS 2、Python、rclpy、MuJoCo 和构建工具状态。
2. 进入“项目”，选择“新建 ROS 项目”。
3. 选择完整机器人项目或基础目录模板。
4. 创建后在图编辑器中添加节点。
5. 点击“生成到项目”，代码会写入当前 application 包。
6. 切换到“仿真”或“模型库”，导入机器人和 MuJoCo 场景。
7. 使用“命令”页运行 ROS launch、节点、诊断和 MuJoCo Viewer。

## 构建 Windows 安装程序

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
```

构建产物位于：

```text
desktop\release\RobotStudio-Setup-<version>.exe
```

安装程序为 Windows 11 x64 NSIS 包，创建桌面和开始菜单快捷方式，并在卸载时保留
模型库和用户数据。`desktop\release` 不提交到 Git 仓库。

当前构建未进行代码签名，Windows SmartScreen 可能要求确认。

## 测试

```powershell
pnpm --dir frontend typecheck
pnpm --dir frontend test
& "C:\dev\rolling\.pixi\envs\default\python.exe" -m pytest -q
```

已覆盖的内容包括：

- 前端类型检查、生产构建和 Vitest。
- ROS 项目创建、纯资源包构建预处理、图保存与恢复。
- Python/C++ 图代码生成和 ROS 类型归一化。
- 命令目录、安全参数、ROS run/launch、MuJoCo Viewer 和进程生命周期。
- MuJoCo 状态、执行器、JPEG 渲染帧和动态控制。
- URDF/Xacro 展开、`check_urdf`、模型导入和 ROS package 构建。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `frontend/` | React + React Flow + Monaco 工作台 |
| `gateway/` | ROS 2、MuJoCo、模型库、命令和 RPC 网关 |
| `runtime/` | PPO/SAC/BC 训练运行时 |
| `mcp/` | RobotStudio MCP Server |
| `extension/` | VS Code 扩展 |
| `desktop/` | Electron 桌面壳和 NSIS 打包配置 |
| `schemas/` | ROS 图和训练图 JSON Schema |
| `scripts/` | 启动、构建、安装和运行环境脚本 |
| `docs/` | 架构、API 和界面截图 |

## 当前限制

- 首期主要面向 Windows 11 x64。
- C++ ROS 包需要安装 MSVC Build Tools；纯 description/资源包会自动使用
  `LANGUAGES NONE` 构建。
- 尚未内置完整 Code OSS 扩展宿主；第三方扩展会下载到本地，并在检测到 VS Code
  时安装到外部 VS Code。
- 外部 MuJoCo Viewer 需要可用的 OpenGL/GLFW 环境。
- 安装包当前未签名。

## 许可证

本项目使用 [MIT License](LICENSE)。
