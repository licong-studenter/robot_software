"""Filesystem locations shared by gateway services."""

from __future__ import annotations

import os
import platform
from pathlib import Path


def workspace_root() -> Path:
    configured = os.environ.get("ROBOTSTUDIO_WORKSPACES")
    if configured:
        return Path(configured)
    if platform.system() == "Windows":
        return Path(r"C:\dev\robotstudio_workspaces")
    return Path.home() / "robotstudio_workspaces"


def runs_root() -> Path:
    configured = os.environ.get("ROBOTSTUDIO_RUNS")
    if configured:
        return Path(configured)
    if platform.system() == "Windows":
        return Path(r"C:\dev\robotstudio_runs")
    return Path.home() / "robotstudio_runs"


def resolve_workspace(workspace: str | None, package_name: str = "demo") -> Path:
    if not workspace:
        return workspace_root() / package_name
    path = Path(workspace)
    if path.is_absolute():
        return path
    if path.parts and path.parts[0].lower() == "workspaces":
        path = Path(*path.parts[1:])
    return workspace_root() / path
