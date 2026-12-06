# Gateway API

The gateway speaks JSON-RPC 2.0 over WebSocket. Each request has an `id`, `method` and
`params`; the response echoes the `id`.

## Methods

| Method | Parameters | Result |
| --- | --- | --- |
| `system.info` | none | gateway version and ROS state |
| `ros.start` / `ros.stop` | none | ROS adapter state |
| `ros.graph.snapshot` | none | nodes, topics, services, actions |
| `ros.topic.echo` | `topic`, `type`, `duration`, `limit` | captured samples |
| `ros.topic.subscribe` | `topic`, `type`, `subscriptionId?` | subscription id |
| `ros.topic.unsubscribe` | `subscriptionId` | removal result |
| `ros.publish` | `topic`, `type`, `message` | publish result |
| `ros.service.call` | `service`, `type`, `request` | service response |
| `ros.action.send` | `action`, `type`, `goal` | action result |
| `graph.validate` | `graph`, `kind` | `{valid, errors}` |
| `graph.save` | `graph`, `kind` | saved graph path |
| `graph.generate` | `graph`, `workspace` | generated package metadata |
| `build.colcon` | `workspace`, `packagesSelect?` | managed process |
| `process.start` / `process.stop` | command or process id | process state |
| `sim.load` / `sim.control` / `sim.state` | scene or action | simulation state |
| `train.start` / `train.stop` / `train.status` | config or run id | training state |
| `ai.chat` | provider, model, messages, context | model response |
| `models.scan` | sourceRoots?, copyAssets | catalog scan summary |
| `models.list` | query, filters, limit | model summaries and facets |
| `models.get` | modelId | full model record |
| `models.preview` | modelId, entrypoint?, xacroArgs? | expanded URDF and asset map |
| `models.validate` | modelId, xacroArgs? | XML, mesh, joint and MuJoCo report |
| `models.import.ros` | modelId, workspace? | imported package and build command |
| `models.import.sim` | modelId, xacroArgs? | cached URDF and simulation state |
| `models.import.training` | modelId | training environment configuration |
| `models.import.node` | modelId, workspace? | generated robot_state launch |
| `models.export` | modelId | ZIP asset package |
| `models.submodules.sync` | sourceRoot? | Git submodule synchronization result |
| `safety.estop` | none | simulation and ROS stop results |

## Events

The server sends `{"jsonrpc":"2.0","method":"event","params":{"type":...,"data":...}}`
notifications for `topic.sample`, `process.log`, `process.exit`, `train.metric`,
`train.state`, `train.checkpoint`, `safety.estop` and `gateway.log`.
