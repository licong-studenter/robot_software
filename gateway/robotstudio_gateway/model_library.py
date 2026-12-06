"""RobotStudio managed robot-model library."""

from __future__ import annotations

import base64
import mimetypes
import hashlib
import http.server
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .ros_env import build_ros_env, ros_root
from .build_support import prepare_resource_packages


MODEL_EXTENSIONS = {".urdf", ".xacro", ".sdf", ".mjcf"}
MESH_EXTENSIONS = {".dae", ".stl", ".obj", ".glb", ".gltf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "__pycache__", "build", "install", "log",
    ".pytest_cache", ".robotstudio", "release", "dist",
}
XACRO_NS = "{http://www.ros.org/wiki/xacro}"


def _now() -> float:
    return time.time()


def _stable_id(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:16]


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _read_json(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _license_status(license_name: str) -> str:
    value = (license_name or "").strip().lower()
    if value in {"", "todo", "unknown", "none"}:
        return "unknown"
    if "proprietary" in value or "commercial" in value:
        return "proprietary"
    return "known"


def _source_roots() -> list[Path]:
    configured = os.environ.get("ROBOTSTUDIO_MODEL_SOURCES")
    if configured:
        return [Path(p) for p in configured.split(os.pathsep) if p and Path(p).exists()]
    candidates = [
        Path(r"C:\Users\30697\Desktop\机器人软件"),
        Path(r"C:\dev\robotstudio_models"),
    ]
    return [p for p in candidates if p.exists()]


def _library_root() -> Path:
    configured = os.environ.get("ROBOTSTUDIO_LIBRARY_ROOT")
    return Path(configured) if configured else Path(r"C:\dev\robotstudio_library")


def _walk_files(root: Path, extensions: set[str] | None = None) -> list[Path]:
    files: list[Path] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        base = Path(current)
        for name in names:
            path = base / name
            if extensions is None or path.suffix.lower() in extensions:
                files.append(path)
    return files


def _asset_url(path: Path) -> str:
    resolved = path.resolve()
    if resolved.is_file():
        base = resolved.parent
        relative = resolved.name
    else:
        base = resolved
        relative = ""
    encoded = base64.urlsafe_b64encode(str(base).encode("utf-8")).decode("ascii")
    suffix = f"/{relative}" if relative else "/"
    return f"http://127.0.0.1:8766/asset/{encoded}{suffix}"


class ModelAssetServer:
    def __init__(self, library_root: Path, allowed_roots: list[Path]) -> None:
        self.library_root = library_root.resolve()
        self.allowed_roots = [root.resolve() for root in allowed_roots if root.exists()]
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _allowed(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except OSError:
            return False
        for root in [self.library_root, *self.allowed_roots]:
            try:
                resolved.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def start(self, port: int = 8766) -> None:
        if self._server:
            return
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if not self.path.startswith("/asset/"):
                    self.send_error(404)
                    return
                remainder = unquote(self.path[len("/asset/"):])
                encoded, _, relative = remainder.partition("/")
                try:
                    base = Path(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
                except Exception:
                    self.send_error(400)
                    return
                path = base / relative
                if not owner._allowed(path) or not path.is_file():
                    self.send_error(404)
                    return
                try:
                    payload = path.read_bytes()
                except OSError:
                    self.send_error(404)
                    return
                content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    return

            def log_message(self, *_args: Any) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="robotstudio-assets", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _safe_relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _files_under(files: list[Path], root: Path) -> list[Path]:
    root_text = str(root).rstrip("\\/") + os.sep
    return [path for path in files if str(path).startswith(root_text)]


class ModelLibrary:
    def __init__(self, project_root: Path, emit: Callable[[str, Any], None] | None = None) -> None:
        self.project_root = project_root
        self.emit = emit or (lambda _kind, _data: None)
        self.library_root = _library_root()
        self.library_root.mkdir(parents=True, exist_ok=True)
        self.blob_root = self.library_root / "blobs"
        self.model_root = self.library_root / "models"
        self.preview_root = self.library_root / "previews"
        self.export_root = self.library_root / "exports"
        self.ament_overlay = self.library_root / "ament_overlay"
        for path in (self.blob_root, self.model_root, self.preview_root, self.export_root, self.ament_overlay):
            path.mkdir(parents=True, exist_ok=True)
        self.db_path = self.library_root / "catalog.sqlite3"
        self._lock = threading.RLock()
        self._init_db()
        self._reconcile_seed_root()
        self.assets = ModelAssetServer(self.library_root, _source_roots())

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _init_db(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS models (
                  id TEXT PRIMARY KEY,
                  name TEXT NOT NULL,
                  package_name TEXT,
                  manufacturer TEXT,
                  category TEXT NOT NULL,
                  kind TEXT NOT NULL,
                  source_id TEXT NOT NULL,
                  source_path TEXT NOT NULL,
                  managed_path TEXT,
                  version TEXT,
                  license TEXT,
                  license_status TEXT NOT NULL,
                  maintainer TEXT,
                  description TEXT,
                  readme TEXT,
                  git_commit TEXT,
                  content_hash TEXT,
                  entrypoints_json TEXT NOT NULL DEFAULT '[]',
                  variants_json TEXT NOT NULL DEFAULT '[]',
                  stats_json TEXT NOT NULL DEFAULT '{}',
                  validation_json TEXT NOT NULL DEFAULT '{}',
                  thumbnail_path TEXT,
                  tags_json TEXT NOT NULL DEFAULT '[]',
                  favorite INTEGER NOT NULL DEFAULT 0,
                  status TEXT NOT NULL DEFAULT 'available',
                  created_at REAL NOT NULL,
                  updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_files (
                  model_id TEXT NOT NULL,
                  relpath TEXT NOT NULL,
                  sha256 TEXT,
                  size INTEGER NOT NULL,
                  original_path TEXT NOT NULL,
                  managed_path TEXT,
                  kind TEXT,
                  PRIMARY KEY(model_id, relpath),
                  FOREIGN KEY(model_id) REFERENCES models(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS model_sources (
                  id TEXT PRIMARY KEY,
                  path TEXT NOT NULL,
                  git_remote TEXT,
                  git_commit TEXT,
                  updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS library_meta (
                  key TEXT PRIMARY KEY,
                  value TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS models_fts USING fts5(
                  id UNINDEXED, name, manufacturer, category, description, tags
                );
                CREATE INDEX IF NOT EXISTS idx_models_category ON models(category);
                CREATE INDEX IF NOT EXISTS idx_models_status ON models(status);
                CREATE INDEX IF NOT EXISTS idx_models_favorite ON models(favorite);
                """
            )
        self._reconcile_seed_root()

    def _reconcile_seed_root(self) -> None:
        """Invalidate seed model paths when an installed app moves to a new directory."""
        current_seed = os.environ.get("ROBOTSTUDIO_MODEL_SEED")
        if not current_seed:
            return
        current_seed = str(Path(current_seed).resolve())
        with self._lock, self._connect() as db:
            previous = db.execute(
                "SELECT value FROM library_meta WHERE key='seed_root'"
            ).fetchone()
            previous_root = previous["value"] if previous else ""
            if previous_root == current_seed:
                return
            stale_ids = [
                row["id"] for row in db.execute(
                    "SELECT id FROM models WHERE source_path LIKE '%model-seed%'"
                ).fetchall()
            ]
            for model_id in stale_ids:
                db.execute("DELETE FROM model_files WHERE model_id=?", (model_id,))
                db.execute("DELETE FROM models_fts WHERE id=?", (model_id,))
                db.execute("DELETE FROM models WHERE id=?", (model_id,))
            overlay_share = self.ament_overlay / "share"
            if overlay_share.exists():
                shutil.rmtree(overlay_share, ignore_errors=True)
            db.execute(
                "INSERT INTO library_meta(key,value) VALUES('seed_root',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (current_seed,),
            )

    def _upsert_source(self, root: Path) -> str:
        source_id = _stable_id(str(root.resolve()))
        remote = ""
        commit = ""
        if (root / ".git").exists() or (root.parent / ".git").exists():
            git_root = root
            while git_root.parent != git_root and not (git_root / ".git").exists():
                git_root = git_root.parent
            try:
                remote = subprocess.run(
                    ["git", "-C", str(git_root), "remote", "get-url", "origin"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                ).stdout.strip()
                commit = subprocess.run(
                    ["git", "-C", str(git_root), "rev-parse", "HEAD"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                ).stdout.strip()
            except Exception:
                pass
        with self._connect() as db:
            db.execute(
                "INSERT INTO model_sources(id,path,git_remote,git_commit,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET path=excluded.path, git_remote=excluded.git_remote, "
                "git_commit=excluded.git_commit, updated_at=excluded.updated_at",
                (source_id, str(root), remote, commit, _now()),
            )
        return source_id

    @staticmethod
    def _parse_package_xml(path: Path) -> dict[str, Any]:
        result: dict[str, Any] = {
            "name": path.parent.name,
            "version": "",
            "license": "",
            "maintainer": "",
            "description": "",
            "dependencies": [],
        }
        try:
            tree = ET.parse(path)
            root = tree.getroot()
            result["name"] = (root.findtext("name") or path.parent.name).strip()
            result["version"] = (root.findtext("version") or "").strip()
            result["license"] = (root.findtext("license") or "").strip()
            maintainer = root.find("maintainer")
            if maintainer is not None:
                result["maintainer"] = (maintainer.text or "").strip()
            result["description"] = (root.findtext("description") or "").strip()
            dependencies = []
            for tag in ("depend", "build_depend", "exec_depend"):
                dependencies.extend((node.text or "").strip() for node in root.findall(tag))
            result["dependencies"] = sorted(set(d for d in dependencies if d))
        except Exception:
            pass
        return result

    @staticmethod
    def _xacro_args(path: Path) -> list[dict[str, str]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        pattern = re.compile(
            r"<xacro:arg\s+name=[\"']([^\"']+)[\"'](?:\s+default=[\"']([^\"']*)[\"'])?",
            re.IGNORECASE,
        )
        return [{"name": match.group(1), "default": match.group(2) or ""} for match in pattern.finditer(text)]

    @staticmethod
    def _readme_summary(package_root: Path) -> tuple[str, str | None]:
        for name in ("README.md", "README.rst", "README"):
            path = package_root / name
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            title = next((line.lstrip("# ").strip() for line in lines if not line.startswith("![")), "")
            body = "\n".join(lines[:80])
            return title, body
        return "", None

    @staticmethod
    def _category_for(path: Path, source_root: Path, package_name: str) -> tuple[str, str]:
        relative = _safe_relative(path, source_root).lower()
        if "robot_descriptions" in relative:
            if "/humanoid/" in relative:
                return "humanoid", "robot"
            if "/manipulator/" in relative:
                return "manipulator", "robot"
            if "/quadruped/" in relative:
                return "quadruped", "robot"
            if "/common/" in relative:
                return "component", "component"
        if "easynav_playgrounds" in relative:
            if "worlds" in package_name or "/worlds/" in relative:
                return "scene", "scene"
            if "description" in package_name:
                return "mobile-platform", "robot"
            return "test-fixture", "fixture"
        if "gazebo_ros_l515" in relative or "realsense" in package_name:
            return "sensor", "component"
        if "gz_ros2_control" in relative:
            return "test-fixture", "fixture"
        if "moveit2" in relative or "navigation2" in relative:
            return "test-fixture", "fixture"
        return "generic", "model"

    @staticmethod
    def _manufacturer_for(path: Path, source_root: Path, package_name: str) -> str:
        relative_parts = list(path.relative_to(source_root).parts)
        category_index = next(
            (i for i, part in enumerate(relative_parts) if part.lower() in {
                "humanoid", "manipulator", "quadruped", "common", "playgrounds",
            }),
            -1,
        )
        if category_index >= 0 and category_index + 1 < len(relative_parts) - 1:
            candidate = relative_parts[category_index + 1]
            if candidate.lower() not in {"agibot", "airbot", "astribot"} or candidate:
                return candidate
        prefixes = re.split(r"[_-]", package_name)
        return prefixes[0].capitalize() if prefixes else "Unknown"

    @staticmethod
    def _find_thumbnail(package_root: Path, images: list[Path], package_name: str) -> str | None:
        local = [p for p in images if str(p).startswith(str(package_root))]
        if local:
            return str(sorted(local, key=lambda p: (len(p.name), p.name))[0])
        candidates = []
        normalized = package_name.replace("_description", "").lower()
        tokens = [part for part in normalized.split("_") if len(part) > 2]
        for image in images:
            score = 0
            lowered = image.stem.lower()
            if normalized in lowered:
                score += 10
            if any(part in lowered for part in tokens):
                score += 3
            if score == 0:
                continue
            if ".images" in image.parts:
                score += 2
            candidates.append((score, image))
        return str(sorted(candidates, key=lambda item: (-item[0], len(item[1].name)))[0][1]) if candidates else None

    @staticmethod
    def _entrypoints(package_root: Path, all_files: list[Path]) -> list[str]:
        files = [
            p for p in _files_under(all_files, package_root)
            if p.suffix.lower() in MODEL_EXTENSIONS
        ]
        def rank(path: Path) -> tuple[int, int, str]:
            relative = path.as_posix().lower()
            score = 0
            if relative.endswith("/robot.xacro") or relative.endswith("/robot.urdf"):
                score -= 20
            if "/xacro/" in relative:
                score -= 5
            if "/urdf/" in relative:
                score -= 3
            if path.suffix.lower() in {".urdf", ".xacro"}:
                score -= 2
            return score, len(relative), relative
        return [str(p.relative_to(package_root)) for p in sorted(files, key=rank)]

    def _blob_for(self, source: Path) -> tuple[str, Path, int]:
        digest = hashlib.sha256()
        size = 0
        with source.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        sha = digest.hexdigest()
        blob = self.blob_root / sha[:2] / sha
        if not blob.exists():
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, blob)
        return sha, blob, size

    def _materialize(
        self,
        model_id: str,
        package_root: Path,
        copy_assets: bool,
        all_files: list[Path],
    ) -> tuple[str | None, str | None, list[dict[str, Any]]]:
        if not copy_assets:
            return None, None, []
        target_root = self.model_root / model_id
        target_root.mkdir(parents=True, exist_ok=True)
        manifest: list[dict[str, Any]] = []
        model_digest = hashlib.sha256()
        for source in _files_under(all_files, package_root):
            relative = source.relative_to(package_root)
            if any(part in SKIP_DIRS for part in relative.parts):
                continue
            sha, blob, size = self._blob_for(source)
            destination = target_root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                destination.unlink()
            try:
                os.link(blob, destination)
            except OSError:
                shutil.copy2(blob, destination)
            model_digest.update(relative.as_posix().encode("utf-8"))
            model_digest.update(sha.encode("ascii"))
            manifest.append({
                "relpath": relative.as_posix(),
                "sha256": sha,
                "size": size,
                "original_path": str(source),
                "managed_path": str(destination),
                "kind": source.suffix.lower().lstrip(".") or "file",
            })
        return str(target_root), model_digest.hexdigest(), manifest

    def _upsert_model(self, record: dict[str, Any], files: list[dict[str, Any]]) -> None:
        with self._lock, self._connect() as db:
            db.execute(
                """
                INSERT INTO models (
                  id,name,package_name,manufacturer,category,kind,source_id,source_path,
                  managed_path,version,license,license_status,maintainer,description,readme,
                  git_commit,content_hash,entrypoints_json,variants_json,stats_json,
                  validation_json,thumbnail_path,tags_json,favorite,status,created_at,updated_at
                ) VALUES (
                  :id,:name,:package_name,:manufacturer,:category,:kind,:source_id,:source_path,
                  :managed_path,:version,:license,:license_status,:maintainer,:description,:readme,
                  :git_commit,:content_hash,:entrypoints_json,:variants_json,:stats_json,
                  :validation_json,:thumbnail_path,:tags_json,:favorite,:status,:created_at,:updated_at
                )
                ON CONFLICT(id) DO UPDATE SET
                  name=excluded.name, package_name=excluded.package_name,
                  manufacturer=excluded.manufacturer, category=excluded.category, kind=excluded.kind,
                  source_path=excluded.source_path, managed_path=COALESCE(excluded.managed_path,models.managed_path),
                  version=excluded.version, license=excluded.license, license_status=excluded.license_status,
                  maintainer=excluded.maintainer, description=excluded.description, readme=excluded.readme,
                  git_commit=excluded.git_commit, content_hash=COALESCE(excluded.content_hash,models.content_hash),
                  entrypoints_json=excluded.entrypoints_json, variants_json=excluded.variants_json,
                  stats_json=CASE WHEN models.validation_json != '{}' THEN models.stats_json ELSE excluded.stats_json END,
                  validation_json=CASE WHEN models.validation_json != '{}' THEN models.validation_json ELSE excluded.validation_json END,
                  thumbnail_path=COALESCE(excluded.thumbnail_path,models.thumbnail_path),
                  tags_json=excluded.tags_json, status=excluded.status, updated_at=excluded.updated_at
                """,
                record,
            )
            db.execute("DELETE FROM model_files WHERE model_id=?", (record["id"],))
            db.executemany(
                "INSERT INTO model_files(model_id,relpath,sha256,size,original_path,managed_path,kind) "
                "VALUES(?,?,?,?,?,?,?)",
                [
                    (record["id"], file["relpath"], file["sha256"], file["size"],
                     file["original_path"], file["managed_path"], file["kind"])
                    for file in files
                ],
            )
            db.execute("DELETE FROM models_fts WHERE id=?", (record["id"],))
            db.execute(
                "INSERT INTO models_fts(id,name,manufacturer,category,description,tags) VALUES(?,?,?,?,?,?)",
                (record["id"], record["name"], record["manufacturer"], record["category"],
                 record["description"], record["tags_json"]),
            )

    def _build_package_record(
        self,
        package_xml: Path,
        source_root: Path,
        source_id: str,
        copy_assets: bool,
        all_files: list[Path],
        images: list[Path],
        source_git_commit: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        package_root = package_xml.parent
        metadata = self._parse_package_xml(package_xml)
        package_name = metadata["name"]
        category, kind = self._category_for(package_root, source_root, package_name)
        manufacturer = self._manufacturer_for(package_root, source_root, package_name)
        readme_title, readme = self._readme_summary(package_root)
        entrypoints = self._entrypoints(package_root, all_files)
        primary = entrypoints[0] if entrypoints else None
        variants = self._xacro_args(package_root / primary) if primary and primary.endswith((".xacro", ".xacro.urdf")) else []
        model_id = _stable_id(str(package_root.resolve()))
        managed_path, content_hash, files = self._materialize(
            model_id, package_root, copy_assets, all_files
        )
        if not managed_path:
            existing_managed = self.model_root / model_id
            if existing_managed.exists():
                managed_path = str(existing_managed)
        thumbnail = self._find_thumbnail(package_root, images, package_name)
        if thumbnail and managed_path:
            source_thumb = Path(thumbnail)
            cached_thumb = self.preview_root / "thumbnails" / f"{model_id}{source_thumb.suffix.lower()}"
            cached_thumb.parent.mkdir(parents=True, exist_ok=True)
            if not cached_thumb.exists():
                shutil.copy2(source_thumb, cached_thumb)
            thumbnail = str(cached_thumb)
        description = metadata["description"] or readme_title
        display_name = readme_title or package_name.replace("_description", "").replace("_", " ").title()
        git_commit = source_git_commit
        return {
            "id": model_id,
            "name": display_name,
            "package_name": package_name,
            "manufacturer": manufacturer,
            "category": category,
            "kind": kind,
            "source_id": source_id,
            "source_path": str(package_root),
            "managed_path": managed_path,
            "version": metadata["version"],
            "license": metadata["license"],
            "license_status": _license_status(metadata["license"]),
            "maintainer": metadata["maintainer"],
            "description": description,
            "readme": readme,
            "git_commit": git_commit,
            "content_hash": content_hash,
            "entrypoints_json": _json(entrypoints),
            "variants_json": _json(variants),
            "stats_json": _json({
                "files": len(files) if files else len(_files_under(all_files, package_root)),
                "meshes": len([
                    p for p in _files_under(all_files, package_root)
                    if p.suffix.lower() in MESH_EXTENSIONS
                ]),
                "modelFiles": len(entrypoints),
                "dependencies": metadata["dependencies"],
            }),
            "validation_json": _json({}),
            "thumbnail_path": thumbnail,
            "tags_json": _json([]),
            "favorite": 0,
            "status": "available",
            "created_at": _now(),
            "updated_at": _now(),
        }, files

    def _missing_submodules(self, source_root: Path, source_id: str) -> list[dict[str, Any]]:
        gitmodules = source_root / ".gitmodules"
        if not gitmodules.exists():
            return []
        try:
            output = subprocess.run(
                ["git", "-C", str(source_root), "submodule", "status"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            ).stdout
        except Exception:
            return []
        records = []
        for line in output.splitlines():
            if not line or not line.startswith("-"):
                continue
            parts = line[1:].split(maxsplit=1)
            if len(parts) < 2:
                continue
            commit, relative = parts
            path = source_root / relative
            model_id = _stable_id(f"submodule:{path.resolve()}")
            name = path.name.replace("_description", "").replace("_", " ").title()
            category = "quadruped" if relative.startswith("quadruped") else (
                "manipulator" if relative.startswith("manipulator") else "humanoid"
            )
            records.append({
                "id": model_id,
                "name": name,
                "package_name": path.name,
                "manufacturer": path.parent.name,
                "category": category,
                "kind": "robot",
                "source_id": source_id,
                "source_path": str(path),
                "managed_path": None,
                "version": commit[:8],
                "license": "",
                "license_status": "unknown",
                "maintainer": "",
                "description": "Submodule is not initialized. Synchronize it to make this model available.",
                "readme": None,
                "git_commit": commit,
                "content_hash": None,
                "entrypoints_json": _json([]),
                "variants_json": _json([]),
                "stats_json": _json({}),
                "validation_json": _json({
                    "valid": False,
                    "errors": ["Git submodule is not initialized."],
                }),
                "thumbnail_path": None,
                "tags_json": _json(["missing-submodule"]),
                "favorite": 0,
                "status": "missing-submodule",
                "created_at": _now(),
                "updated_at": _now(),
            })
        return records

    def scan(self, source_roots: list[str] | None = None, copy_assets: bool = False) -> dict[str, Any]:
        roots = [Path(p) for p in source_roots] if source_roots else _source_roots()
        roots = [p for p in roots if p.exists()]
        started = _now()
        total = 0
        packages = 0
        missing = 0
        seen_paths: set[str] = set()
        for root in roots:
            source_id = self._upsert_source(root)
            all_files = _walk_files(root)
            package_files = [path for path in all_files if path.name == "package.xml"]
            images = [path for path in all_files if path.suffix.lower() in IMAGE_EXTENSIONS]
            source_git_commit = ""
            if (root / ".git").exists():
                try:
                    source_git_commit = subprocess.run(
                        ["git", "-C", str(root), "rev-parse", "HEAD"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                    ).stdout.strip()
                except Exception:
                    pass
            for package_xml in package_files:
                record, files = self._build_package_record(
                    package_xml,
                    root,
                    source_id,
                    copy_assets,
                    all_files,
                    images,
                    source_git_commit,
                )
                self._upsert_model(record, files)
                seen_paths.add(record["source_path"])
                packages += 1
                total += 1
            submodule_roots = {path.parent for path in all_files if path.name == ".gitmodules"}
            active_missing_paths: set[str] = set()
            for submodule_root in submodule_roots:
                for missing_record in self._missing_submodules(submodule_root, source_id):
                    if missing_record["source_path"] in seen_paths:
                        continue
                    self._upsert_model(missing_record, [])
                    active_missing_paths.add(missing_record["source_path"])
                    missing += 1
                    total += 1
            with self._connect() as db:
                stale = db.execute(
                    "SELECT id,source_path FROM models WHERE status='missing-submodule'"
                ).fetchall()
                for row in stale:
                    path_text = row["source_path"]
                    if str(path_text).startswith(str(root)) and path_text not in active_missing_paths:
                        db.execute("DELETE FROM models WHERE id=?", (row["id"],))
                        db.execute("DELETE FROM models_fts WHERE id=?", (row["id"],))
            for model_file in (path for path in all_files if path.suffix.lower() in MODEL_EXTENSIONS):
                if any(str(model_file).startswith(str(Path(path))) for path in seen_paths):
                    continue
                try:
                    package_root = next(
                        (parent for parent in model_file.parents if (parent / "package.xml").exists()),
                        None,
                    )
                except Exception:
                    package_root = None
                if package_root is not None:
                    continue
                model_id = _stable_id(str(model_file.resolve()))
                relative = model_file.relative_to(root)
                managed_path, content_hash, files = self._materialize(
                    model_id, model_file.parent, copy_assets, all_files
                )
                record = {
                    "id": model_id,
                    "name": model_file.stem.replace("_", " ").title(),
                    "package_name": "",
                    "manufacturer": root.name,
                    "category": "generic",
                    "kind": "model",
                    "source_id": source_id,
                    "source_path": str(model_file.parent),
                    "managed_path": managed_path,
                    "version": "",
                    "license": "",
                    "license_status": "unknown",
                    "maintainer": "",
                    "description": f"Standalone {model_file.suffix.upper()} asset",
                    "readme": None,
                    "git_commit": "",
                    "content_hash": content_hash,
                    "entrypoints_json": _json([model_file.name]),
                    "variants_json": _json([]),
                    "stats_json": _json({"files": 1}),
                    "validation_json": _json({}),
                    "thumbnail_path": None,
                    "tags_json": _json([relative.as_posix()]),
                    "favorite": 0,
                    "status": "available",
                    "created_at": _now(),
                    "updated_at": _now(),
                }
                self._upsert_model(record, files)
                total += 1
        result = {
            "roots": [str(root) for root in roots],
            "libraryRoot": str(self.library_root),
            "models": total,
            "packages": packages,
            "missingSubmodules": missing,
            "copyAssets": copy_assets,
            "elapsedSeconds": round(_now() - started, 2),
        }
        self.emit("models.scan.complete", result)
        return result

    def _row_to_model(self, row: sqlite3.Row, include_files: bool = True) -> dict[str, Any]:
        model = {
            **dict(row),
            "entrypoints": _read_json(row["entrypoints_json"], []),
            "variants": _read_json(row["variants_json"], []),
            "stats": _read_json(row["stats_json"], {}),
            "validation": _read_json(row["validation_json"], {}),
            "tags": _read_json(row["tags_json"], []),
            "favorite": bool(row["favorite"]),
            "thumbnailUrl": _asset_url(Path(row["thumbnail_path"])) if row["thumbnail_path"] else None,
        }
        if include_files:
            with self._connect() as db:
                files = db.execute(
                    "SELECT relpath,sha256,size,original_path,managed_path,kind "
                    "FROM model_files WHERE model_id=? ORDER BY relpath",
                    (row["id"],),
                ).fetchall()
            model["files"] = [dict(file) for file in files]
        return model

    def list_models(
        self,
        query: str = "",
        category: str | None = None,
        manufacturer: str | None = None,
        status: str | None = None,
        favorite: bool | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        clauses = []
        params: list[Any] = []
        if query:
            clauses.append("id IN (SELECT id FROM models_fts WHERE models_fts MATCH ?)")
            params.append(query.replace('"', '""') + "*")
        if category:
            clauses.append("category=?")
            params.append(category)
        if manufacturer:
            clauses.append("manufacturer=?")
            params.append(manufacturer)
        if status:
            clauses.append("status=?")
            params.append(status)
        if favorite is not None:
            clauses.append("favorite=?")
            params.append(1 if favorite else 0)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.append(max(1, min(int(limit), 1000)))
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM models" + where + (
                    " ORDER BY CASE WHEN validation_json LIKE '%\"valid\":true%' THEN 0 ELSE 1 END, "
                    "CASE kind WHEN 'robot' THEN 0 WHEN 'component' THEN 1 "
                    "WHEN 'scene' THEN 2 WHEN 'fixture' THEN 3 ELSE 4 END, "
                    "favorite DESC, category, name LIMIT ?"
                ),
                params,
            ).fetchall()
            categories = db.execute("SELECT category, COUNT(*) count FROM models GROUP BY category ORDER BY category").fetchall()
            manufacturers = db.execute("SELECT manufacturer, COUNT(*) count FROM models GROUP BY manufacturer ORDER BY manufacturer").fetchall()
        return {
            "models": [self._row_to_model(row, include_files=False) for row in rows],
            "categories": [dict(row) for row in categories],
            "manufacturers": [dict(row) for row in manufacturers],
            "total": len(rows),
            "libraryRoot": str(self.library_root),
        }

    def get_model(self, model_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown model: {model_id}")
        return self._row_to_model(row)

    def update_model(self, model_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "name", "manufacturer", "category", "license", "license_status", "maintainer",
            "description", "thumbnail_path", "favorite", "tags_json",
        }
        fields = {key: value for key, value in patch.items() if key in allowed}
        if "tags" in patch and "tags_json" not in fields:
            fields["tags_json"] = _json(patch["tags"])
        if not fields:
            return self.get_model(model_id)
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{key}=?" for key in fields)
        with self._connect() as db:
            db.execute(f"UPDATE models SET {assignments} WHERE id=?", [*fields.values(), model_id])
            row = db.execute("SELECT name,manufacturer,category,description,tags_json FROM models WHERE id=?", (model_id,)).fetchone()
            if row:
                db.execute("DELETE FROM models_fts WHERE id=?", (model_id,))
                db.execute(
                    "INSERT INTO models_fts(id,name,manufacturer,category,description,tags) VALUES(?,?,?,?,?,?)",
                    (model_id, row["name"], row["manufacturer"], row["category"],
                     row["description"], row["tags_json"]),
                )
        return self.get_model(model_id)

    def toggle_favorite(self, model_id: str, favorite: bool | None = None) -> dict[str, Any]:
        model = self.get_model(model_id)
        value = (not model["favorite"]) if favorite is None else bool(favorite)
        return self.update_model(model_id, {"favorite": 1 if value else 0})

    def _package_mappings(self) -> dict[str, str]:
        mappings: dict[str, str] = {}
        with self._connect() as db:
            rows = db.execute("SELECT package_name,source_path,managed_path FROM models WHERE package_name != ''").fetchall()
        for row in rows:
            root = row["managed_path"] or row["source_path"]
            if root and Path(root).exists():
                mappings[row["package_name"]] = root
        return mappings

    def _ensure_ament_overlay(self, mappings: dict[str, str]) -> Path:
        share_root = self.ament_overlay / "share"
        resource_root = share_root / "ament_index" / "resource_index" / "packages"
        resource_root.mkdir(parents=True, exist_ok=True)
        for package, source in mappings.items():
            source_path = Path(source)
            if not source_path.exists():
                continue
            resource = resource_root / package
            if not resource.exists():
                resource.write_text("", encoding="utf-8")
            link = share_root / package
            if os.path.lexists(link):
                try:
                    if link.resolve() == source_path.resolve():
                        continue
                except OSError:
                    pass
                try:
                    os.rmdir(link)
                except OSError:
                    shutil.rmtree(link, ignore_errors=True)
            try:
                if os.name == "nt":
                    result = subprocess.run(
                        ["cmd", "/c", "mklink", "/J", str(link), str(source_path)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                    )
                    if result.returncode != 0:
                        raise OSError(result.stderr or result.stdout)
                else:
                    os.symlink(source_path, link, target_is_directory=True)
            except Exception:
                # Fallback for restricted environments: copy package metadata only.
                if not os.path.lexists(link):
                    link.mkdir(parents=True, exist_ok=True)
        return self.ament_overlay

    def _entrypoint(self, model: dict[str, Any], entrypoint: str | None = None) -> Path:
        root = Path(model["managed_path"] or model["source_path"])
        if entrypoint:
            path = root / entrypoint
            if not path.exists():
                raise FileNotFoundError(path)
            return path
        if not model["entrypoints"]:
            raise FileNotFoundError("Model has no URDF/Xacro entrypoint")
        return root / model["entrypoints"][0]

    def expand_urdf(
        self,
        model_id: str,
        entrypoint: str | None = None,
        xacro_args: dict[str, str] | None = None,
    ) -> tuple[str, Path]:
        model = self.get_model(model_id)
        path = self._entrypoint(model, entrypoint)
        root = Path(model["managed_path"] or model["source_path"])
        if path.suffix.lower() == ".xacro" or path.name.endswith(".urdf.xacro"):
            try:
                import xacro
            except ImportError as exc:
                raise RuntimeError(
                    "xacro is not installed in the ROS environment. Run: python -m pip install xacro"
                ) from exc
            mappings = self._package_mappings()
            mappings[model["package_name"] or root.name] = str(root)
            overlay = self._ensure_ament_overlay(mappings)
            old_prefix = os.environ.get("AMENT_PREFIX_PATH", "")
            old_colcon = os.environ.get("COLCON_PREFIX_PATH", "")
            os.environ["AMENT_PREFIX_PATH"] = os.pathsep.join(
                [str(overlay), str(ros_root()), old_prefix]
            )
            os.environ["COLCON_PREFIX_PATH"] = os.pathsep.join(
                [str(overlay), str(ros_root()), old_colcon]
            )
            try:
                doc = xacro.process_file(str(path), mappings=mappings, xacro_args=xacro_args or {})
            finally:
                os.environ["AMENT_PREFIX_PATH"] = old_prefix
                os.environ["COLCON_PREFIX_PATH"] = old_colcon
            return doc.toprettyxml(indent="  "), root
        return path.read_text(encoding="utf-8", errors="replace"), root

    def validate(self, model_id: str, entrypoint: str | None = None, xacro_args: dict[str, str] | None = None) -> dict[str, Any]:
        errors: list[str] = []
        warnings: list[str] = []
        report: dict[str, Any] = {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "checkedAt": _now(),
        }
        try:
            urdf, root = self.expand_urdf(model_id, entrypoint, xacro_args)
        except Exception as exc:
            errors.append(str(exc))
            report["validation"] = {"xacro": False}
            self._save_validation(model_id, report)
            return report
        report["validation"] = {"xacro": True}
        try:
            robot = ET.fromstring(urdf)
        except ET.ParseError as exc:
            errors.append(f"Invalid URDF XML: {exc}")
            self._save_validation(model_id, report)
            return report
        links = robot.findall("link")
        joints = robot.findall("joint")
        link_names = [link.attrib.get("name", "") for link in links]
        joint_names = [joint.attrib.get("name", "") for joint in joints]
        if len(link_names) != len(set(link_names)):
            errors.append("Duplicate link names.")
        if len(joint_names) != len(set(joint_names)):
            errors.append("Duplicate joint names.")
        if not links:
            errors.append("URDF contains no links.")
        child_map: dict[str, str] = {}
        parent_map: dict[str, str] = {}
        for joint in joints:
            parent = joint.find("parent")
            child = joint.find("child")
            if parent is None or child is None:
                errors.append(f"Joint {joint.attrib.get('name', '?')} is missing parent or child.")
                continue
            parent_name = parent.attrib.get("link", "")
            child_name = child.attrib.get("link", "")
            child_map[child_name] = parent_name
            parent_map[parent_name] = child_name
        roots = [name for name in link_names if name not in child_map]
        if len(roots) != 1:
            warnings.append(f"Expected one root link, found {len(roots)}: {', '.join(roots[:5])}")
        cycles = []
        for name in link_names:
            seen = set()
            current = name
            while current in child_map:
                if current in seen:
                    cycles.append(name)
                    break
                seen.add(current)
                current = child_map[current]
        if cycles:
            errors.append(f"Joint cycles detected around: {', '.join(sorted(set(cycles))[:5])}")
        movable = [j for j in joints if j.attrib.get("type") not in {"fixed", "floating"}]
        missing_meshes = []
        mesh_refs = []
        for node in robot.findall(".//mesh"):
            filename = node.attrib.get("filename", "")
            if not filename:
                continue
            mesh_refs.append(filename)
            resolved = self._resolve_mesh(filename, root)
            if resolved is None:
                missing_meshes.append(filename)
        if missing_meshes:
            errors.append(f"{len(missing_meshes)} mesh files are missing.")
        missing_inertial = [link.attrib.get("name", "") for link in links if link.find("inertial") is None]
        missing_collision = [link.attrib.get("name", "") for link in links if link.find("collision") is None]
        if missing_inertial:
            warnings.append(f"{len(missing_inertial)} links have no inertial data.")
        if missing_collision:
            warnings.append(f"{len(missing_collision)} links have no collision geometry.")
        report.update({
            "valid": not errors,
            "stats": {
                "links": len(links),
                "joints": len(joints),
                "dof": len(movable),
                "jointTypes": {kind: sum(1 for j in joints if j.attrib.get("type") == kind)
                               for kind in sorted({j.attrib.get("type", "") for j in joints})},
                "rootLinks": roots,
                "meshes": len(mesh_refs),
                "missingMeshes": missing_meshes[:50],
                "missingInertial": missing_inertial[:50],
                "missingCollision": missing_collision[:50],
                "sensorLinks": [name for name in link_names if any(
                    token in name.lower() for token in ("camera", "lidar", "laser", "imu", "gps", "sonar")
                )],
            },
        })
        check_path = Path(tempfile.gettempdir()) / f"robotstudio_{model_id}.urdf"
        check_path.write_text(urdf, encoding="utf-8")
        check_urdf = Path(ros_root()) / "bin" / "check_urdf.exe"
        if check_urdf.exists():
            try:
                proc = subprocess.run(
                    [str(check_urdf), str(check_path)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=30, env=build_ros_env(),
                )
                report["validation"]["checkUrdf"] = proc.returncode == 0
                report["checkUrdfOutput"] = (proc.stdout + proc.stderr).strip()[:12000]
                if proc.returncode != 0:
                    errors.append("check_urdf rejected the expanded model.")
                    report["valid"] = False
            except Exception as exc:
                warnings.append(f"check_urdf failed to run: {exc}")
        mappings = self._package_mappings()
        mappings[model_id] = str(root)
        try:
            import mujoco
            sim_path = self._prepare_sim_model(model_id, urdf, root, mappings)
            model = mujoco.MjModel.from_xml_path(str(sim_path))
            report["validation"]["mujoco"] = True
            report["mujoco"] = {"nq": model.nq, "nv": model.nv, "nu": model.nu, "njnt": model.njnt}
        except Exception as exc:
            report["validation"]["mujoco"] = False
            warnings.append(f"MuJoCo compile failed: {exc}")
        self._save_validation(model_id, report)
        self.emit("models.validate.complete", {"modelId": model_id, "valid": report["valid"]})
        return report

    @staticmethod
    def _rewrite_package_uris(urdf: str, mappings: dict[str, str]) -> str:
        def replace(match: re.Match[str]) -> str:
            package = match.group(1)
            relative = match.group(2)
            root = mappings.get(package)
            if not root:
                return match.group(0)
            path = (Path(root) / relative).resolve()
            return path.as_posix()

        return re.sub(r"package://([^/\s]+)/([^\"'\s<>]+)", replace, urdf)

    def _prepare_sim_urdf(
        self,
        model_id: str,
        urdf: str,
        fallback_root: Path,
        mappings: dict[str, str],
    ) -> Path:
        cache = self.preview_root / "sim" / model_id
        assets = cache / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        robot = ET.fromstring(urdf)
        for mesh in robot.findall(".//mesh"):
            filename = mesh.attrib.get("filename", "")
            resolved = self._resolve_render_mesh(filename, fallback_root, mappings)
            if resolved is None:
                continue
            digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
            destination = self._prepare_mujoco_mesh(resolved, assets, digest)
            if destination is None:
                continue
            mesh.set("filename", f"assets/{destination.name}")
        path = cache / "model.urdf"
        path.write_text(ET.tostring(robot, encoding="unicode"), encoding="utf-8")
        return path

    def _prepare_sim_model(
        self,
        model_id: str,
        urdf: str,
        fallback_root: Path,
        mappings: dict[str, str],
    ) -> Path:
        urdf_path = self._prepare_sim_urdf(model_id, urdf, fallback_root, mappings)
        mjcf_path = urdf_path.with_suffix(".xml")
        try:
            import mujoco

            spec = mujoco.MjSpec.from_file(str(urdf_path))
            if not spec.actuators:
                for joint in spec.joints:
                    if int(joint.type) == int(mujoco.mjtJoint.mjJNT_FREE):
                        continue
                    control_min, control_max = -10.0, 10.0
                    try:
                        if bool(joint.limited) and len(joint.range) >= 2:
                            control_min, control_max = float(joint.range[0]), float(joint.range[1])
                    except Exception:
                        pass
                    spec.add_actuator(
                        name=f"{joint.name}_motor",
                        target=joint.name,
                        trntype=int(mujoco.mjtTrn.mjTRN_JOINT),
                        type=int(mujoco.mjtActuator.mjACTUATOR_MOTOR),
                        ctrllimited=1,
                        ctrlrange=[control_min, control_max],
                    )
            compiled = spec.compile()
            if compiled.nu <= 0:
                return urdf_path
            mjcf_path.write_text(spec.to_xml(), encoding="utf-8")
            mujoco.MjModel.from_xml_path(str(mjcf_path))
            return mjcf_path
        except Exception:
            return urdf_path

    @staticmethod
    def _prepare_mujoco_mesh(source: Path, assets: Path, digest: str) -> Path | None:
        if source.suffix.lower() in {".glb", ".gltf", ".dae"}:
            destination = assets / f"{digest}_{source.stem}.stl"
            if destination.exists():
                return destination
            try:
                import trimesh
                loaded = trimesh.load(source, force="mesh", process=False)
                if getattr(loaded, "is_empty", False):
                    return None
                loaded.export(destination)
                return destination
            except Exception:
                return None
        destination = assets / f"{digest}_{source.name}"
        if not destination.exists():
            shutil.copy2(source, destination)
        return destination

    def _resolve_render_mesh(
        self,
        filename: str,
        fallback_root: Path,
        mappings: dict[str, str],
    ) -> Path | None:
        if filename.startswith("package://"):
            parts = filename[len("package://"):].split("/", 1)
            if len(parts) == 2 and parts[0] in mappings:
                candidate = Path(mappings[parts[0]]) / parts[1]
                return candidate if candidate.exists() else None
        if filename.startswith("file:"):
            path_text = filename[len("file:"):]
            if path_text.startswith("///"):
                path_text = path_text[3:]
                path_text = "/" + path_text
            elif path_text.startswith("//"):
                path_text = path_text[2:]
            path_text = path_text.replace("/", os.sep)
            if path_text.startswith("/") and re.match(r"^/[A-Za-z]:", path_text):
                path_text = path_text[1:]
            candidate = Path(path_text)
            return candidate if candidate.exists() else None
        path = Path(filename)
        if path.is_absolute():
            return path if path.exists() else None
        candidate = fallback_root / filename
        return candidate if candidate.exists() else None

    @staticmethod
    def _resolve_mesh(filename: str, package_root: Path) -> Path | None:
        if filename.startswith("package://"):
            rest = filename[len("package://"):]
            parts = rest.split("/", 1)
            if len(parts) != 2:
                return None
            package = parts[0]
            path = package_root / parts[1]
            if path.exists():
                return path
            # Search sibling packages in the same source tree.
            for parent in package_root.parents:
                candidate = parent / package / parts[1]
                if candidate.exists():
                    return candidate
            return None
        if filename.startswith("file://"):
            path = Path(filename[7:])
            return path if path.exists() else None
        path = package_root / filename
        return path if path.exists() else None

    def _save_validation(self, model_id: str, report: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE models SET validation_json=?, stats_json=?, updated_at=? WHERE id=?",
                (_json(report), _json(report.get("stats", {})), _now(), model_id),
            )

    def preview(
        self,
        model_id: str,
        entrypoint: str | None = None,
        xacro_args: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        urdf, root = self.expand_urdf(model_id, entrypoint, xacro_args)
        mappings = self._package_mappings()
        package_map = {}
        for package, path in mappings.items():
            package_map[package] = _asset_url(Path(path)) + ("" if _asset_url(Path(path)).endswith("/") else "/")
        default_package = next(iter(package_map.values()), None)
        return {
            "modelId": model_id,
            "urdf": urdf,
            "packageMap": package_map,
            "defaultPackage": default_package,
            "root": str(root),
        }

    def asset_url(self, path: str) -> str:
        return _asset_url(Path(path))

    def open_path(self, path: str) -> dict[str, Any]:
        target = Path(path).resolve()
        allowed = [self.library_root.resolve(), *_source_roots()]
        if not any(
            str(target) == str(root.resolve()) or str(target).startswith(str(root.resolve()) + os.sep)
            for root in allowed
        ):
            raise PermissionError("Path is outside the model library and configured source roots.")
        if not target.exists():
            raise FileNotFoundError(target)
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return {"opened": True, "path": str(target)}

    def import_ros(self, model_id: str, workspace: str | None = None) -> dict[str, Any]:
        model = self.get_model(model_id)
        if model["status"] != "available":
            raise RuntimeError(f"Model is not available: {model['status']}")
        package_name = model["package_name"] or re.sub(r"[^a-z0-9_]+", "_", model["name"].lower()).strip("_")
        workspace_root = Path(workspace) if workspace else Path(r"C:\dev\robotstudio_workspaces") / model_id
        target = workspace_root / "src" / package_name
        source = Path(model["managed_path"] or model["source_path"])
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target, symlinks=False)
        prepare_resource_packages(workspace_root)
        return {
            "workspace": str(workspace_root),
            "package": package_name,
            "path": str(target),
            "buildCommand": f"colcon build --symlink-install --packages-select {package_name}",
        }

    def import_training(self, model_id: str) -> dict[str, Any]:
        model = self.get_model(model_id)
        urdf, root = self.expand_urdf(model_id)
        mappings = self._package_mappings()
        mappings[model_id] = str(root)
        sim_path = self._prepare_sim_model(model_id, urdf, root, mappings)
        report = model.get("validation") or {}
        stats = report.get("stats") or model.get("stats") or {}
        return {
            "environment": {
                "id": "mujoco-xml",
                "xml": str(sim_path),
                "modelId": model_id,
                "modelPath": model["managed_path"] or model["source_path"],
                "joints": stats.get("joints", 0),
                "dof": stats.get("dof", 0),
            },
            "model": model,
        }

    def import_sim(self, model_id: str, entrypoint: str | None = None, xacro_args: dict[str, str] | None = None) -> dict[str, Any]:
        model = self.get_model(model_id)
        urdf, root = self.expand_urdf(model_id, entrypoint, xacro_args)
        mappings = self._package_mappings()
        mappings[model_id] = str(root)
        try:
            import mujoco
            sim_path = self._prepare_sim_model(model_id, urdf, root, mappings)
            compiled = mujoco.MjModel.from_xml_path(str(sim_path))
        except Exception as exc:
            raise RuntimeError(f"MuJoCo cannot compile this model yet: {exc}") from exc
        return {
            "modelId": model_id,
            "name": model["name"],
            "xml": urdf,
            "xmlPath": str(sim_path),
            "xmlWithAssets": sim_path.read_text(encoding="utf-8"),
            "root": str(root),
            "nq": compiled.nq,
            "nv": compiled.nv,
            "nu": compiled.nu,
        }

    def import_node(self, model_id: str, workspace: str | None = None) -> dict[str, Any]:
        model = self.get_model(model_id)
        package_name = model["package_name"]
        if not package_name:
            raise RuntimeError("Model is not an ROS package.")
        ros_import = self.import_ros(model_id, workspace)
        launch_dir = Path(ros_import["path"]) / "launch"
        launch_dir.mkdir(exist_ok=True)
        launch_file = launch_dir / "robot_state.launch.py"
        entry = model["entrypoints"][0].replace("\\", "/") if model["entrypoints"] else ""
        if entry.endswith(".xacro") or entry.endswith(".urdf.xacro"):
            description = (
                "Command(['xacro ', PathJoinSubstitution([FindPackageShare(package_name), entry])])"
            )
            extra_import = "from launch.substitutions import Command, PathJoinSubstitution\n"
        else:
            description = "PathJoinSubstitution([FindPackageShare(package_name), entry])"
            extra_import = "from launch.substitutions import PathJoinSubstitution\n"
        launch_file.write_text(
            "from launch import LaunchDescription\n"
            "from launch_ros.actions import Node\n\n"
            "from launch_ros.substitutions import FindPackageShare\n"
            f"{extra_import}\n"
            f"package_name = {package_name!r}\n"
            f"entry = {entry!r}\n"
            f"robot_description = {description}\n\n"
            "def generate_launch_description():\n"
            "    return LaunchDescription([\n"
            "        Node(package='robot_state_publisher', executable='robot_state_publisher',\n"
            "             parameters=[{'robot_description': robot_description}], output='screen'),\n"
            "    ])\n",
            encoding="utf-8",
        )
        return {**ros_import, "launchFile": str(launch_file)}

    def export_zip(self, model_id: str) -> dict[str, Any]:
        model = self.get_model(model_id)
        source = Path(model["managed_path"] or model["source_path"])
        if not source.exists():
            raise FileNotFoundError(source)
        target = self.export_root / f"{model['package_name'] or model['id']}-{int(_now())}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in _walk_files(source):
                archive.write(file, file.relative_to(source).as_posix())
            archive.writestr("robotstudio-model.json", json.dumps(model, ensure_ascii=False, indent=2))
            archive.writestr("robotstudio-validation.json", json.dumps(model.get("validation", {}), ensure_ascii=False, indent=2))
        return {"path": str(target), "size": target.stat().st_size}

    def sync_submodules(self, source_root: str | None = None) -> dict[str, Any]:
        if source_root:
            root = Path(source_root)
        else:
            candidates: list[Path] = []
            for source in _source_roots():
                if (source / ".gitmodules").exists():
                    candidates.append(source)
                else:
                    candidates.extend(
                        path.parent for path in source.rglob(".gitmodules")
                        if not any(part in SKIP_DIRS for part in path.parts)
                    )
            root = sorted(candidates, key=lambda path: (0 if path.name == "robot_descriptions" else 1, str(path)))[0] if candidates else None
        if root is None:
            raise RuntimeError("No Git source with .gitmodules was found.")
        proxy = "https://gh.jjj.gv.uy/https://github.com/"
        proc = subprocess.run(
            [
                "git", "-C", str(root),
                "-c", f"url.{proxy}.insteadOf=git@github.com:",
                "submodule", "update", "--init", "--recursive",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
        )
        if proc.returncode != 0:
            proc = subprocess.run(
                ["git", "-C", str(root), "submodule", "update", "--init", "--recursive"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
            )
        return {
            "root": str(root),
            "success": proc.returncode == 0,
            "stdout": proc.stdout[-20000:],
            "stderr": proc.stderr[-20000:],
            "returnCode": proc.returncode,
        }
