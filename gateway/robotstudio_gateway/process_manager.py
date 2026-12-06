"""Managed subprocesses for colcon builds, nodes and training runs."""

from __future__ import annotations

import os
import subprocess
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil

from .ros_env import build_ros_env


class ManagedProcess:
    def __init__(self, proc_id: str, popen: subprocess.Popen[str], command: str) -> None:
        self.id = proc_id
        self.popen = popen
        self.command = command
        self.started_at = time.time()
        self.logs: deque[str] = deque(maxlen=4000)

    @property
    def running(self) -> bool:
        return self.popen.poll() is None

    def status(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "command": self.command,
            "running": self.running,
            "exitCode": self.popen.poll(),
            "pid": self.popen.pid,
            "startedAt": self.started_at,
        }


class ProcessManager:
    def __init__(self, emit: Callable[[str, Any], None] | None = None) -> None:
        self._emit = emit or (lambda _kind, _data: None)
        self._processes: dict[str, ManagedProcess] = {}
        self._lock = threading.Lock()

    def start(
        self,
        command: str,
        cwd: str | None = None,
        env_overrides: dict[str, str] | None = None,
        use_ros_env: bool = True,
    ) -> dict[str, Any]:
        env = build_ros_env() if use_ros_env else os.environ.copy()
        if env_overrides:
            env.update({str(k): str(v) for k, v in env_overrides.items()})
        popen = subprocess.Popen(
            command,
            cwd=str(Path(cwd).resolve()) if cwd else None,
            env=env,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        proc_id = uuid.uuid4().hex[:12]
        managed = ManagedProcess(proc_id, popen, command)
        with self._lock:
            self._processes[proc_id] = managed
        threading.Thread(target=self._pump, args=(managed,), daemon=True).start()
        return managed.status()

    def start_argv(
        self,
        argv: list[str],
        cwd: str | None = None,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if not argv:
            raise ValueError("Command argv must not be empty.")
        command = subprocess.list2cmdline(argv) if os.name == "nt" else " ".join(argv)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        popen = subprocess.Popen(
            argv,
            cwd=str(Path(cwd).resolve()) if cwd else None,
            env=env or build_ros_env(),
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
        )
        proc_id = uuid.uuid4().hex[:12]
        managed = ManagedProcess(proc_id, popen, command)
        with self._lock:
            self._processes[proc_id] = managed
        threading.Thread(target=self._pump, args=(managed,), daemon=True).start()
        return managed.status()

    def _pump(self, managed: ManagedProcess) -> None:
        assert managed.popen.stdout is not None
        for line in managed.popen.stdout:
            line = line.rstrip()
            managed.logs.append(line)
            self._emit("process.log", {"processId": managed.id, "line": line, "timestamp": time.time()})
        code = managed.popen.wait()
        self._emit("process.exit", {"processId": managed.id, "exitCode": code, "timestamp": time.time()})

    def stop(self, proc_id: str, timeout: float = 5.0) -> dict[str, Any]:
        with self._lock:
            managed = self._processes.get(proc_id)
        if managed is None:
            raise KeyError(f"Unknown process: {proc_id}")
        if managed.running:
            self._terminate_tree(managed.popen.pid, timeout)
            managed.popen.poll()
        return managed.status()

    @staticmethod
    def _terminate_tree(pid: int, timeout: float) -> None:
        try:
            root = psutil.Process(pid)
            processes = root.children(recursive=True) + [root]
        except psutil.Error:
            processes = []
        for process in reversed(processes):
            try:
                process.terminate()
            except psutil.Error:
                pass
        _, alive = psutil.wait_procs(processes, timeout=timeout)
        for process in alive:
            try:
                process.kill()
            except psutil.Error:
                pass

    def logs(self, proc_id: str, tail: int = 400) -> dict[str, Any]:
        with self._lock:
            managed = self._processes.get(proc_id)
        if managed is None:
            raise KeyError(f"Unknown process: {proc_id}")
        return {"id": proc_id, "lines": list(managed.logs)[-tail:]}

    def clear(self, proc_id: str) -> dict[str, Any]:
        with self._lock:
            managed = self._processes.get(proc_id)
        if managed is None:
            raise KeyError(f"Unknown process: {proc_id}")
        managed.logs.clear()
        return {"id": proc_id, "cleared": True}

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [p.status() for p in self._processes.values()]

    def stop_all(self) -> None:
        for status in self.list():
            if status["running"]:
                try:
                    self.stop(status["id"])
                except Exception:
                    pass
