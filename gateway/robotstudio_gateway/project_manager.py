"""ROS 2 project scaffolding and project inspection."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from .paths import workspace_root
from .workspace_manager import WorkspaceManager


PROJECT_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
PROJECT_MODES = {"full", "skeleton"}
PROJECT_LANGUAGES = {"python", "cpp"}
ROOT_DIRECTORIES = (
    "src",
    "build",
    "install",
    "log",
    "urdf",
    "config",
    "launch",
    "worlds",
    "meshes",
    "scripts",
)
IGNORED_TREE_CHILDREN = {"build", "install", "log"}
TEXT_LANGUAGES = {
    ".py": "python",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".h": "cpp",
    ".xml": "xml",
    ".urdf": "xml",
    ".xacro": "xml",
    ".sdf": "xml",
    ".world": "xml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".md": "markdown",
    ".rviz": "yaml",
    ".txt": "text",
    ".msg": "text",
    ".srv": "text",
    ".action": "text",
    ".cfg": "ini",
    ".py.in": "python",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectCreationError(ValueError):
    pass


class ProjectManager:
    def __init__(self, project_root: Path, workspaces: WorkspaceManager) -> None:
        self.project_root = project_root
        self.workspaces = workspaces

    def create(self, request: dict[str, Any]) -> dict[str, Any]:
        name = str(request.get("projectName") or "").strip()
        mode = str(request.get("mode") or "full")
        language = str(request.get("language") or "python")
        if not PROJECT_NAME.match(name):
            raise ProjectCreationError("Project name must be a lowercase ROS identifier such as my_robot.")
        if mode not in PROJECT_MODES:
            raise ProjectCreationError("Project mode must be full or skeleton.")
        if language not in PROJECT_LANGUAGES:
            raise ProjectCreationError("Project language must be python or cpp.")
        if mode == "skeleton":
            language = "python"

        configured_parent = str(request.get("parentPath") or "").strip()
        parent = Path(configured_parent).expanduser() if configured_parent else workspace_root()
        if not configured_parent:
            parent.mkdir(parents=True, exist_ok=True)
        parent = parent.resolve()
        if not parent.exists():
            raise FileNotFoundError(f"Parent directory does not exist: {parent}")
        if not parent.is_dir():
            raise NotADirectoryError(parent)

        target = (parent / name).resolve()
        if target.parent != parent:
            raise ProjectCreationError("Project name must not escape the selected parent directory.")
        root_created = not target.exists()
        if target.exists() and not target.is_dir():
            raise ProjectCreationError(f"Project target is not a directory: {target}")
        if target.exists() and any(target.iterdir()):
            raise ProjectCreationError(f"Project target is not empty: {target}")
        target.mkdir(parents=True, exist_ok=True)

        description = str(request.get("description") or f"{name} ROS 2 robot project").strip()
        maintainer = str(request.get("maintainer") or "RobotStudio").strip()
        maintainer_email = str(request.get("maintainerEmail") or "robotstudio@example.com").strip()
        license_name = str(request.get("license") or "Apache-2.0").strip()
        created_at = _now()
        packages: list[dict[str, str]] = []

        try:
            self._create_root(target, name, mode)
            if mode == "full":
                packages = self._create_full_project(
                    target,
                    name,
                    language,
                    description,
                    maintainer,
                    maintainer_email,
                    license_name,
                )
            else:
                self._write_root_scaffold_docs(target, name)
            self._write_project_metadata(
                target,
                {
                    "schemaVersion": 1,
                    "name": name,
                    "mode": mode,
                    "language": language,
                    "packages": packages,
                    "description": description,
                    "maintainer": maintainer,
                    "maintainerEmail": maintainer_email,
                    "license": license_name,
                    "createdAt": created_at,
                    "createdBy": "RobotStudio",
                },
            )
            self._write_graph(target, "ros", {
                "version": 1,
                "name": f"{name}_application",
                "nodes": [],
                "edges": [],
            })
            self._write_graph(target, "train", {
                "version": 1,
                "name": f"{name}_training",
                "nodes": [],
                "edges": [],
            })
            self.workspaces.open(str(target))
        except Exception:
            try:
                if root_created:
                    shutil.rmtree(target, ignore_errors=True)
                elif target.exists():
                    for child in target.iterdir():
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
            finally:
                raise

        return self.inspect(str(target))

    def current(self) -> dict[str, Any] | None:
        current = self.workspaces.current()
        if not current:
            return None
        path = Path(current)
        if not path.exists():
            return {"path": str(path), "exists": False, "name": path.name, "packages": [], "files": []}
        return self.inspect(str(path))

    def inspect(self, path: str | None = None) -> dict[str, Any]:
        root = self._project_path(path)
        metadata = self._read_metadata(root)
        packages = self._packages(root)
        files = self._project_files(root)
        top_level = [
            {
                "name": item.name,
                "type": "directory" if item.is_dir() else "file",
            }
            for item in sorted(root.iterdir(), key=lambda value: (not value.is_dir(), value.name.lower()))
        ]
        return {
            "path": str(root),
            "name": str(metadata.get("name") or root.name),
            "exists": True,
            "mode": metadata.get("mode", "full" if packages else "skeleton"),
            "language": metadata.get("language", "python"),
            "description": metadata.get("description", ""),
            "maintainer": metadata.get("maintainer", ""),
            "maintainerEmail": metadata.get("maintainerEmail", ""),
            "license": metadata.get("license", ""),
            "createdAt": metadata.get("createdAt"),
            "packages": packages,
            "files": files,
            "topLevel": top_level,
            "projectFile": str(root / ".robotstudio" / "project.json") if (root / ".robotstudio" / "project.json").exists() else None,
        }

    def tree(self, path: str | None = None) -> dict[str, Any]:
        root = self._project_path(path)
        return {"path": str(root), "name": root.name, "entries": self._tree_entries(root)}

    def load_graph(self, kind: str = "ros", path: str | None = None) -> dict[str, Any]:
        root = self._project_path(path)
        graph_path = self._graph_path(root, kind)
        if not graph_path.exists():
            graph = self._empty_graph(root, kind)
            return {"path": str(graph_path), "exists": False, "graph": graph}
        try:
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectCreationError(f"Cannot read {kind} graph: {exc}") from exc
        return {"path": str(graph_path), "exists": True, "graph": graph}

    def save_graph(self, kind: str, graph: dict[str, Any], path: str | None = None) -> dict[str, Any]:
        root = self._project_path(path)
        self._write_graph(root, kind, graph)
        return {"saved": True, "path": str(self._graph_path(root, kind))}

    def _project_path(self, path: str | None) -> Path:
        selected = path or self.workspaces.current()
        if not selected:
            raise ProjectCreationError("No ROS project is currently open.")
        root = Path(selected).resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(root)
        return root

    def _create_root(self, target: Path, project_name: str, mode: str) -> None:
        for directory in ROOT_DIRECTORIES:
            (target / directory).mkdir(parents=True, exist_ok=True)
        for directory in ("build", "install", "log", "scripts"):
            (target / directory / ".gitkeep").write_text("", encoding="utf-8")
        (target / ".gitignore").write_text(
            "build/*\n!build/.gitkeep\n"
            "install/*\n!install/.gitkeep\n"
            "log/*\n!log/.gitkeep\n"
            "__pycache__/\n*.py[cod]\n.venv/\n"
            ".idea/\n.vscode/\n",
            encoding="utf-8",
        )
        package_names = self._package_names(project_name, mode)
        readme = [
            f"# {project_name}",
            "",
            "RobotStudio ROS 2 workspace.",
            "",
            "## Build",
            "",
            "```bat",
            "colcon build --symlink-install",
            r"call install\setup.bat",
            "```",
        ]
        if package_names:
            readme.extend(
                [
                    "",
                    "## Packages",
                    "",
                    *[f"- `{package}`" for package in package_names],
                    "",
                    "## Launch",
                    "",
                    "```bat",
                    f"ros2 launch {project_name}_bringup display.launch.py",
                    "```",
                    "",
                    "The application package launch file is generated after creating ROS graph code in RobotStudio.",
                ]
            )
        else:
            readme.extend(
                [
                    "",
                    "This skeleton contains no ROS packages yet. Add packages under `src/` before building.",
                ]
            )
        (target / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")

    def _write_root_scaffold_docs(self, target: Path, project_name: str) -> None:
        pointers = {
            "urdf": "Add robot URDF or Xacro files here, or create a full RobotStudio project for a standard description package.",
            "config": "Add ROS 2 parameter and controller configuration files here.",
            "launch": "Add ROS 2 launch files here.",
            "worlds": "Add Gazebo or simulation world files here.",
            "meshes": "Add visual and collision meshes here.",
        }
        for directory, message in pointers.items():
            (target / directory / "README.md").write_text(
                f"# {directory}\n\n{message}\n",
                encoding="utf-8",
            )

    def _create_full_project(
        self,
        target: Path,
        name: str,
        language: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
    ) -> list[dict[str, str]]:
        description_name = f"{name}_description"
        bringup_name = f"{name}_bringup"
        application_name = f"{name}_application"
        self._create_description_package(
            target,
            name,
            description_name,
            description,
            maintainer,
            maintainer_email,
            license_name,
        )
        self._create_bringup_package(
            target,
            name,
            description_name,
            bringup_name,
            description,
            maintainer,
            maintainer_email,
            license_name,
        )
        if language == "cpp":
            self._create_cpp_application_package(
                target,
                name,
                application_name,
                description,
                maintainer,
                maintainer_email,
                license_name,
            )
        else:
            self._create_python_application_package(
                target,
                name,
                application_name,
                description,
                maintainer,
                maintainer_email,
                license_name,
            )
        self._write_root_scaffold_docs(target, name)
        (target / "urdf" / "README.md").write_text(
            "# Robot description\n\n"
            f"The canonical Xacro and URDF files are in `src/{description_name}/urdf/`.\n",
            encoding="utf-8",
        )
        return [
            {
                "name": description_name,
                "relativePath": f"src/{description_name}",
                "buildType": "ament_cmake",
                "role": "description",
            },
            {
                "name": bringup_name,
                "relativePath": f"src/{bringup_name}",
                "buildType": "ament_cmake",
                "role": "bringup",
            },
            {
                "name": application_name,
                "relativePath": f"src/{application_name}",
                "buildType": "ament_python" if language == "python" else "ament_cmake",
                "role": "application",
            },
        ]

    def _create_description_package(
        self,
        target: Path,
        robot_name: str,
        package: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
    ) -> None:
        root = target / "src" / package
        for directory in ("urdf", "meshes", "config"):
            (root / directory).mkdir(parents=True, exist_ok=True)
        (root / "meshes" / "README.md").write_text(
            "# Meshes\n\nAdd STL, DAE or GLB meshes here and reference them with `package://` URIs.\n",
            encoding="utf-8",
        )
        (root / "package.xml").write_text(
            self._package_xml(
                package,
                description or f"{robot_name} robot description",
                maintainer,
                maintainer_email,
                license_name,
                "ament_cmake",
                ["xacro", "robot_state_publisher", "rviz2"],
            ),
            encoding="utf-8",
        )
        (root / "CMakeLists.txt").write_text(
            f"""cmake_minimum_required(VERSION 3.16)
