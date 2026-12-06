"""ROS 2 workspace access and static Python/C++ graph extraction."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any


CODE_EXTENSIONS = {".py", ".cpp", ".cc", ".cxx", ".hpp", ".h"}
SKIP_PARTS = {".git", "build", "install", "log", "node_modules", ".venv", "__pycache__"}


class WorkspaceManager:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.settings_path = project_root / ".robotstudio" / "workspace.json"
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)

    def current(self) -> str | None:
        if self.settings_path.exists():
            try:
                return json.loads(self.settings_path.read_text(encoding="utf-8")).get("path")
            except Exception:
                return None
        return None

    def open(self, path: str) -> dict[str, Any]:
        root = Path(path).resolve()
        if not root.exists():
            raise FileNotFoundError(root)
        if not (root / "src").exists() and root.name != "src":
            raise ValueError("Selected directory is not a ROS 2 workspace with a src directory.")
        self.settings_path.write_text(
            json.dumps({"path": str(root)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {"path": str(root), "files": len(self.list_files(str(root)))}

    def list_files(self, path: str | None = None) -> list[dict[str, Any]]:
        root = Path(path or self.current() or "").resolve()
        if not root.exists():
            return []
        rows = []
        for file in root.rglob("*"):
            if not file.is_file() or any(part in SKIP_PARTS for part in file.parts):
                continue
            if file.suffix.lower() not in CODE_EXTENSIONS and file.name not in {"package.xml", "CMakeLists.txt"}:
                continue
            rows.append({
                "path": str(file),
                "relative": file.relative_to(root).as_posix(),
                "language": "python" if file.suffix.lower() == ".py" else "cpp" if file.suffix.lower() in {".cpp", ".cc", ".cxx", ".hpp", ".h"} else "xml",
                "size": file.stat().st_size,
            })
        return sorted(rows, key=lambda item: item["relative"])

    def read_file(self, path: str) -> dict[str, Any]:
        file = Path(path).resolve()
        return {
            "path": str(file),
            "content": file.read_text(encoding="utf-8", errors="replace"),
            "language": self._language(file),
        }

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        file = Path(path).resolve()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return {"path": str(file), "saved": True}

    @staticmethod
    def _language(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix == ".py":
            return "python"
        if suffix in {".cpp", ".cc", ".cxx", ".hpp", ".h"}:
            return "cpp"
        if path.name in {"CMakeLists.txt", "package.xml"} or suffix in {".xml", ".urdf", ".xacro", ".sdf", ".world"}:
            return "xml"
        if suffix in {".yaml", ".yml", ".rviz"}:
            return "yaml"
        if suffix == ".json":
            return "json"
        if suffix == ".md":
            return "markdown"
        if path.name == ".gitignore":
            return "text"
        return "plaintext"

    @staticmethod
    def _const_string(node: ast.AST | None, names: dict[str, str]) -> str:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return names.get(node.id, "")
        return ""

    def parse_python(self, content: str, source: str = "source.py") -> dict[str, Any]:
        tree = ast.parse(content, filename=source)
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        constants: dict[str, str] = {}
        ros_imports: dict[str, str] = {}
        for item in ast.walk(tree):
            if not isinstance(item, ast.ImportFrom) or not item.module:
                continue
            parts = item.module.split(".")
            if len(parts) < 2 or parts[-1] not in {"msg", "srv", "action"}:
                continue
            for imported in item.names:
                ros_imports[imported.asname or imported.name] = f"{parts[-2]}/{parts[-1]}/{imported.name}"
        class_node = "robotstudio_node"
        for item in ast.walk(tree):
            if isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                value = self._const_string(item.value, constants)
                if value:
                    constants[item.targets[0].id] = value
            if isinstance(item, ast.ClassDef) and any(
                isinstance(base, ast.Name) and "Node" in base.id for base in item.bases
            ):
                class_node = re.sub(r"(?<!^)(?=[A-Z])", "_", item.name).lower()
        for item in ast.walk(tree):
            if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Attribute):
                continue
            name = item.func.attr
            args = item.args
            if name in {"create_publisher", "create_subscription"} and len(args) >= 2:
                topic = self._const_string(args[1], constants) or f"/{class_node}/{len(nodes)}"
                node_type = "publisher" if name == "create_publisher" else "subscriber"
                ros_type = ""
                if args and isinstance(args[0], ast.Name):
                    ros_type = ros_imports.get(args[0].id, args[0].id)
                nodes.append({
                    "id": f"{node_type}_{len(nodes)}",
                    "type": node_type,
                    "label": f"{class_node} {name}",
                    "params": {"topic": topic, "rosType": ros_type},
                    "source": {"file": source, "line": item.lineno},
                })
            elif name in {"create_service", "create_client"} and len(args) >= 2:
                service = self._const_string(args[1], constants) or f"/{class_node}/service"
                nodes.append({
                    "id": f"service_{len(nodes)}",
                    "type": "service_server" if name == "create_service" else "service_client",
                    "label": f"{class_node} {name}",
                    "params": {
                        "service": service,
                        "rosType": (
                            ros_imports.get(args[0].id, args[0].id)
                            if args and isinstance(args[0], ast.Name)
                            else ""
                        ),
                    },
                    "source": {"file": source, "line": item.lineno},
                })
            elif name == "declare_parameter" and args:
                param = self._const_string(args[0], constants) or f"param_{len(nodes)}"
                nodes.append({
                    "id": f"parameter_{len(nodes)}",
                    "type": "parameter",
                    "label": param,
                    "params": {"name": param, "default": args[1].value if len(args) > 1 and isinstance(args[1], ast.Constant) else None},
                    "source": {"file": source, "line": item.lineno},
                })
        publishers = {node["params"].get("topic"): node for node in nodes if node["type"] == "publisher"}
        for subscriber in [node for node in nodes if node["type"] == "subscriber"]:
            publisher = publishers.get(subscriber["params"].get("topic"))
            if publisher:
                edges.append({
                    "id": f"edge_{publisher['id']}_{subscriber['id']}",
                    "from": publisher["id"],
                    "to": subscriber["id"],
                    "kind": "topic",
                })
        return {
            "version": 1,
            "name": f"{class_node}_graph",
            "nodes": nodes,
            "edges": edges,
            "warnings": [],
            "source": source,
        }

    def parse_cpp(self, content: str, source: str = "source.cpp") -> dict[str, Any]:
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        publisher_pattern = re.compile(
            r'create_publisher\s*<\s*([^>]+)\s*>\s*\(\s*"([^"]+)"', re.MULTILINE
        )
        subscriber_pattern = re.compile(
            r'create_subscription\s*<\s*([^>]+)\s*>\s*\(\s*"([^"]+)"', re.MULTILINE
        )
        for match in publisher_pattern.finditer(content):
            nodes.append({
                "id": f"publisher_{len(nodes)}",
                "type": "publisher",
                "label": match.group(2),
                "params": {"topic": match.group(2), "rosType": match.group(1).replace("::", "/")},
                "source": {"file": source, "line": content[:match.start()].count("\n") + 1},
            })
        for match in subscriber_pattern.finditer(content):
            nodes.append({
                "id": f"subscriber_{len(nodes)}",
                "type": "subscriber",
                "label": match.group(2),
                "params": {"topic": match.group(2), "rosType": match.group(1).replace("::", "/")},
                "source": {"file": source, "line": content[:match.start()].count("\n") + 1},
            })
        param_pattern = re.compile(r'declare_parameter(?:\s*<[^>]+>)?\s*\(\s*"([^"]+)"')
        for match in param_pattern.finditer(content):
            nodes.append({
                "id": f"parameter_{len(nodes)}",
                "type": "parameter",
                "label": match.group(1),
                "params": {"name": match.group(1)},
                "source": {"file": source, "line": content[:match.start()].count("\n") + 1},
            })
        publishers = {node["params"]["topic"]: node for node in nodes if node["type"] == "publisher"}
        for subscriber in [node for node in nodes if node["type"] == "subscriber"]:
            publisher = publishers.get(subscriber["params"]["topic"])
            if publisher:
                edges.append({"id": f"edge_{publisher['id']}_{subscriber['id']}", "from": publisher["id"], "to": subscriber["id"], "kind": "topic"})
        return {
            "version": 1,
            "name": "cpp_graph",
            "nodes": nodes,
            "edges": edges,
            "warnings": ["C++ dynamic names and macro-generated entities are represented only when statically visible."],
            "source": source,
        }

    def parse(self, content: str, language: str, source: str = "inline") -> dict[str, Any]:
        if language == "python":
            return self.parse_python(content, source)
        if language == "cpp":
            return self.parse_cpp(content, source)
        raise ValueError("language must be python or cpp")
