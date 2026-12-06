"""Build preparation for pure ROS resource packages."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


COMPILED_TARGET = re.compile(
    r"\b(add_executable|add_library|ament_auto_add_executable|ament_auto_add_library|pybind11_add_module)\s*\("
)
SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx"}


def prepare_resource_packages(workspace: Path) -> list[str]:
    """Disable compiler language enablement for pure ament_cmake resource packages."""
    workspace = workspace.resolve()
    changed: list[str] = []
    source_root = workspace / "src"
    if not source_root.exists():
        return changed
    for package_xml in source_root.rglob("package.xml"):
        package_root = package_xml.parent
        cmake_path = package_root / "CMakeLists.txt"
        if not cmake_path.exists():
            continue
        try:
            build_type = ElementTree.parse(package_xml).findtext("export/build_type") or ""
        except (ElementTree.ParseError, OSError):
            continue
        if build_type != "ament_cmake":
            continue
        content = cmake_path.read_text(encoding="utf-8", errors="replace")
        if "LANGUAGES NONE" in content or COMPILED_TARGET.search(content):
            continue
        if any(
            path.is_file() and path.suffix.lower() in SOURCE_SUFFIXES
            for path in package_root.rglob("*")
        ):
            continue
        project_name = package_xml.parent.name
        try:
            project_name = ElementTree.parse(package_xml).findtext("name") or project_name
        except (ElementTree.ParseError, OSError):
            pass
        pattern = re.compile(rf"project\s*\(\s*{re.escape(project_name)}\s*\)")
        updated, count = pattern.subn(f"project({project_name} LANGUAGES NONE)", content, count=1)
        if count:
            cmake_path.write_text(updated, encoding="utf-8")
            changed.append(str(cmake_path))
    return changed