project({package} LANGUAGES NONE)

find_package(ament_cmake REQUIRED)

install(DIRECTORY urdf meshes config DESTINATION share/${{PROJECT_NAME}})

ament_package()
""",
            encoding="utf-8",
        )
        (root / "urdf" / f"{robot_name}.urdf").write_text(
            self._static_urdf(robot_name),
            encoding="utf-8",
        )
        (root / "urdf" / f"{robot_name}.urdf.xacro").write_text(
            self._xacro_urdf(robot_name),
            encoding="utf-8",
        )
        (root / "config" / "robot.yaml").write_text(
            f"robot_name: {robot_name}\n"
            "wheel_separation: 0.4\n"
            "wheel_radius: 0.08\n"
            "base_length: 0.5\n"
            "base_width: 0.35\n",
            encoding="utf-8",
        )

    def _create_bringup_package(
        self,
        target: Path,
        robot_name: str,
        description_package: str,
        package: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
    ) -> None:
        root = target / "src" / package
        for directory in ("launch", "config", "rviz", "worlds"):
            (root / directory).mkdir(parents=True, exist_ok=True)
        (root / "package.xml").write_text(
            self._package_xml(
                package,
                f"{description or robot_name} bringup",
                maintainer,
                maintainer_email,
                license_name,
                "ament_cmake",
                [
                    description_package,
                    "launch",
                    "launch_ros",
                    "robot_state_publisher",
                    "joint_state_publisher_gui",
                    "rviz2",
                    "xacro",
                ],
            ),
            encoding="utf-8",
        )
        (root / "CMakeLists.txt").write_text(
            f"""cmake_minimum_required(VERSION 3.16)
