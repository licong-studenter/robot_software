"""Windows-native environment discovery and configuration."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .ros_env import build_ros_env, ros_root


def _run(command: list[str], timeout: int = 20, env: dict[str, str] | None = None) -> str:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        return (result.stdout + result.stderr).strip()
    except Exception as exc:
        return str(exc)


class EnvironmentManager:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.settings_path = project_root / ".robotstudio" / "environment.json"
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)

    def _settings(self) -> dict[str, Any]:
        if self.settings_path.exists():
            try:
                return json.loads(self.settings_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {}

    def _ros_candidates(self) -> list[Path]:
        values: list[Path] = []
        configured = os.environ.get("ROBOTSTUDIO_ROS_ROOT")
        if configured:
            values.append(Path(configured))
        selected = self._settings().get("rosRoot")
        if selected:
            values.append(Path(selected))
        patterns = [
            r"C:\dev\rolling",
            r"C:\dev\ros2*",
            r"C:\opt\ros\*",
            str(Path.home() / "ros2*"),
        ]
        for pattern in patterns:
            values.extend(Path(p) for p in __import__("glob").glob(pattern))
        unique: dict[str, Path] = {}
        for path in values:
            if path.exists():
                unique[str(path.resolve()).lower()] = path.resolve()
        return sorted(unique.values(), key=str)

    @staticmethod
    def _distro(root: Path) -> str:
        lowered = str(root).lower()
        for name in ("rolling", "jazzy", "humble", "iron", "kilted", "lyrical"):
            if name in lowered:
                return name
        return os.environ.get("ROS_DISTRO", "unknown")

    def _python_candidates(self, root: Path) -> list[Path]:
        values = [
            root / ".pixi" / "envs" / "default" / "python.exe",
            root / "python.exe",
            root / "Scripts" / "python.exe",
        ]
        runtime_root = Path(os.environ.get("ROBOTSTUDIO_RUNTIME_ROOT", self.project_root / "runtime"))
        values.extend([
            runtime_root / ".venv" / "Scripts" / "python.exe",
            Path(os.environ.get("ROBOTSTUDIO_TRAIN_PYTHON", "")),
        ])
        py_output = _run(["py", "-0p"])
        for line in py_output.splitlines():
            match = line.strip().split()
            if match and match[-1].lower().endswith("python.exe"):
                values.append(Path(match[-1]))
        return [path for path in dict.fromkeys(values) if str(path) and path.exists()]

    @staticmethod
    def _python_probe(python: Path) -> dict[str, Any]:
        code = (
            "import json,sys,importlib.util as u;"
            "print(json.dumps({'version':sys.version.split()[0],"
            "'rclpy':bool(u.find_spec('rclpy')),'mujoco':bool(u.find_spec('mujoco')),"
            "'numpy':bool(u.find_spec('numpy')),'torch':bool(u.find_spec('torch')),"
            "'stable_baselines3':bool(u.find_spec('stable_baselines3')),"
            "'gymnasium':bool(u.find_spec('gymnasium'))}))"
        )
        output = _run([str(python), "-c", code], timeout=30)
        try:
            return json.loads(output.splitlines()[-1])
        except Exception:
            return {"version": "error", "error": output[:1000]}

    def scan(self) -> dict[str, Any]:
        ros_environments = []
        python_candidates: list[Path] = []
        for root in self._ros_candidates():
            ros2 = next((p for p in (root / "bin" / "ros2.exe", root / "Scripts" / "ros2.exe") if p.exists()), None)
            pythons = self._python_candidates(root)
            python_candidates.extend(pythons)
            selected_python = next((p for p in pythons if ".pixi" in str(p)), pythons[0] if pythons else None)
            probe = self._python_probe(selected_python) if selected_python else {}
            marker_ok = bool(ros2 or (root / "share" / "ament_index").exists() or (root / "Lib" / "site-packages" / "rclpy").exists())
            ros_environments.append({
                "id": str(root.resolve()),
                "root": str(root),
                "distro": self._distro(root),
                "ros2Executable": str(ros2) if ros2 else None,
                "selectedPython": str(selected_python) if selected_python else None,
                "valid": marker_ok and bool(probe.get("rclpy")),
                "python": probe,
                "markers": {
                    "ros2": bool(ros2),
                    "amentIndex": (root / "share" / "ament_index").exists(),
                    "rclpy": bool((root / "Lib" / "site-packages" / "rclpy").exists()),
                    "colcon": bool((root / ".pixi" / "envs" / "default" / "Scripts" / "colcon.exe").exists()),
                },
            })
        python_records = []
        for python in dict.fromkeys(python_candidates):
            probe = self._python_probe(python)
            python_records.append({"path": str(python), **probe})
        cmake = shutil.which("cmake")
        ninja = shutil.which("ninja")
        cl = shutil.which("cl")
        msbuild = shutil.which("msbuild")
        vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
        vs_installs = _run([str(vswhere), "-products", "*", "-format", "value", "-property", "installationPath"]) if vswhere.exists() else ""
        gpu = _run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"])
        selected = self._settings().get("rosRoot")
        if not selected:
            selected = next((item["root"] for item in ros_environments if item["valid"]), str(ros_root()))
        return {
            "platform": platform.platform(),
            "selectedRosRoot": selected,
            "rosEnvironments": ros_environments,
            "pythonEnvironments": python_records,
            "cpp": {
                "cmake": cmake,
                "ninja": ninja,
                "cl": cl,
                "msbuild": msbuild,
                "visualStudio": [line for line in vs_installs.splitlines() if line],
            },
            "gpu": [line for line in gpu.splitlines() if line],
            "settings": self._settings(),
        }

    def select(self, ros_root_value: str, ros_domain_id: str = "0", rmw: str = "rmw_fastrtps_cpp") -> dict[str, Any]:
        root = Path(ros_root_value).resolve()
        if not root.exists():
            raise FileNotFoundError(root)
        settings = {
            "rosRoot": str(root),
            "rosDomainId": str(ros_domain_id),
            "rmw": rmw,
        }
        self.settings_path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        os.environ["ROBOTSTUDIO_ROS_ROOT"] = str(root)
        os.environ["ROS_DOMAIN_ID"] = str(ros_domain_id)
        os.environ["RMW_IMPLEMENTATION"] = rmw
        return {"saved": True, **settings, "restartRequired": True}

    def repair_plan(self) -> dict[str, Any]:
        scan = self.scan()
        selected = next(
            (item for item in scan["rosEnvironments"] if item["root"] == scan["selectedRosRoot"]),
            None,
        )
        actions = []
        if selected is None or not selected["valid"]:
            actions.append({"component": "ROS 2", "action": "选择有效的 ROS 2 安装或运行环境向导"})
        elif not selected["python"].get("mujoco"):
            actions.append({"component": "MuJoCo", "action": f"{selected['selectedPython']} -m pip install mujoco"})
        if not scan["cpp"]["cmake"]:
            actions.append({"component": "CMake", "action": "通过 winget 安装 CMake，或在环境向导中安装"})
        if not scan["cpp"]["cl"] and not scan["cpp"]["visualStudio"]:
            actions.append({"component": "MSVC", "action": "安装 Visual Studio 2022 Build Tools（C++ 工作负载）"})
        training_python = next(
            (item for item in scan["pythonEnvironments"] if item.get("stable_baselines3")),
            None,
        )
        if training_python is None:
            actions.append({"component": "Training runtime", "action": "运行 scripts/setup-runtime.ps1 创建训练环境"})
        return {"actions": actions, "scan": scan}

    def install_component(self, component: str) -> dict[str, Any]:
        scan = self.scan()
        selected = next(
            (item for item in scan["rosEnvironments"] if item["root"] == scan["selectedRosRoot"]),
            None,
        )
        if component == "MuJoCo":
            python = selected.get("selectedPython") if selected else None
            if not python:
                raise RuntimeError("No ROS Python environment is selected.")
            output = _run([python, "-m", "pip", "install", "mujoco"], timeout=900)
            return {"component": component, "executed": True, "output": output[-12000:]}
        if component == "CMake":
            output = _run([
                "winget", "install", "--id", "Kitware.CMake", "-e", "--silent",
                "--accept-package-agreements", "--accept-source-agreements",
            ], timeout=900)
            return {"component": component, "executed": True, "output": output[-12000:]}
        if component == "Training runtime":
            return {
                "component": component,
                "executed": False,
                "message": "Run scripts/setup-runtime.ps1 from the project, or install the packaged training runtime.",
            }
        return {
            "component": component,
            "executed": False,
            "message": "This component requires an elevated/system installer. Review the generated plan and run it manually.",
        }
