"""RobotStudio extension registry."""

from __future__ import annotations

import json
import hashlib
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any


BUILT_INS = [
    {
        "id": "robotstudio.model-tools",
        "name": "Model Tools",
        "version": "1.0.0",
        "type": "builtin",
        "description": "URDF/Xacro preview, validation and model import tools.",
        "permissions": ["models.read", "models.import"],
        "enabled": True,
    },
    {
        "id": "robotstudio.mujoco",
        "name": "MuJoCo Simulation",
        "version": "1.0.0",
        "type": "builtin",
        "description": "MuJoCo host, joint-state bridge and model conversion.",
        "permissions": ["sim.control", "models.read"],
        "enabled": True,
    },
    {
        "id": "robotstudio.ros-templates",
        "name": "ROS Node Templates",
        "version": "1.0.0",
        "type": "builtin",
        "description": "Python and C++ ROS 2 node templates.",
        "permissions": ["workspace.write", "process.run"],
        "enabled": True,
    },
    {
        "id": "robotstudio.vscode-bridge",
        "name": "VS Code Bridge",
        "version": "1.0.0",
        "type": "builtin",
        "description": "Shares the RobotStudio workbench and AI model provider with VS Code.",
        "permissions": ["vscode.api", "workspace.read"],
        "enabled": True,
    },
]


class ExtensionManager:
    def __init__(self, project_root: Path) -> None:
        self.root = project_root / ".robotstudio" / "extensions"
        self.root.mkdir(parents=True, exist_ok=True)
        self.registry_path = project_root / ".robotstudio" / "extensions.json"
        self.marketplace_url = "https://marketplace.visualstudio.com/search?target=VSCode&category=All%20categories&sortBy=Installs&query=ros2"

    def _registry(self) -> dict[str, Any]:
        if self.registry_path.exists():
            try:
                return json.loads(self.registry_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"installed": [], "enabled": {item["id"]: True for item in BUILT_INS}}

    def _save(self, registry: dict[str, Any]) -> None:
        self.registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _open(url: str, timeout: int = 30):
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return urllib.request.urlopen(url, timeout=timeout)
            except Exception as exc:
                last_error = exc
                time.sleep(1 + attempt)
        raise RuntimeError(f"Open VSX request failed after retries: {last_error}")

    def list_extensions(self) -> dict[str, Any]:
        registry = self._registry()
        installed = []
        for item in BUILT_INS + registry.get("installed", []):
            copy = dict(item)
            copy["enabled"] = bool(registry.get("enabled", {}).get(item["id"], item.get("enabled", True)))
            installed.append(copy)
        return {
            "extensions": installed,
            "marketplaceUrl": self.marketplace_url,
            "root": str(self.root),
        }

    def set_enabled(self, extension_id: str, enabled: bool) -> dict[str, Any]:
        registry = self._registry()
        registry.setdefault("enabled", {})[extension_id] = bool(enabled)
        self._save(registry)
        return {"id": extension_id, "enabled": bool(enabled)}

    def install_local(self, path: str) -> dict[str, Any]:
        source = Path(path).resolve()
        if not source.exists() or source.suffix.lower() not in {".vsix", ".zip"}:
            raise ValueError("Extension must be an existing .vsix or .zip package.")
        extension_id = f"local.{source.stem}.{uuid.uuid4().hex[:6]}"
        target = self.root / extension_id
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / source.name)
        record = {
            "id": extension_id,
            "name": source.stem,
            "version": "local",
            "type": "local",
            "description": f"Installed from {source}",
            "permissions": ["trust.unverified"],
            "enabled": True,
            "path": str(target),
        }
        registry = self._registry()
        registry.setdefault("installed", []).append(record)
        registry.setdefault("enabled", {})[extension_id] = True
        self._save(registry)
        return record

    def remove(self, extension_id: str) -> dict[str, Any]:
        registry = self._registry()
        before = len(registry.get("installed", []))
        registry["installed"] = [
            item for item in registry.get("installed", []) if item.get("id") != extension_id
        ]
        registry.get("enabled", {}).pop(extension_id, None)
        self._save(registry)
        target = self.root / extension_id
        if target.exists():
            shutil.rmtree(target)
        return {"id": extension_id, "removed": len(registry["installed"]) < before}

    def open_marketplace(self) -> dict[str, Any]:
        if not webbrowser.open(self.marketplace_url):
            raise RuntimeError("Could not open the extension marketplace.")
        return {"opened": True, "url": self.marketplace_url}

    def search_open_vsx(self, query: str, size: int = 20, offset: int = 0) -> dict[str, Any]:
        url = (
            "https://open-vsx.org/api/-/search?"
            + urllib.parse.urlencode({"query": query, "size": max(1, min(size, 50)), "offset": max(0, offset)})
        )
        with self._open(url, 30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        results = []
        for item in payload.get("extensions", []):
            files = item.get("files") or {}
            results.append({
                "id": f"{item.get('namespace')}.{item.get('name')}",
                "namespace": item.get("namespace"),
                "name": item.get("name"),
                "displayName": item.get("displayName") or item.get("name"),
                "version": item.get("version"),
                "description": item.get("description") or "",
                "downloadCount": item.get("downloadCount", 0),
                "averageRating": item.get("averageRating"),
                "downloadUrl": files.get("download"),
                "sha256Url": files.get("sha256"),
                "iconUrl": files.get("icon"),
            })
        return {"extensions": results, "total": payload.get("totalSize", len(results))}

    def install_open_vsx(self, namespace: str, name: str, version: str | None = None) -> dict[str, Any]:
        metadata_url = f"https://open-vsx.org/api/{namespace}/{name}"
        if version:
            metadata_url += f"/{version}"
        with self._open(metadata_url, 30) as response:
            metadata = json.loads(response.read().decode("utf-8"))
        files = metadata.get("files") or {}
        download_url = files.get("download")
        if not download_url:
            raise RuntimeError("Open VSX did not provide a VSIX download URL.")
        with self._open(download_url, 120) as response:
            payload = response.read()
        expected = ""
        if files.get("sha256"):
            try:
                with self._open(files["sha256"], 30) as response:
                    expected = response.read().decode("utf-8").strip().split()[0].lower()
            except Exception:
                expected = ""
        actual = hashlib.sha256(payload).hexdigest()
        if expected and actual != expected:
            raise RuntimeError("Open VSX extension SHA256 verification failed.")
        extension_id = f"openvsx.{namespace}.{name}"
        target = self.root / extension_id
        target.mkdir(parents=True, exist_ok=True)
        vsix = target / f"{name}-{metadata.get('version', 'latest')}.vsix"
        vsix.write_bytes(payload)
        code = shutil.which("code.cmd") or shutil.which("code")
        installed_to_vscode = False
        if code:
            result = subprocess.run(
                [code, "--install-extension", str(vsix), "--force"],
                capture_output=True, text=True, timeout=120,
            )
            installed_to_vscode = result.returncode == 0
        record = {
            "id": extension_id,
            "name": metadata.get("displayName") or name,
            "version": metadata.get("version", "latest"),
            "type": "openvsx",
            "description": metadata.get("description") or "",
            "permissions": ["vscode.extensionHost"],
            "enabled": True,
            "path": str(target),
            "namespace": namespace,
            "sha256": actual,
            "installedToVSCode": installed_to_vscode,
        }
        registry = self._registry()
        registry["installed"] = [
            item for item in registry.get("installed", []) if item.get("id") != extension_id
        ] + [record]
        registry.setdefault("enabled", {})[extension_id] = True
        self._save(registry)
        return record
