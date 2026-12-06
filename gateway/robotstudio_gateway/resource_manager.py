"""Create minimal ROS 2 packages/nodes and MuJoCo scene resources."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from .project_manager import ProjectCreationError, ProjectManager


ROS_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


class ResourceManager:
    def __init__(self, projects: ProjectManager) -> None:
        self.projects = projects

    def create_package(self, packageName: str, buildType: str = "ament_python") -> dict[str, Any]:
        name = self._name(packageName, "package")
        if buildType not in {"ament_python", "ament_cmake"}:
            raise ValueError("buildType must be ament_python or ament_cmake.")
        project = self._project()
        root = Path(project["path"]) / "src" / name
        if root.exists():
            raise FileExistsError(root)
        if buildType == "ament_python":
            self._create_python_package(root, name)
        else:
            self._create_cmake_package(root, name)
        return {"path": str(root), "package": name, "buildType": buildType}

    def create_node(self, packageName: str, nodeName: str, language: str) -> dict[str, Any]:
        package = self._name(packageName, "package")
        node = self._name(nodeName, "node")
        if language not in {"python", "cpp"}:
            raise ValueError("language must be python or cpp.")
        project = self._project()
        root = Path(project["path"]) / "src" / package
        if not root.exists():
            raise FileNotFoundError(f"ROS package not found: {package}")
        if language == "python":
            source = root / package / f"{node}.py"
            if source.exists():
                raise FileExistsError(source)
            source.write_text(self._python_node(node), encoding="utf-8")
            self._add_python_entrypoint(root / "setup.py", node, package)
            self._ensure_package_dependency(root / "package.xml", "rclpy")
        else:
            source = root / "src" / f"{node}.cpp"
            source.parent.mkdir(parents=True, exist_ok=True)
            if source.exists():
                raise FileExistsError(source)
            source.write_text(self._cpp_node(node), encoding="utf-8")
            self._add_cpp_executable(root / "CMakeLists.txt", node)
            self._ensure_package_dependency(root / "package.xml", "rclcpp")
        return {"path": str(source), "package": package, "node": node, "language": language}

    def create_launch(self, packageName: str, fileName: str) -> dict[str, Any]:
        package = self._name(packageName, "package")
        launch_name = self._name(fileName.removesuffix(".launch.py"), "launch file")
        project = self._project()
        root = Path(project["path"]) / "src" / package / "launch"
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{launch_name}.launch.py"
        if path.exists():
            raise FileExistsError(path)
        path.write_text(
            "from launch import LaunchDescription\n\n\n"
            "def generate_launch_description():\n"
            "    return LaunchDescription([])\n",
            encoding="utf-8",
        )
        return {"path": str(path), "package": package, "launch": path.name}

    def create_mjcf(self, sceneName: str) -> dict[str, Any]:
        name = self._name(sceneName, "MuJoCo scene")
        project = self._project()
        root = Path(project["path"]) / "worlds"
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{name}.xml"
        if path.exists():
            raise FileExistsError(path)
        path.write_text(
            f"""<mujoco model="{name}">
  <compiler angle="radian"/>
  <option timestep="0.002" gravity="0 0 -9.81"/>
  <visual>
    <global offwidth="960" offheight="640"/>
  </visual>
  <worldbody>
    <light pos="0 0 3" dir="0 0 -1" diffuse="0.8 0.8 0.8"/>
    <geom name="ground" type="plane" size="4 4 0.1" rgba="0.72 0.78 0.84 1"/>
  </worldbody>
</mujoco>
""",
            encoding="utf-8",
        )
        return {"path": str(path), "scene": name}

    def _project(self) -> dict[str, Any]:
        project = self.projects.current()
        if not project or not project.get("exists"):
            raise ProjectCreationError("Open a ROS project before creating resources.")
        return project

    @staticmethod
    def _name(value: str, label: str) -> str:
        name = value.strip()
        if not ROS_NAME.match(name):
            raise ValueError(f"{label} must be a lowercase ROS identifier such as my_{label.replace(' ', '_')}.")
        return name

    @staticmethod
    def _package_xml(name: str, build_type: str, dependencies: list[str]) -> str:
        deps = "\n".join(f"  <exec_depend>{escape(dep)}</exec_depend>" for dep in dependencies)
        return f"""<?xml version="1.0"?>
<package format="3">
  <name>{name}</name>
  <version>0.1.0</version>
  <description>RobotStudio resource package</description>
  <maintainer email="robotstudio@example.com">RobotStudio</maintainer>
  <license>Apache-2.0</license>
  <buildtool_depend>{build_type}</buildtool_depend>
{deps}
  <export><build_type>{build_type}</build_type></export>
</package>
"""

    def _create_python_package(self, root: Path, name: str) -> None:
        module = root / name
        for directory in (module, root / "resource", root / "launch", root / "config"):
            directory.mkdir(parents=True, exist_ok=True)
        (root / "resource" / name).write_text("", encoding="utf-8")
        (module / "__init__.py").write_text("", encoding="utf-8")
        (root / "launch" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "config" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "package.xml").write_text(
            self._package_xml(name, "ament_python", ["rclpy"]),
            encoding="utf-8",
        )
        (root / "setup.py").write_text(
            f"""from glob import glob
