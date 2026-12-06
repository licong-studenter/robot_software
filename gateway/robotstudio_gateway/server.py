"""RobotStudio loopback WebSocket JSON-RPC server."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from .ai import chat
from .codegen import generate_ros_package, validate_robot_graph
from .command_manager import CommandManager
from .build_support import prepare_resource_packages
from .environment_manager import EnvironmentManager
from .extension_manager import ExtensionManager
from .model_library import ModelLibrary
from .process_manager import ProcessManager
from .project_manager import ProjectManager
from .resource_manager import ResourceManager
from .paths import resolve_workspace
from .rpc import InvalidParams, RpcDispatcher, RpcError, failure, notification, success
from .sim import SimManager
from .train_manager import TrainManager
from .workspace_manager import WorkspaceManager


class GatewayServer:
    def __init__(self, project_root: Path, token: str | None = None) -> None:
        self.project_root = project_root
        self.token = token or os.environ.get("ROBOTSTUDIO_TOKEN") or secrets.token_urlsafe(18)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.clients: set[ServerConnection] = set()
        self.rpc = RpcDispatcher()
        self.ros: Any = None
        self.processes = ProcessManager(self.emit)
        self.train = TrainManager(project_root, self.emit)
        self.sim = SimManager(self._publish_joint_state)
        self.models = ModelLibrary(project_root, self.emit)
        self.environments = EnvironmentManager(project_root)
        self.extensions = ExtensionManager(project_root)
        self.workspaces = WorkspaceManager(project_root)
        self.projects = ProjectManager(project_root, self.workspaces)
        self.commands = CommandManager(
            project_root,
            self.workspaces,
            self.projects,
            self.processes,
            self.sim,
        )
        self.resources = ResourceManager(self.projects)
        self._register_methods()

    def emit(self, kind: str, data: Any) -> None:
        if not self.loop or not self.loop.is_running():
            return
        payload = notification("event", {"type": kind, "data": data})
        for client in list(self.clients):
            try:
                asyncio.run_coroutine_threadsafe(client.send(json.dumps(payload, ensure_ascii=False)), self.loop)
            except Exception:
                pass

    def _register_methods(self) -> None:
        rpc = self.rpc
        rpc.register("system.info", self.system_info)
        rpc.register("system.methods", lambda: rpc.methods())
        rpc.register("ros.start", self.ros_start)
        rpc.register("ros.stop", self.ros_stop)
        rpc.register("ros.graph.snapshot", self.ros_snapshot)
        rpc.register("ros.interface.show", self.ros_interface_show)
        rpc.register("ros.topic.echo", self.ros_topic_echo)
        rpc.register("ros.topic.subscribe", self.ros_topic_subscribe)
        rpc.register("ros.topic.unsubscribe", self.ros_topic_unsubscribe)
        rpc.register("ros.publish", self.ros_publish)
        rpc.register("ros.service.call", self.ros_service_call)
        rpc.register("ros.action.send", self.ros_action_send)
        rpc.register("graph.validate", self.graph_validate)
        rpc.register("graph.generate", self.graph_generate)
        rpc.register("graph.generatePreview", self.graph_generate_preview)
        rpc.register("graph.writeFiles", self.graph_write_files)
        rpc.register("graph.save", self.graph_save)
        rpc.register("ai.chat", self.ai_chat)
        rpc.register("models.scan", self.models_scan)
        rpc.register("models.list", self.models_list)
        rpc.register("models.get", self.models_get)
        rpc.register("models.update", self.models_update)
        rpc.register("models.favorite", self.models_favorite)
        rpc.register("models.preview", self.models_preview)
        rpc.register("models.validate", self.models_validate)
        rpc.register("models.import.ros", self.models_import_ros)
        rpc.register("models.import.sim", self.models_import_sim)
        rpc.register("models.import.training", self.models_import_training)
        rpc.register("models.import.node", self.models_import_node)
        rpc.register("models.export", self.models_export)
        rpc.register("models.assetUrl", self.models_asset_url)
        rpc.register("models.openPath", self.models_open_path)
        rpc.register("models.submodules.sync", self.models_sync_submodules)
        rpc.register("environment.scan", self.environment_scan)
        rpc.register("environment.select", self.environment_select)
        rpc.register("environment.repairPlan", self.environment_repair_plan)
        rpc.register("environment.install", self.environment_install)
        rpc.register("extensions.list", self.extensions.list_extensions)
        rpc.register("extensions.setEnabled", self.extensions_set_enabled)
        rpc.register("extensions.installLocal", self.extensions_install_local)
        rpc.register("extensions.remove", self.extensions_remove)
        rpc.register("extensions.openMarketplace", self.extensions_open_marketplace)
        rpc.register("extensions.searchOpenVsx", self.extensions.search_open_vsx)
        rpc.register("extensions.installOpenVsx", self.extensions_install_open_vsx)
        rpc.register("workspace.open", self.workspace_open)
        rpc.register("workspace.create", self.workspace_create)
        rpc.register("workspace.current", self.workspace_current)
        rpc.register("workspace.inspect", self.workspace_inspect)
        rpc.register("workspace.tree", self.workspace_tree)
        rpc.register("workspace.graph.load", self.workspace_graph_load)
        rpc.register("workspace.graph.save", self.workspace_graph_save)
        rpc.register("workspace.listFiles", self.workspace_list_files)
        rpc.register("workspace.readFile", self.workspace_read_file)
        rpc.register("workspace.writeFile", self.workspace_write_file)
        rpc.register("node.sync.parse", self.node_sync_parse)
        rpc.register("build.colcon", self.build_colcon)
        rpc.register("process.start", self.process_start)
        rpc.register("process.stop", self.process_stop)
        rpc.register("process.logs", self.process_logs)
        rpc.register("process.list", self.processes.list)
        rpc.register("commands.catalog", self.commands.catalog)
        rpc.register("commands.context", self.commands.context)
        rpc.register("commands.start", self.commands.start)
        rpc.register("commands.stop", self.commands.stop)
        rpc.register("commands.restart", self.commands.restart)
        rpc.register("commands.clear", self.commands.clear)
        rpc.register("commands.list", self.commands.list)
        rpc.register("commands.logs", self.commands.logs)
        rpc.register("workspace.resource.createPackage", self.resource_create_package)
        rpc.register("workspace.resource.createNode", self.resource_create_node)
        rpc.register("workspace.resource.createLaunch", self.resource_create_launch)
        rpc.register("workspace.resource.createMjcf", self.resource_create_mjcf)
        rpc.register("sim.load", self.sim_load)
        rpc.register("sim.control", self.sim_control)
        rpc.register("sim.state", self.sim.state)
        rpc.register("sim.frame", self.sim.frame)
        rpc.register("sim.controls", self.sim_controls)
        rpc.register("train.start", self.train_start)
        rpc.register("train.stop", self.train_stop)
        rpc.register("train.status", self.train_status)
        rpc.register("safety.estop", self.safety_estop)

    def system_info(self) -> dict[str, Any]:
        return {
            "name": "robotstudio-gateway",
            "version": "0.1.0",
            "projectRoot": str(self.project_root),
            "rosStarted": bool(self.ros and self.ros.started),
            "pid": os.getpid(),
            "libraryRoot": str(self.models.library_root),
            "assetBaseUrl": "http://127.0.0.1:8766/asset/",
        }

    def ros_start(self) -> dict[str, Any]:
        if self.ros is None:
            from .ros_adapter import RosAdapter

            self.ros = RosAdapter(self.emit)
        self.ros.start()
        return {"started": True}

    def ros_stop(self) -> dict[str, Any]:
        if self.ros:
            self.ros.stop()
        return {"started": False}

    def _ros(self) -> Any:
        if self.ros is None:
            self.ros_start()
        return self.ros

    def ros_snapshot(self) -> dict[str, Any]:
        return self._ros().snapshot()

    def ros_interface_show(self, type: str) -> dict[str, Any]:
        return {"type": type, "definition": self._ros().interface_show(type)}

    async def ros_topic_echo(self, topic: str, type: str, duration: float = 2.0, limit: int = 20) -> dict[str, Any]:
        samples = await self._ros().echo(topic, type, duration, limit)
        return {"topic": topic, "type": type, "samples": samples}

    def ros_topic_subscribe(self, topic: str, type: str, subscriptionId: str | None = None) -> dict[str, Any]:
        ros = self._ros()
        sub_id = subscriptionId or ros.new_subscription_id()
        return ros.subscribe(sub_id, topic, type)

    def ros_topic_unsubscribe(self, subscriptionId: str) -> dict[str, Any]:
        return self._ros().unsubscribe(subscriptionId)

    def ros_publish(self, topic: str, type: str, message: dict[str, Any]) -> dict[str, Any]:
        return self._ros().publish(topic, type, message)

    async def ros_service_call(self, service: str, type: str, request: dict[str, Any]) -> dict[str, Any]:
        return await self._ros().call_service(service, type, request)

    async def ros_action_send(self, action: str, type: str, goal: dict[str, Any]) -> dict[str, Any]:
        return await self._ros().send_action(action, type, goal)

    def graph_validate(self, graph: dict[str, Any], kind: str = "robot") -> dict[str, Any]:
        if kind != "robot":
            return {"valid": True, "errors": []}
        errors = validate_robot_graph(graph)
        return {"valid": not errors, "errors": errors}

    def graph_save(self, graph: dict[str, Any], kind: str = "robot") -> dict[str, Any]:
        state_dir = self.project_root / ".robotstudio"
        state_dir.mkdir(parents=True, exist_ok=True)
        name = "current-graph.json" if kind == "robot" else "current-train-graph.json"
        path = state_dir / name
        path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"saved": True, "path": str(path)}

    def graph_generate(
        self,
        graph: dict[str, Any],
        workspace: str | None = None,
        language: str = "python",
        packageName: str | None = None,
    ) -> dict[str, Any]:
        if packageName:
            graph = {**graph, "name": packageName}
        target = resolve_workspace(workspace, graph.get("name", "demo"))
        target.mkdir(parents=True, exist_ok=True)
        return generate_ros_package(graph, target, language)

    async def graph_generate_preview(
        self,
        graph: dict[str, Any],
        language: str = "python",
        packageName: str | None = None,
    ) -> dict[str, Any]:
        if packageName:
            graph = {**graph, "name": packageName}
        def generate() -> dict[str, Any]:
            with tempfile.TemporaryDirectory(prefix="robotstudio-preview-") as directory:
                root = Path(directory)
                result = generate_ros_package(graph, root, language)
                package_dir = Path(result["path"])
                files = []
                def code_priority(path: Path) -> tuple[int, str]:
                    name = path.name.lower()
                    if name in {"graph_node.py", "graph_node.cpp"}:
                        return 0, path.as_posix()
                    if name in {"cmakelists.txt", "setup.py"}:
                        return 1, path.as_posix()
                    if name == "package.xml":
                        return 2, path.as_posix()
                    return 3, path.as_posix()

                for path in sorted(package_dir.rglob("*"), key=code_priority):
                    if path.is_file() and path.name != "robotstudio.graph.json":
                        files.append({
                            "path": path.relative_to(package_dir).as_posix(),
                            "content": path.read_text(encoding="utf-8", errors="replace"),
                        })
                return {**result, "language": language, "files": files}
        return await asyncio.to_thread(generate)

    def graph_write_files(
        self,
        workspace: str,
        package: str,
        files: list[dict[str, str]],
    ) -> dict[str, Any]:
        root = resolve_workspace(workspace, package).resolve()
        package_root = (root / "src" / package).resolve()
        package_root.mkdir(parents=True, exist_ok=True)
        written = []
        for item in files:
            relative = Path(item["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"Invalid file path: {relative}")
            target = (package_root / relative).resolve()
            if package_root not in target.parents and target != package_root:
                raise ValueError(f"File escapes package root: {relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["content"], encoding="utf-8")
            written.append(str(target))
        return {"packageRoot": str(package_root), "written": written}

    def build_colcon(self, workspace: str, packagesSelect: list[str] | None = None) -> dict[str, Any]:
        root = resolve_workspace(workspace).resolve()
        prepare_resource_packages(root)
        command = "colcon build --symlink-install"
        if packagesSelect:
            command += " --packages-select " + " ".join(packagesSelect)
        ninja = shutil.which("ninja")
        if not ninja:
            try:
                import ninja as ninja_package

                candidate = Path(ninja_package.BIN_DIR) / "ninja.exe"
                if candidate.exists():
                    ninja = str(candidate)
            except (ImportError, AttributeError):
                pass
        if os.name == "nt" and ninja:
            command += (
                f' --cmake-args -G Ninja -DCMAKE_MAKE_PROGRAM="{ninja}"'
                f' -DPython3_EXECUTABLE="{sys.executable}"'
                " -DBUILD_TESTING=OFF"
            )
        return self.processes.start(command, cwd=str(root))

    def process_start(self, command: str, cwd: str | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
        return self.processes.start(command, cwd=cwd, env_overrides=env)

    def process_stop(self, processId: str) -> dict[str, Any]:
        return self.processes.stop(processId)

    def process_logs(self, processId: str, tail: int = 400) -> dict[str, Any]:
        return self.processes.logs(processId, tail)

    def sim_load(self, modelId: str = "pendulum", xml: str | None = None) -> dict[str, Any]:
        return self.sim.load(modelId, xml)

    def sim_control(self, action: str) -> dict[str, Any]:
        return self.sim.control(action)

    def sim_controls(self, controls: dict[str, float]) -> dict[str, Any]:
        return self.sim.set_controls(controls)

    def _publish_joint_state(self, names: list[str], qpos: Any, qvel: Any, stamp: float) -> None:
        if not self.ros or not self.ros.started:
            return
        try:
            n = min(len(names), len(qpos), len(qvel))
            self.ros.publish(
                "/joint_states",
                "sensor_msgs/msg/JointState",
                {
                    "header": {"stamp": {"sec": int(stamp), "nanosec": int((stamp % 1) * 1e9)}, "frame_id": ""},
                    "name": names[:n],
                    "position": [float(v) for v in qpos[:n]],
                    "velocity": [float(v) for v in qvel[:n]],
                    "effort": [0.0] * n,
                },
            )
            self.ros.publish(
                "/clock",
                "rosgraph_msgs/msg/Clock",
                {"clock": {"sec": int(stamp), "nanosec": int((stamp % 1) * 1e9)}},
            )
        except Exception:
            pass

    def train_start(self, config: dict[str, Any], outDir: str | None = None) -> dict[str, Any]:
        dry_run = bool(config.pop("dryRun", False))
        return self.train.start(config, outDir, dry_run=dry_run)

    def train_stop(self, runId: str) -> dict[str, Any]:
        return self.train.stop(runId)

    def train_status(self, runId: str | None = None) -> Any:
        return self.train.status(runId)

    def ai_chat(
        self,
        messages: list[dict[str, str]],
        provider: str = "openai",
        model: str = "gpt-4.1-mini",
        baseUrl: str = "https://api.openai.com/v1",
        apiKey: str = "",
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return chat(
            messages,
            provider=provider,
            model=model,
            base_url=baseUrl,
            api_key=apiKey,
            context=context,
        )

    async def models_scan(
        self,
        sourceRoots: list[str] | None = None,
        copyAssets: bool = False,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.scan, sourceRoots, copyAssets)

    def models_list(
        self,
        query: str = "",
        category: str | None = None,
        manufacturer: str | None = None,
        status: str | None = None,
        favorite: bool | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        return self.models.list_models(query, category, manufacturer, status, favorite, limit)

    def models_get(self, modelId: str) -> dict[str, Any]:
        return self.models.get_model(modelId)

    def models_update(self, modelId: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self.models.update_model(modelId, patch)

    def models_favorite(self, modelId: str, favorite: bool | None = None) -> dict[str, Any]:
        return self.models.toggle_favorite(modelId, favorite)

    async def models_preview(
        self,
        modelId: str,
        entrypoint: str | None = None,
        xacroArgs: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.preview, modelId, entrypoint, xacroArgs)

    async def models_validate(
        self,
        modelId: str,
        entrypoint: str | None = None,
        xacroArgs: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.validate, modelId, entrypoint, xacroArgs)

    async def models_import_ros(self, modelId: str, workspace: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.import_ros, modelId, workspace)

    async def models_import_sim(
        self,
        modelId: str,
        entrypoint: str | None = None,
        xacroArgs: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        result = await asyncio.to_thread(self.models.import_sim, modelId, entrypoint, xacroArgs)
        result["simState"] = self.sim.load(
            result["xmlPath"],
            metadata={
                "name": result["name"],
                "sourceModelId": modelId,
                "xmlPath": result["xmlPath"],
            },
        )
        return result

    async def models_import_training(self, modelId: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.import_training, modelId)

    async def models_import_node(self, modelId: str, workspace: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.import_node, modelId, workspace)

    async def models_export(self, modelId: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.export_zip, modelId)

    def models_asset_url(self, path: str) -> dict[str, Any]:
        return {"url": self.models.asset_url(path)}

    def models_open_path(self, path: str) -> dict[str, Any]:
        return self.models.open_path(path)

    async def models_sync_submodules(self, sourceRoot: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.models.sync_submodules, sourceRoot)

    async def environment_scan(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.environments.scan)

    async def environment_select(
        self,
        rosRoot: str,
        rosDomainId: str = "0",
        rmw: str = "rmw_fastrtps_cpp",
    ) -> dict[str, Any]:
        result = await asyncio.to_thread(self.environments.select, rosRoot, rosDomainId, rmw)
        if self.ros and self.ros.started:
            await asyncio.to_thread(self.ros.stop)
            self.ros = None
            await asyncio.to_thread(self.ros_start)
        return result

    async def environment_repair_plan(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.environments.repair_plan)

    async def environment_install(self, component: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.environments.install_component, component)

    def extensions_set_enabled(self, extensionId: str, enabled: bool) -> dict[str, Any]:
        return self.extensions.set_enabled(extensionId, enabled)

    def extensions_install_local(self, path: str) -> dict[str, Any]:
        return self.extensions.install_local(path)

    def extensions_remove(self, extensionId: str) -> dict[str, Any]:
        return self.extensions.remove(extensionId)

    def extensions_open_marketplace(self) -> dict[str, Any]:
        return self.extensions.open_marketplace()

    async def extensions_search_open_vsx(self, query: str, size: int = 20, offset: int = 0) -> dict[str, Any]:
        return await asyncio.to_thread(self.extensions.search_open_vsx, query, size, offset)

    async def extensions_install_open_vsx(self, namespace: str, name: str, version: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.extensions.install_open_vsx, namespace, name, version)

    def workspace_open(self, path: str) -> dict[str, Any]:
        return self.workspaces.open(path)

    async def workspace_create(
        self,
        parentPath: str | None = None,
        projectName: str = "",
        mode: str = "full",
        language: str = "python",
        description: str | None = None,
        maintainer: str | None = None,
        maintainerEmail: str | None = None,
        license: str | None = None,
    ) -> dict[str, Any]:
        request = {
            "parentPath": parentPath,
            "projectName": projectName,
            "mode": mode,
            "language": language,
            "description": description,
            "maintainer": maintainer,
            "maintainerEmail": maintainerEmail,
            "license": license,
        }
        return await asyncio.to_thread(self.projects.create, request)

    async def workspace_current(self) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.projects.current)

    async def workspace_inspect(self, path: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.projects.inspect, path)

    async def workspace_tree(self, path: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.projects.tree, path)

    async def workspace_graph_load(self, kind: str = "ros", path: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.projects.load_graph, kind, path)

    async def workspace_graph_save(
        self,
        kind: str,
        graph: dict[str, Any],
        path: str | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.projects.save_graph, kind, graph, path)

    async def resource_create_package(
        self,
        packageName: str,
        buildType: str = "ament_python",
    ) -> dict[str, Any]:
        result = await asyncio.to_thread(self.resources.create_package, packageName, buildType)
        return {**result, "project": self.projects.current()}

    async def resource_create_node(
        self,
        packageName: str,
        nodeName: str,
        language: str,
    ) -> dict[str, Any]:
        result = await asyncio.to_thread(self.resources.create_node, packageName, nodeName, language)
        return {**result, "project": self.projects.current()}

    async def resource_create_launch(self, packageName: str, fileName: str) -> dict[str, Any]:
        result = await asyncio.to_thread(self.resources.create_launch, packageName, fileName)
        return {**result, "project": self.projects.current()}

    async def resource_create_mjcf(self, sceneName: str) -> dict[str, Any]:
        result = await asyncio.to_thread(self.resources.create_mjcf, sceneName)
        return {**result, "project": self.projects.current()}

    def workspace_list_files(self, path: str | None = None) -> list[dict[str, Any]]:
        return self.workspaces.list_files(path)

    def workspace_read_file(self, path: str) -> dict[str, Any]:
        return self.workspaces.read_file(path)

    def workspace_write_file(self, path: str, content: str) -> dict[str, Any]:
        return self.workspaces.write_file(path, content)

    def node_sync_parse(self, content: str, language: str, source: str = "inline") -> dict[str, Any]:
        return self.workspaces.parse(content, language, source)

    def safety_estop(self) -> dict[str, Any]:
        sim_result: dict[str, Any] = {"ok": False}
        try:
            sim_result = self.sim.control("estop")
        except Exception as exc:
            sim_result = {"ok": False, "error": str(exc)}
        ros_result = {"stopped": False}
        if self.ros and self.ros.started:
            try:
                ros_result = self.ros.emergency_stop()
            except Exception as exc:
                ros_result = {"stopped": False, "error": str(exc)}
        self.emit("safety.estop", {"sim": sim_result, "ros": ros_result})
        return {"sim": sim_result, "ros": ros_result}

    async def handler(self, websocket: ServerConnection) -> None:
        path = getattr(getattr(websocket, "request", None), "path", "")
        query = parse_qs(urlparse(path).query)
        supplied = (query.get("token") or [None])[0]
        if supplied and supplied != self.token:
            await websocket.close(code=1008, reason="invalid token")
            return
        self.clients.add(websocket)
        await websocket.send(json.dumps(notification("hello", {
            "name": "robotstudio-gateway",
            "version": "0.1.0",
            "authRequired": bool(os.environ.get("ROBOTSTUDIO_REQUIRE_TOKEN")),
        })))
        try:
            async for raw in websocket:
                try:
                    request = json.loads(raw)
                except json.JSONDecodeError:
                    await websocket.send(json.dumps(failure(None, InvalidParams("invalid JSON"))))
                    continue
                request_id = request.get("id")
                method = request.get("method")
                if not isinstance(method, str):
                    await websocket.send(json.dumps(failure(request_id, InvalidParams("method is required"))))
                    continue
                try:
                    result = await self.rpc.dispatch(method, request.get("params"))
                    await websocket.send(json.dumps(success(request_id, result), ensure_ascii=False))
                except Exception as exc:
                    await websocket.send(json.dumps(failure(request_id, exc), ensure_ascii=False))
        except ConnectionClosed:
            pass
        finally:
            self.clients.discard(websocket)

    async def run(self, host: str, port: int) -> None:
        self.loop = asyncio.get_running_loop()
        self.models.assets.start(8766)
        token_file = self.project_root / ".robotstudio" / "gateway-token"
        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(self.token, encoding="utf-8")
        print(f"RobotStudio gateway listening on ws://{host}:{port}", flush=True)
        print(f"Token file: {token_file}", flush=True)
        # RPC calls may spend time in external tools or marketplaces. Disable
        # WebSocket keepalive pings so a slow localhost request cannot be
        # mistaken for a dead client while the worker thread is still active.
        async with serve(
            self.handler,
            host,
            port,
            max_size=8 * 1024 * 1024,
            ping_interval=None,
        ):
            await asyncio.Future()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RobotStudio local gateway")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=None)
    parser.add_argument("--project-root", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = Path(args.project_root).resolve() if args.project_root else Path(__file__).resolve().parents[2]
    gateway = GatewayServer(root, args.token)

    async def runner() -> None:
        try:
            await gateway.run(args.host, args.port)
        finally:
            gateway.processes.stop_all()
            gateway.train.stop_all()
            gateway.models.assets.stop()
            gateway.sim.stop()
            if gateway.ros:
                gateway.ros.stop()

    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
