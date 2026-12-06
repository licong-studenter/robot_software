"""Locate and activate the user's ROS 2 installation on Windows or Linux."""

from __future__ import annotations

import os
import platform
import sys
from pathlib import Path


DEFAULT_ROS_ROOT = Path(r"C:\dev\rolling")


def ros_root() -> Path:
    value = os.environ.get("ROBOTSTUDIO_ROS_ROOT")
    return Path(value) if value else DEFAULT_ROS_ROOT


def build_ros_env(root: Path | None = None) -> dict[str, str]:
    root = root or ros_root()
    env = os.environ.copy()

    def prepend(name: str, *parts: str) -> None:
        values = [str(p) for p in parts if p and Path(p).exists()]
        old = env.get(name)
        if old:
            values.append(old)
        if values:
            env[name] = os.pathsep.join(values)

    if platform.system() == "Windows":
        prepend("PATH", str(root / "Scripts"), str(root / "bin"), str(root / "Library" / "bin"))
        pixi = root / ".pixi" / "envs" / "default"
        prepend("PATH", str(pixi / "Scripts"), str(pixi / "Library" / "bin"), str(pixi))
        prepend("PYTHONPATH", str(root / "Lib" / "site-packages"))
    else:
        prepend("PYTHONPATH", str(root / "lib" / "python3" / "site-packages"))
        prepend("PATH", str(root / "bin"))

    env.setdefault("AMENT_PREFIX_PATH", str(root))
    env.setdefault("COLCON_PREFIX_PATH", str(root))
    env.setdefault("ROS_DISTRO", "rolling")
    env.setdefault("ROS_DOMAIN_ID", "0")
    env.setdefault("RMW_IMPLEMENTATION", "rmw_fastrtps_cpp")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def activate_ros_environment(root: Path | None = None) -> dict[str, str]:
    """Apply the ROS environment to the current process and return it."""
    env = build_ros_env(root)
    os.environ.update(env)
    paths = env.get("PATH", "").split(os.pathsep)
    for path in reversed([p for p in paths if p]):
        if path not in sys.path:
            sys.path.insert(0, path)
    return env