from setuptools import find_packages, setup

package_name = {name!r}

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='RobotStudio',
    maintainer_email='robotstudio@example.com',
    description='RobotStudio ROS package',
    license='Apache-2.0',
    entry_points={{'console_scripts': [
        # ROBOTSTUDIO_ENTRY_POINTS
    ]}},
)
""",
            encoding="utf-8",
        )
        (root / "setup.cfg").write_text(
            f"[develop]\nscript_dir=$base/lib/{name}\n[install]\ninstall_scripts=$base/lib/{name}\n",
            encoding="utf-8",
        )

    def _create_cmake_package(self, root: Path, name: str) -> None:
        for directory in (root / "src", root / "include" / name, root / "launch", root / "config"):
            directory.mkdir(parents=True, exist_ok=True)
        (root / "src" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "launch" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "config" / ".gitkeep").write_text("", encoding="utf-8")
        (root / "package.xml").write_text(
            self._package_xml(name, "ament_cmake", ["rclcpp"]),
            encoding="utf-8",
        )
        (root / "CMakeLists.txt").write_text(
            f"""cmake_minimum_required(VERSION 3.16)
project({name})

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)

# ROBOTSTUDIO_EXECUTABLES

ament_package()
""",
            encoding="utf-8",
        )

    def _add_python_entrypoint(self, setup_path: Path, node: str, package: str) -> None:
        if not setup_path.exists():
            raise FileNotFoundError(setup_path)
        content = setup_path.read_text(encoding="utf-8")
        entry = f"        '{node} = {package}.{node}:main',\n"
        if f"{node} = {package}.{node}:main" in content:
            return
        marker = "        # ROBOTSTUDIO_ENTRY_POINTS\n"
        if marker in content:
            content = content.replace(marker, marker + entry, 1)
        else:
            pattern = re.compile(
                r"(entry_points\s*=\s*\{\s*['\"]console_scripts['\"]\s*:\s*\[)(.*?)(\]\s*\})",
                re.DOTALL,
            )
            if not pattern.search(content):
                raise RuntimeError("setup.py has no console_scripts entry_points block.")
            content = pattern.sub(lambda match: match.group(1) + match.group(2) + entry + match.group(3), content, count=1)
        setup_path.write_text(content, encoding="utf-8")

    def _add_cpp_executable(self, cmake_path: Path, node: str) -> None:
        if not cmake_path.exists():
            raise FileNotFoundError(cmake_path)
        content = cmake_path.read_text(encoding="utf-8")
        if re.search(rf"add_executable\s*\(\s*{re.escape(node)}\b", content):
            return
        if "find_package(rclcpp REQUIRED)" not in content:
            anchor = "find_package(ament_cmake REQUIRED)"
            content = content.replace(
                anchor,
                anchor + "\nfind_package(rclcpp REQUIRED)",
                1,
            )
        block = (
            f"add_executable({node} src/{node}.cpp)\n"
            f"ament_target_dependencies({node} rclcpp)\n"
            f"install(TARGETS {node} DESTINATION lib/${{PROJECT_NAME}})\n\n"
        )
        marker = "# ROBOTSTUDIO_EXECUTABLES\n"
        if marker in content:
            content = content.replace(marker, block + marker, 1)
        elif "ament_package()" in content:
            content = content.replace("ament_package()", block + "ament_package()", 1)
        else:
            content += "\n" + block
        cmake_path.write_text(content, encoding="utf-8")

    @staticmethod
    def _ensure_package_dependency(package_xml: Path, dependency: str) -> None:
        if not package_xml.exists():
            return
        content = package_xml.read_text(encoding="utf-8")
        if f"<exec_depend>{dependency}</exec_depend>" in content:
            return
        content = content.replace("  <export>", f"  <exec_depend>{dependency}</exec_depend>\n  <export>", 1)
        package_xml.write_text(content, encoding="utf-8")

    @staticmethod
    def _python_node(node: str) -> str:
        class_name = "".join(part.capitalize() for part in node.split("_")) + "Node"
        return f"""import rclpy
from rclpy.node import Node


class {class_name}(Node):
    def __init__(self):
        super().__init__({node!r})


def main(args=None):
    rclpy.init(args=args)
    node = {class_name}()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
"""

    @staticmethod
    def _cpp_node(node: str) -> str:
        class_name = "".join(part.capitalize() for part in node.split("_")) + "Node"
        return f"""#include <memory>

#include "rclcpp/rclcpp.hpp"

class {class_name} : public rclcpp::Node {{
public:
  {class_name}() : Node("{node}") {{}}
}};

int main(int argc, char ** argv) {{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<{class_name}>());
  rclcpp::shutdown();
  return 0;
}}
"""
