# Architecture

## Runtime topology

```text
VS Code / RobotStudio webview
  ├─ React graph editor (React Flow + zustand)
  ├─ AI chat panel / VS Code chat + chatWindow + inlineChat
  └─ WebSocket JSON-RPC (127.0.0.1:8765)
        ├─ Gateway (ROS 3.14 environment)
        │    ├─ rclpy graph / topic / service / action adapter
        │    ├─ MuJoCo simulation host
        │    ├─ code generator + process manager
        │    ├─ training-run supervisor
        │    └─ model catalog + preview asset server
        └─ Training runtime (Python 3.12 venv)
             ├─ PPO / SAC (Stable-Baselines3)
             ├─ BC (PyTorch)
             └─ MuJoCo Gymnasium environment
```

The browser and VS Code never load `rclpy` directly. The gateway owns all ROS
handles, which keeps the UI responsive and lets one process manage the ROS executor
and simulation loop.

The model library stores its SQLite catalog and content-addressed assets in
`C:\dev\robotstudio_library`. Xacro expansion uses a generated ament overlay,
MuJoCo simulation uses a relative-path asset cache, and preview files are served
over loopback port `8766`.

## Graph contract

`schemas/robot-graph.schema.json` is the source of truth. The same document is used
by the editor, validation endpoint, package generator and AI patch proposal. A node
has an id, a ROS node type, a label, parameters and optional ports. An edge has a
kind: `topic`, `service`, `action` or `data`.

Generated ROS packages are one-way output. The graph remains authoritative; users
who need handwritten code can export the generated Python and take ownership of it.

## Safety

- The gateway listens on loopback only.
- The extension and webview expose a persistent emergency-stop action.
- `safety.estop` pauses MuJoCo, clears actuator controls, and publishes zero Twist
  to `/cmd_vel`, `/cmd_vel_nav` and `/cmd_vel_smoothed` when ROS is active.
- AI-generated graph patches are validated but never applied without an explicit UI
  confirmation.
