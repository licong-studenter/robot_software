"""Starts the Python training runtime and streams JSON-lines events."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .paths import runs_root


class TrainManager:
    def __init__(self, project_root: Path, emit: Callable[[str, Any], None] | None = None) -> None:
        self.project_root = project_root
        self.runtime_root = Path(os.environ.get("ROBOTSTUDIO_RUNTIME_ROOT", project_root / "runtime"))
        self._emit = emit or (lambda _kind, _data: None)
        self._lock = threading.Lock()
        self._processes: dict[str, subprocess.Popen[str]] = {}
        self._status: dict[str, dict[str, Any]] = {}

    def _python(self) -> str:
        candidates = [
            self.runtime_root / ".venv" / "Scripts" / "python.exe",
            self.runtime_root / ".venv" / "bin" / "python",
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
        return os.environ.get("ROBOTSTUDIO_TRAIN_PYTHON", "python")

    def start(self, config: dict[str, Any], out_dir: str | None = None, dry_run: bool = False) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:12]
        output = Path(out_dir or (runs_root() / run_id)).resolve()
        output.mkdir(parents=True, exist_ok=True)
        config_path = output / "train.json"
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = [
            self._python(),
            "-m",
            "robotstudio_runtime",
            "train",
            "--config",
            str(config_path),
            "--out",
            str(output),
        ]
        if dry_run:
            cmd.append("--dry-run")
        popen = subprocess.Popen(
            cmd,
            cwd=str(self.runtime_root),
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        with self._lock:
            self._processes[run_id] = popen
            self._status[run_id] = {
                "id": run_id,
                "state": "running",
                "outputDir": str(output),
                "startedAt": time.time(),
                "dryRun": dry_run,
                "metrics": [],
                "checkpoints": [],
                "logs": [],
            }
        threading.Thread(target=self._pump, args=(run_id, popen), daemon=True).start()
        return self._status[run_id].copy()

    def _pump(self, run_id: str, popen: subprocess.Popen[str]) -> None:
        assert popen.stdout is not None
        for line in popen.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                event = {"type": "log", "message": line}
            kind = event.get("type", "log")
            with self._lock:
                status = self._status[run_id]
                if kind == "metric":
                    status["metrics"].append(event)
                elif kind == "checkpoint":
                    status["checkpoints"].append(event)
                elif kind == "log":
                    status["logs"].append(event)
                elif kind == "error":
                    status["logs"].append(event)
            self._emit(f"train.{kind}", {"runId": run_id, **event})
        code = popen.wait()
        with self._lock:
            self._status[run_id]["state"] = "completed" if code == 0 else "failed"
            self._status[run_id]["exitCode"] = code
            self._status[run_id]["endedAt"] = time.time()
        self._emit("train.state", {"runId": run_id, "state": self._status[run_id]["state"], "exitCode": code})

    def stop(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            popen = self._processes.get(run_id)
        if popen is None:
            raise KeyError(f"Unknown training run: {run_id}")
        if popen.poll() is None:
            popen.terminate()
            try:
                popen.wait(timeout=5)
            except subprocess.TimeoutExpired:
                popen.kill()
        with self._lock:
            self._status[run_id]["state"] = "stopped"
            return self._status[run_id].copy()

    def status(self, run_id: str | None = None) -> Any:
        with self._lock:
            if run_id:
                if run_id not in self._status:
                    raise KeyError(f"Unknown training run: {run_id}")
                return self._status[run_id].copy()
            return list(self._status.values())

    def stop_all(self) -> None:
        for run_id in list(self._processes):
            try:
                self.stop(run_id)
            except Exception:
                pass