project({package} LANGUAGES NONE)

find_package(ament_cmake REQUIRED)

install(DIRECTORY launch config rviz worlds DESTINATION share/${{PROJECT_NAME}})

ament_package()
""",
            encoding="utf-8",
        )
        (root / "launch" / "display.launch.py").write_text(
            self._display_launch(description_package, robot_name),
            encoding="utf-8",
        )
        (root / "launch" / "robot.launch.py").write_text(
            self._robot_launch(description_package, robot_name),
            encoding="utf-8",
        )
        (root / "rviz" / "robot.rviz").write_text(self._rviz_config(), encoding="utf-8")
        (root / "config" / "bringup.yaml").write_text(
            "/**/robot_state_publisher:\n"
            "  ros__parameters:\n"
            "    use_sim_time: false\n"
            "/**/joint_state_publisher_gui:\n"
            "  ros__parameters:\n"
            "    use_sim_time: false\n",
            encoding="utf-8",
        )
        (root / "worlds" / "empty.sdf").write_text(self._empty_world(), encoding="utf-8")

    def _create_python_application_package(
        self,
        target: Path,
        robot_name: str,
        package: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
    ) -> None:
        root = target / "src" / package
        module = root / package
        for directory in (module, root / "resource", root / "launch", root / "config"):
            directory.mkdir(parents=True, exist_ok=True)
        (root / "launch" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "config" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "resource" / package).write_text("", encoding="utf-8")
        (module / "__init__.py").write_text("", encoding="utf-8")
        (root / "package.xml").write_text(
            self._package_xml(
                package,
                description or f"{robot_name} application",
                maintainer,
                maintainer_email,
                license_name,
                "ament_python",
                ["rclpy", "std_msgs"],
                test_dependencies=["ament_copyright", "ament_flake8", "ament_pep257", "python3-pytest"],
            ),
            encoding="utf-8",
        )
        (root / "setup.py").write_text(
            f"""from setuptools import find_packages, setup

