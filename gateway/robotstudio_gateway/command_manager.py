"""Allowlisted ROS 2 and MuJoCo command catalog."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from .process_manager import ProcessManager
from .project_manager import ProjectManager
from .build_support import prepare_resource_packages
from .ros_env import build_ros_env, ros_root
from .sim import SimManager
from .workspace_manager import WorkspaceManager


ROS_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
ROS_TOPIC = re.compile(r"^/[A-Za-z0-9_/]+$")
ROS_TYPE = re.compile(r"^[a-z][a-z0-9_]*/(msg|srv|action)/[A-Za-z][A-Za-z0-9_]*$")


def _definition(
    command_id: str,
    category: str,
    group: str,
    label: str,
    description: str,
    kind: str = "process",
    long_running: bool = False,
    parameters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": command_id,
        "category": category,
        "group": group,
        "label": label,
        "description": description,
        "kind": kind,
        "longRunning": long_running,
        "parameters": parameters or [],
    }


COMMANDS = [
    _definition("project.build", "run", "project", "构建当前项目", "运行 colcon build --symlink-install。", long_running=True),
    _definition(
        "ros.launch",
        "run",
        "ros",
        "启动 Launch 文件",
        "从当前项目中选择并启动 ROS 2 launch 文件。",
        long_running=True,
        parameters=[{"key": "launchId", "label": "Launch 文件", "type": "select", "optionsKey": "launchFiles", "required": True}],
    ),
    _definition(
        "ros.run",
        "run",
        "ros",
        "运行 ROS 节点",
        "运行当前项目中发现的 Python/C++ executable。",
        long_running=True,
        parameters=[{"key": "executableId", "label": "Executable", "type": "select", "optionsKey": "executables", "required": True}],
    ),
    _definition(
        "ros.topic.echo",
        "run",
        "ros",
        "Topic Echo",
        "持续输出指定 topic 消息。",
        long_running=True,
        parameters=[
            {"key": "topic", "label": "Topic", "type": "text", "placeholder": "/chatter", "required": True},
            {"key": "type", "label": "消息类型", "type": "text", "placeholder": "std_msgs/msg/String", "required": True},
        ],
    ),
    _definition(
        "ros.topic.hz",
        "run",
        "ros",
        "Topic Hz",
        "测量指定 topic 的发布频率。",
        long_running=True,
        parameters=[{"key": "topic", "label": "Topic", "type": "text", "placeholder": "/scan", "required": True}],
    ),
    _definition(
        "ros.service.call",
        "run",
        "ros",
        "调用 Service",
        "使用 JSON 请求调用 ROS 2 service。",
        parameters=[
            {"key": "service", "label": "Service", "type": "text", "placeholder": "/set_bool", "required": True},
            {"key": "type", "label": "服务类型", "type": "text", "placeholder": "std_srvs/srv/SetBool", "required": True},
            {"key": "request", "label": "请求 JSON", "type": "textarea", "placeholder": "{\"data\": true}", "required": True},
        ],
    ),
    _definition("mujoco.load", "run", "mujoco", "重新加载模型", "将当前 MuJoCo 模型重新加载到内置仿真。", kind="sim-action"),
    _definition("mujoco.play", "run", "mujoco", "播放", "继续 MuJoCo 物理仿真。", kind="sim-action"),
    _definition("mujoco.pause", "run", "mujoco", "暂停", "暂停 MuJoCo 物理仿真。", kind="sim-action"),
    _definition("mujoco.step", "run", "mujoco", "单步", "推进一个 MuJoCo 物理步。", kind="sim-action"),
    _definition("mujoco.reset", "run", "mujoco", "重置", "重置 MuJoCo 模型状态。", kind="sim-action"),
    _definition("mujoco.viewer", "run", "mujoco", "外部 Viewer", "使用当前 ROS Python 打开 MuJoCo 原生 Viewer。", long_running=True),
    _definition("ros.node.list", "diagnose", "ros", "Node List", "列出 ROS 2 节点。"),
    _definition("ros.topic.list", "diagnose", "ros", "Topic List", "列出 topic 与消息类型。"),
    _definition("ros.service.list", "diagnose", "ros", "Service List", "列出 service 与类型。"),
    _definition("ros.action.list", "diagnose", "ros", "Action List", "列出 action 与类型。"),
    _definition("ros.interface.list", "diagnose", "ros", "Interface List", "列出已安装 ROS interface。"),
    _definition("ros.pkg.list", "diagnose", "ros", "Package List", "列出当前环境中的 ROS package。"),
    _definition("ros.param.list", "diagnose", "ros", "Parameter List", "列出当前节点参数。"),
    _definition("ros.doctor", "diagnose", "ros", "ROS Doctor", "输出 ROS 2 环境诊断报告。"),
    _definition("ros.daemon.status", "diagnose", "ros", "Daemon Status", "检查 ROS 2 daemon 状态。"),
    _definition("mujoco.version", "diagnose", "mujoco", "MuJoCo 版本", "检查 MuJoCo 与 Python 版本。"),
]


class CommandManager:
    def __init__(
        self,
        project_root: Path,
        workspaces: WorkspaceManager,
        projects: ProjectManager,
        processes: ProcessManager,
        sim: SimManager,
    ) -> None:
        self.project_root = project_root
        self.workspaces = workspaces
        self.projects = projects
        self.processes = processes
        self.sim = sim
        self._instances: dict[str, dict[str, Any]] = {}

    def catalog(self) -> list[dict[str, Any]]:
        return [{**command, "parameters": [dict(param) for param in command["parameters"]]} for command in COMMANDS]

    def context(self) -> dict[str, Any]:
        project = self.projects.current()
        if not project or not project.get("exists"):
            return {
                "project": None,
                "launchFiles": [],
                "executables": [],
                "mjcf": self._current_mjcf(),
            }
        root = Path(project["path"])
        launch_files = []
        executables = []
        for package in project["packages"]:
            package_root = root / package["relativePath"]
            launch_root = package_root / "launch"
            if launch_root.exists():
                for launch in sorted(launch_root.glob("*.launch.py")):
                    launch_files.append(
                        {
                            "id": f"{package['name']}:{launch.name}",
                            "label": f"{package['name']} / {launch.name}",
                            "package": package["name"],
                            "file": launch.name,
                            "path": str(launch),
                        }
                    )
            for executable in self._package_executables(package_root):
                executables.append(
                    {
                        "id": f"{package['name']}:{executable}",
                        "label": f"{package['name']} / {executable}",
                        "package": package["name"],
                        "executable": executable,
                    }
                )
        return {
            "project": project,
            "launchFiles": launch_files,
            "executables": executables,
            "mjcf": self._current_mjcf(),
        }

    def start(self, commandId: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = params or {}
        definition = next((item for item in COMMANDS if item["id"] == commandId), None)
        if definition is None:
            raise ValueError(f"Unknown command: {commandId}")
        if definition["kind"] == "sim-action":
            return self._start_sim_action(definition, params)

        project = self.projects.current()
        project_path = Path(project["path"]) if project and project.get("exists") else None
        env, cwd = self._command_environment(project_path)
        argv = self._build_argv(definition, params, env, project_path)
        status = self.processes.start_argv(argv, cwd=str(cwd) if cwd else None, env=env)
        instance = {
            "id": status["id"],
            "commandId": commandId,
            "label": definition["label"],
            "category": definition["category"],
            "group": definition["group"],
            "processId": status["id"],
            "params": params,
            "startedAt": status["startedAt"],
            "kind": "process",
        }
        self._instances[status["id"]] = instance
        return instance

    def list(self) -> list[dict[str, Any]]:
        process_status = {item["id"]: item for item in self.processes.list()}
        rows = []
        for instance_id, instance in self._instances.items():
            if instance["kind"] == "process":
                status = process_status.get(instance["processId"])
                if not status:
                    continue
                rows.append(
                    {
                        **instance,
                        "running": status["running"],
                        "exitCode": status["exitCode"],
                        "command": status["command"],
                    }
                )
            else:
                rows.append(instance)
        return sorted(rows, key=lambda item: item.get("startedAt", 0), reverse=True)

    def stop(self, instanceId: str) -> dict[str, Any]:
        instance = self._instances.get(instanceId)
        if not instance or instance["kind"] != "process":
            raise ValueError("Command instance is not a running process.")
        return self.processes.stop(instance["processId"])

    def restart(self, instanceId: str) -> dict[str, Any]:
        instance = self._instances.get(instanceId)
        if not instance:
            raise ValueError(f"Unknown command instance: {instanceId}")
        if instance.get("processId"):
            try:
                self.processes.stop(instance["processId"])
            except KeyError:
                pass
        return self.start(instance["commandId"], instance.get("params") or {})

    def clear(self, instanceId: str) -> dict[str, Any]:
        instance = self._instances.get(instanceId)
        if not instance or instance["kind"] != "process":
            return {"cleared": True}
        return self.processes.clear(instance["processId"])

    def logs(self, instanceId: str, tail: int = 400) -> dict[str, Any]:
        instance = self._instances.get(instanceId)
        if not instance or instance["kind"] != "process":
            return {"id": instanceId, "lines": []}
        return self.processes.logs(instance["processId"], tail)

    def _start_sim_action(self, definition: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        action = definition["id"].split(".", 1)[1]
        if action == "load":
            current = self._current_mjcf()
            xml_path = str(params.get("xmlPath") or (current or {}).get("path") or "")
            if xml_path and Path(xml_path).exists():
                state = self.sim.load(xml_path, metadata={"xmlPath": xml_path, "name": Path(xml_path).stem})
            elif self.sim.state().get("modelId") == "pendulum":
                state = self.sim.load("pendulum")
            else:
                raise RuntimeError("No MuJoCo XML model is currently available.")
        else:
            state = self.sim.control(action)
        instance_id = uuid.uuid4().hex[:12]
        instance = {
            "id": instance_id,
            "commandId": definition["id"],
            "label": definition["label"],
            "category": definition["category"],
            "group": definition["group"],
            "processId": None,
            "params": params,
            "startedAt": time.time(),
            "kind": "sim-action",
            "running": False,
            "exitCode": 0,
            "command": f"MuJoCo {action}",
            "result": state,
        }
        self._instances[instance_id] = instance
        return instance

    def _build_argv(
        self,
        definition: dict[str, Any],
        params: dict[str, Any],
        env: dict[str, str],
        project_path: Path | None,
    ) -> list[str]:
        command_id = definition["id"]
        ros2 = lambda: self._which_in_env(env, "ros2")
        if command_id == "project.build":
            if project_path is None:
                raise RuntimeError("Open a ROS project before building.")
            prepare_resource_packages(project_path)
            colcon = self._which_in_env(env, "colcon")
            argv = [colcon, "build", "--symlink-install"]
            ninja = self._which_in_env(env, "ninja")
            if os.name == "nt" and ninja:
                argv.extend([
                    "--cmake-args",
                    "-G", "Ninja",
                    f"-DCMAKE_MAKE_PROGRAM={ninja}",
                    f"-DPython3_EXECUTABLE={sys.executable}",
                    "-DBUILD_TESTING=OFF",
                ])
            return argv
        if command_id == "ros.launch":
            launch = self._resolve_launch(str(params.get("launchId") or ""))
            return [ros2(), "launch", launch["package"], launch["file"]]
        if command_id == "ros.run":
            executable = self._resolve_executable(str(params.get("executableId") or ""))
            return [ros2(), "run", executable["package"], executable["executable"]]
        if command_id == "ros.topic.echo":
            return [ros2(), "topic", "echo", self._topic(params), self._ros_type(params)]
        if command_id == "ros.topic.hz":
            return [ros2(), "topic", "hz", self._topic(params)]
        if command_id == "ros.service.call":
            service = str(params.get("service") or "").strip()
            if not ROS_TOPIC.match(service):
                raise ValueError("Service name must be an absolute ROS name.")
            ros_type = self._ros_type(params)
            request = str(params.get("request") or "").strip()
            try:
                parsed = json.loads(request)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Service request is not valid JSON: {exc}") from exc
            return [ros2(), "service", "call", service, ros_type, json.dumps(parsed, ensure_ascii=False)]
        if command_id == "mujoco.viewer":
            current = self._current_mjcf()
            xml_path = (current or {}).get("path")
            if not xml_path or not Path(xml_path).exists():
                raise RuntimeError("No MuJoCo XML model is currently available.")
            return [sys.executable, "-m", "mujoco.viewer", "--mjcf", xml_path]
        diagnostic_commands = {
            "ros.node.list": ["node", "list"],
            "ros.topic.list": ["topic", "list", "-t"],
            "ros.service.list": ["service", "list", "-t"],
            "ros.action.list": ["action", "list", "-t"],
            "ros.interface.list": ["interface", "list"],
            "ros.pkg.list": ["pkg", "list"],
            "ros.param.list": ["param", "list"],
            "ros.doctor": ["doctor", "--report"],
            "ros.daemon.status": ["daemon", "status"],
        }
        if command_id in diagnostic_commands:
            return [ros2(), *diagnostic_commands[command_id]]
        if command_id == "mujoco.version":
            return [sys.executable, "-c", "import sys, mujoco; print('Python', sys.version.split()[0]); print('MuJoCo', mujoco.__version__)"]
        raise ValueError(f"Command is not executable: {command_id}")

    def _command_environment(self, project_path: Path | None) -> tuple[dict[str, str], Path | None]:
        env = build_ros_env()
        if project_path is None:
            return env, None
        install = project_path / "install"
        if install.exists():
            prefixes = [install] + [
                path for path in install.iterdir()
                if path.is_dir() and (path / "share").exists()
            ]
            prefix_values = [str(path) for path in prefixes]
            _prepend(env, "AMENT_PREFIX_PATH", *prefix_values)
            _prepend(env, "COLCON_PREFIX_PATH", *prefix_values)
            path_parts = [str(install / "Scripts"), str(install / "bin")]
            for prefix in prefixes:
                path_parts.extend([str(prefix / "Scripts"), str(prefix / "bin")])
            _prepend(env, "PATH", *path_parts)
            python_parts = [str(install / "Lib" / "site-packages")]
            for prefix in prefixes:
                python_parts.extend([
                    str(prefix / "Lib"),
                    str(prefix / "Lib" / "site-packages"),
                ])
                site_packages = prefix / "Lib" / "site-packages"
                if site_packages.exists():
                    for egg_link in site_packages.glob("*.egg-link"):
                        try:
                            target = egg_link.read_text(encoding="utf-8").splitlines()[0].strip()
                            if target:
                                python_parts.append(target)
                        except (OSError, IndexError):
                            continue
            _prepend(env, "PYTHONPATH", *python_parts)
        return env, project_path

    def _resolve_launch(self, launch_id: str) -> dict[str, Any]:
        launch = next((item for item in self.context()["launchFiles"] if item["id"] == launch_id), None)
        if launch is None:
            raise ValueError("Select a launch file from the current project.")
        return launch

    def _resolve_executable(self, executable_id: str) -> dict[str, Any]:
        executable = next((item for item in self.context()["executables"] if item["id"] == executable_id), None)
        if executable is None:
            raise ValueError("Select an executable from the current project.")
        return executable

    @staticmethod
    def _topic(params: dict[str, Any]) -> str:
        topic = str(params.get("topic") or "").strip()
        if not ROS_TOPIC.match(topic):
            raise ValueError("Topic must be an absolute ROS topic such as /chatter.")
        return topic

    @staticmethod
    def _ros_type(params: dict[str, Any]) -> str:
        ros_type = str(params.get("type") or "").strip()
        if not ROS_TYPE.match(ros_type):
            raise ValueError("ROS type must look like package/msg/Type.")
        return ros_type

    @staticmethod
    def _package_executables(package_root: Path) -> list[str]:
        names: set[str] = set()
        setup = package_root / "setup.py"
        if setup.exists():
            content = setup.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r"['\"]([a-zA-Z0-9_-]+)\s*=\s*[a-zA-Z0-9_.]+:[a-zA-Z0-9_]+['\"]", content):
                names.add(match.group(1))
        cmake = package_root / "CMakeLists.txt"
        if cmake.exists():
            content = cmake.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r"add_executable\s*\(\s*([A-Za-z0-9_-]+)", content):
                names.add(match.group(1))
        return sorted(names)

    def _current_mjcf(self) -> dict[str, Any] | None:
        state = self.sim.state()
        xml_path = state.get("xmlPath")
        if not xml_path:
            return None
        return {"name": state.get("name"), "path": xml_path}

    @staticmethod
    def _which_in_env(env: dict[str, str], name: str) -> str:
        suffixes = [".exe", ""] if os.name == "nt" else [""]
        for directory in env.get("PATH", "").split(os.pathsep):
            for suffix in suffixes:
                candidate = Path(directory) / f"{name}{suffix}"
                if candidate.is_file():
                    return str(candidate)
        found = shutil.which(name, path=env.get("PATH"))
        if not found:
            raise RuntimeError(f"Required executable not found: {name}")
        return found


def _prepend(env: dict[str, str], name: str, *values: str) -> None:
    current = env.get(name, "")
    combined = [value for value in values if value]
    if current:
        combined.append(current)
    env[name] = os.pathsep.join(combined)
