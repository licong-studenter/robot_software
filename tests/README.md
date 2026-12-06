# Smoke tests

Start the gateway first:

```powershell
powershell -ExecutionPolicy Bypass -File ..\scripts\start-gateway.ps1
```

Then run from this folder:

| Test | What it proves |
| --- | --- |
| `smoke_gateway.py` | gateway RPC, ROS graph snapshot, MuJoCo load and training dry-run |
| `smoke_ros.py` | `/chatter` subscription, package generation, colcon build |
| `smoke_generated_node.py` | generated ROS package starts and publishes `/smoke_chatter` |
| `smoke_service.py` | real ROS 2 service call |
| `smoke_action.py` | real ROS 2 action goal/result |
| `smoke_sim.py` | `/joint_states` + `/clock` publication and emergency stop |
| `smoke_train.py` | real 10,000-step PPO training and checkpoints |
| `smoke_ai.py` | OpenAI-compatible AI proxy |
| `smoke_mcp.py` | MCP initialize, `graph_get`, `ros_topic_list` |
| `smoke_models.py` | model scan, Xacro variants, `check_urdf` and MuJoCo compilation |
| `smoke_models_rpc.py` | model RPC, 3D preview payload and preview asset HTTP server |
| `smoke_model_imports.py` | ROS import, robot_state launch, simulation cache, training config and ZIP export |

Python 3.12 is used for test clients; the gateway itself runs in the ROS Python
3.14 environment under `C:\dev\rolling`.