package_name = {package!r}

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer={maintainer!r},
    maintainer_email={maintainer_email!r},
    description={description or f"{robot_name} application"!r},
    license={license_name!r},
    entry_points={{'console_scripts': []}},
)
""",
            encoding="utf-8",
        )
        (root / "setup.cfg").write_text(
            f"[develop]\nscript_dir=$base/lib/{package}\n[install]\ninstall_scripts=$base/lib/{package}\n",
            encoding="utf-8",
        )

    def _create_cpp_application_package(
        self,
        target: Path,
        robot_name: str,
        package: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
    ) -> None:
        root = target / "src" / package
        for directory in (root / "src", root / "include" / package, root / "launch", root / "config"):
            directory.mkdir(parents=True, exist_ok=True)
        (root / "src" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "launch" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "config" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "package.xml").write_text(
            self._package_xml(
                package,
                description or f"{robot_name} application",
                maintainer,
                maintainer_email,
                license_name,
                "ament_cmake",
                ["rclcpp", "std_msgs"],
            ),
            encoding="utf-8",
        )
        (root / "CMakeLists.txt").write_text(
            f"""cmake_minimum_required(VERSION 3.16)
project({package})

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
endif()

find_package(ament_cmake REQUIRED)

ament_package()
""",
            encoding="utf-8",
        )

    def _write_project_metadata(self, target: Path, metadata: dict[str, Any]) -> None:
        directory = target / ".robotstudio"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "project.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _graph_path(root: Path, kind: str) -> Path:
        if kind not in {"ros", "train"}:
            raise ProjectCreationError("Graph kind must be ros or train.")
        name = "ros-graph.json" if kind == "ros" else "train-graph.json"
        return root / ".robotstudio" / name

    def _empty_graph(self, root: Path, kind: str) -> dict[str, Any]:
        metadata = self._read_metadata(root)
        project_name = str(metadata.get("name") or root.name)
        return {
            "version": 1,
            "name": f"{project_name}_application" if kind == "ros" else f"{project_name}_training",
            "nodes": [],
            "edges": [],
        }

    def _write_graph(self, root: Path, kind: str, graph: dict[str, Any]) -> None:
        path = self._graph_path(root, kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _package_names(project_name: str, mode: str) -> list[str]:
        if mode != "full":
            return []
        return [
            f"{project_name}_description",
            f"{project_name}_bringup",
            f"{project_name}_application",
        ]

    @staticmethod
    def _package_xml(
        package: str,
        description: str,
        maintainer: str,
        maintainer_email: str,
        license_name: str,
        build_type: str,
        dependencies: list[str],
        test_dependencies: list[str] | None = None,
    ) -> str:
        package = escape(package)
        description = escape(description)
        maintainer = escape(maintainer)
        maintainer_email = escape(maintainer_email)
        license_name = escape(license_name)
        dependencies_xml = "\n".join(
            f"  <exec_depend>{escape(dependency)}</exec_depend>" for dependency in dependencies
        )
        tests_xml = "\n".join(
            f"  <test_depend>{escape(dependency)}</test_depend>" for dependency in (test_dependencies or [])
        )
        return f"""<?xml version="1.0"?>
<?xml-model href="http://download.ros.org/schema/package_format3.xsd" schematypens="http://www.w3.org/2001/XMLSchema"?>
<package format="3">
  <name>{package}</name>
  <version>0.1.0</version>
  <description>{description}</description>
  <maintainer email="{maintainer_email}">{maintainer}</maintainer>
  <license>{license_name}</license>
  <buildtool_depend>{build_type}</buildtool_depend>
{dependencies_xml}
{tests_xml}
  <export>
    <build_type>{build_type}</build_type>
  </export>
</package>
"""

    @staticmethod
    def _xacro_urdf(robot_name: str) -> str:
        return f"""<?xml version="1.0"?>
<robot xmlns:xacro="http://www.ros.org/wiki/xacro" name="{robot_name}">
  <xacro:property name="base_length" value="0.5"/>
  <xacro:property name="base_width" value="0.35"/>
  <xacro:property name="base_height" value="0.18"/>
  <xacro:property name="wheel_radius" value="0.08"/>
  <xacro:property name="wheel_width" value="0.045"/>
  <xacro:property name="wheel_separation" value="0.4"/>
  <xacro:property name="wheel_mass" value="0.8"/>
  <xacro:property name="base_mass" value="4.0"/>

  <material name="body_blue"><color rgba="0.08 0.35 0.72 1.0"/></material>
  <material name="wheel_dark"><color rgba="0.12 0.16 0.22 1.0"/></material>
  <material name="sensor_teal"><color rgba="0.06 0.62 0.72 1.0"/></material>

  <link name="base_footprint"/>

  <link name="base_link">
    <inertial>
      <mass value="${{base_mass}}"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="0.045" ixy="0" ixz="0" iyy="0.085" iyz="0" izz="0.11"/>
    </inertial>
    <visual>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <geometry><box size="${{base_length}} ${{base_width}} ${{base_height}}"/></geometry>
      <material name="body_blue"/>
    </visual>
    <collision>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <geometry><box size="${{base_length}} ${{base_width}} ${{base_height}}"/></geometry>
    </collision>
  </link>

  <joint name="base_footprint_joint" type="fixed">
    <parent link="base_footprint"/>
    <child link="base_link"/>
    <origin xyz="0 0 0.09" rpy="0 0 0"/>
  </joint>

  <link name="left_wheel_link">
    <inertial>
      <mass value="${{wheel_mass}}"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="0.0028" ixy="0" ixz="0" iyy="0.0028" iyz="0" izz="0.0013"/>
    </inertial>
    <visual>
      <origin xyz="0 0 0" rpy="1.5708 0 0"/>
      <geometry><cylinder radius="${{wheel_radius}}" length="${{wheel_width}}"/></geometry>
      <material name="wheel_dark"/>
    </visual>
    <collision>
      <origin xyz="0 0 0" rpy="1.5708 0 0"/>
      <geometry><cylinder radius="${{wheel_radius}}" length="${{wheel_width}}"/></geometry>
    </collision>
  </link>

  <joint name="left_wheel_joint" type="continuous">
    <parent link="base_link"/>
    <child link="left_wheel_link"/>
    <origin xyz="0 ${{wheel_separation / 2}} -0.03" rpy="0 0 0"/>
    <axis xyz="0 1 0"/>
    <limit effort="20" velocity="20"/>
  </joint>

  <link name="right_wheel_link">
    <inertial>
      <mass value="${{wheel_mass}}"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="0.0028" ixy="0" ixz="0" iyy="0.0028" iyz="0" izz="0.0013"/>
    </inertial>
    <visual>
      <origin xyz="0 0 0" rpy="1.5708 0 0"/>
      <geometry><cylinder radius="${{wheel_radius}}" length="${{wheel_width}}"/></geometry>
      <material name="wheel_dark"/>
    </visual>
    <collision>
      <origin xyz="0 0 0" rpy="1.5708 0 0"/>
      <geometry><cylinder radius="${{wheel_radius}}" length="${{wheel_width}}"/></geometry>
    </collision>
  </link>

  <joint name="right_wheel_joint" type="continuous">
    <parent link="base_link"/>
    <child link="right_wheel_link"/>
    <origin xyz="0 -${{wheel_separation / 2}} -0.03" rpy="0 0 0"/>
    <axis xyz="0 1 0"/>
    <limit effort="20" velocity="20"/>
  </joint>

  <link name="caster_link">
    <inertial>
      <mass value="0.2"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="0.0002" ixy="0" ixz="0" iyy="0.0002" iyz="0" izz="0.0002"/>
    </inertial>
    <visual>
      <geometry><sphere radius="0.03"/></geometry>
      <material name="wheel_dark"/>
    </visual>
    <collision>
      <geometry><sphere radius="0.03"/></geometry>
    </collision>
  </link>

  <joint name="caster_joint" type="fixed">
    <parent link="base_link"/>
    <child link="caster_link"/>
    <origin xyz="-0.18 0 -0.045" rpy="0 0 0"/>
  </joint>

  <link name="lidar_link">
    <inertial>
      <mass value="0.15"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="0.0001" ixy="0" ixz="0" iyy="0.0001" iyz="0" izz="0.0001"/>
    </inertial>
    <visual>
      <geometry><cylinder radius="0.045" length="0.04"/></geometry>
      <material name="sensor_teal"/>
    </visual>
    <collision>
      <geometry><cylinder radius="0.045" length="0.04"/></geometry>
    </collision>
  </link>

  <joint name="lidar_joint" type="fixed">
    <parent link="base_link"/>
    <child link="lidar_link"/>
    <origin xyz="0.12 0 0.11" rpy="0 0 0"/>
  </joint>
</robot>
"""

    @staticmethod
    def _static_urdf(robot_name: str) -> str:
        xacro = ProjectManager._xacro_urdf(robot_name)
        replacements = {
            "${base_mass}": "4.0",
            "${base_length}": "0.5",
            "${base_width}": "0.35",
            "${base_height}": "0.18",
            "${wheel_mass}": "0.8",
            "${wheel_radius}": "0.08",
            "${wheel_width}": "0.045",
            "${wheel_separation / 2}": "0.2",
        }
        for source, value in replacements.items():
            xacro = xacro.replace(source, value)
        xacro = re.sub(r"\s*<xacro:property[^>]*/>", "", xacro)
        xacro = xacro.replace(' xmlns:xacro="http://www.ros.org/wiki/xacro"', "")
        return xacro

    @staticmethod
    def _display_launch(description_package: str, robot_name: str) -> str:
        return f"""from launch import LaunchDescription
from launch.substitutions import Command, FindExecutable, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    robot_description = Command([
        FindExecutable(name='xacro'), ' ',
        PathJoinSubstitution([FindPackageShare({description_package!r}), 'urdf', {f'{robot_name}.urdf.xacro'!r}]),
    ])
    rviz_config = PathJoinSubstitution([FindPackageShare({f'{description_package.rsplit("_", 1)[0]}_bringup'!r}), 'rviz', 'robot.rviz'])
    return LaunchDescription([
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             parameters=[{{'robot_description': robot_description}}], output='screen'),
        Node(package='joint_state_publisher_gui', executable='joint_state_publisher_gui', output='screen'),
        Node(package='rviz2', executable='rviz2', arguments=['-d', rviz_config], output='screen'),
    ])
"""

    @staticmethod
    def _robot_launch(description_package: str, robot_name: str) -> str:
        return f"""from launch import LaunchDescription
from launch.substitutions import Command, FindExecutable, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    robot_description = Command([
        FindExecutable(name='xacro'), ' ',
        PathJoinSubstitution([FindPackageShare({description_package!r}), 'urdf', {f'{robot_name}.urdf.xacro'!r}]),
    ])
    return LaunchDescription([
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             parameters=[{{'robot_description': robot_description}}], output='screen'),
        Node(package='joint_state_publisher', executable='joint_state_publisher', output='screen'),
    ])
"""

    @staticmethod
    def _rviz_config() -> str:
        return """Panels:
  - Class: rviz_common/Displays
    Name: Displays
Visualization Manager:
  Class: ""
  Displays:
    - Class: rviz_default_plugins/Grid
      Enabled: true
      Name: Grid
    - Class: rviz_default_plugins/RobotModel
      Enabled: true
      Name: RobotModel
      Description Topic:
        Value: /robot_description
    - Class: rviz_default_plugins/TF
      Enabled: true
      Name: TF
  Enabled: true
  Global Options:
    Background Color: 238; 243; 248
    Fixed Frame: base_footprint
  Name: root
Window Geometry:
  Height: 900
  Width: 1400
"""

    @staticmethod
    def _empty_world() -> str:
        return """<?xml version="1.0"?>
<sdf version="1.9">
  <world name="default">
    <physics name="1ms" type="ignored">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>
    <light type="directional" name="sun">
      <cast_shadows>true</cast_shadows>
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.8 0.8 0.8 1</diffuse>
      <specular>0.2 0.2 0.2 1</specular>
      <direction>-0.5 0.1 -0.9</direction>
    </light>
    <model name="ground_plane">
      <static>true</static>
      <link name="link">
        <collision name="collision">
          <geometry><plane><normal>0 0 1</normal><size>20 20</size></plane></geometry>
        </collision>
        <visual name="visual">
          <geometry><plane><normal>0 0 1</normal><size>20 20</size></plane></geometry>
          <material><ambient>0.7 0.75 0.8 1</ambient></material>
        </visual>
      </link>
    </model>
  </world>
</sdf>
"""

    @staticmethod
    def _read_metadata(root: Path) -> dict[str, Any]:
        path = root / ".robotstudio" / "project.json"
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    @staticmethod
    def _packages(root: Path) -> list[dict[str, Any]]:
        packages: list[dict[str, Any]] = []
        source_root = root / "src"
        if not source_root.exists():
            return packages
        for package_xml in sorted(source_root.rglob("package.xml")):
            try:
                document = ElementTree.parse(package_xml)
                name = document.findtext("name") or package_xml.parent.name
                build_type = document.findtext("export/build_type") or (
                    "ament_python" if (package_xml.parent / "setup.py").exists() else "ament_cmake"
                )
                role = "application" if name.endswith("_application") else (
                    "description" if name.endswith("_description") else (
                        "bringup" if name.endswith("_bringup") else "package"
                    )
                )
                packages.append(
                    {
                        "name": name,
                        "relativePath": package_xml.parent.relative_to(root).as_posix(),
                        "buildType": build_type,
                        "role": role,
                    }
                )
            except (ElementTree.ParseError, OSError):
                continue
        return packages

    @staticmethod
    def _project_files(root: Path) -> list[dict[str, Any]]:
        files: list[dict[str, Any]] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if relative.parts and relative.parts[0] in IGNORED_TREE_CHILDREN:
                continue
            files.append(
                {
                    "relative": relative.as_posix(),
                    "size": path.stat().st_size,
                    "language": ProjectManager._language(path),
                }
            )
        return files

    @staticmethod
    def _tree_entries(root: Path, depth: int = 0) -> list[dict[str, Any]]:
        if depth > 8:
            return []
        entries: list[dict[str, Any]] = []
        for path in sorted(root.iterdir(), key=lambda value: (not value.is_dir(), value.name.lower())):
            relative = path.relative_to(root)
            if path.name == ".git":
                continue
            if path.is_dir():
                children = [] if path.name in IGNORED_TREE_CHILDREN else ProjectManager._tree_entries(path, depth + 1)
                entries.append(
                    {
                        "name": path.name,
                        "relative": relative.as_posix(),
                        "type": "directory",
                        "children": children,
                    }
                )
            else:
                entries.append(
                    {
                        "name": path.name,
                        "relative": relative.as_posix(),
                        "type": "file",
                        "language": ProjectManager._language(path),
                        "size": path.stat().st_size,
                    }
                )
        return entries

    @staticmethod
    def _language(path: Path) -> str | None:
        if path.name in {"CMakeLists.txt"}:
            return "cmake"
        if path.name == "package.xml":
            return "xml"
        if path.name == ".gitignore":
            return "text"
        return TEXT_LANGUAGES.get(path.suffix.lower()) or (
            "python" if path.name.endswith(".py.in") else None
        )
