"""Validation and deterministic ROS 2 package generation from visual graphs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


NODE_TYPES = {
    "publisher", "subscriber", "timer", "service_server",
    "service_client", "action_client", "parameter", "python_function",
}
EDGE_KINDS = {"topic", "service", "action", "data"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


class GraphValidationError(ValueError):
    pass


def validate_robot_graph(graph: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if graph.get("version") != 1:
        errors.append("version must be 1")
    name = graph.get("name")
    if not isinstance(name, str) or not IDENTIFIER.match(name):
        errors.append("name must be a lowercase ROS package identifier")
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not nodes:
        errors.append("nodes must be a non-empty array")
        nodes = []
    if not isinstance(edges, list):
        errors.append("edges must be an array")
        edges = []
    ids: set[str] = set()
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] must be an object")
            continue
        node_id = node.get("id")
        if not node_id or not isinstance(node_id, str):
            errors.append(f"nodes[{index}].id is required")
        elif node_id in ids:
            errors.append(f"duplicate node id: {node_id}")
        else:
            ids.add(node_id)
        if node.get("type") not in NODE_TYPES:
            errors.append(f"nodes[{index}].type is invalid")
        if not isinstance(node.get("params", {}), dict):
            errors.append(f"nodes[{index}].params must be an object")
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object")
            continue
        if edge.get("kind") not in EDGE_KINDS:
            errors.append(f"edges[{index}].kind is invalid")
        if edge.get("from") not in ids:
            errors.append(f"edges[{index}].from references unknown node")
        if edge.get("to") not in ids:
            errors.append(f"edges[{index}].to references unknown node")
    return errors


def _python_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _import_for_type(ros_type: str) -> str:
    parts = ros_type.split("/")
    if len(parts) != 3 or not all(parts):
        return ""
    pkg, kind, name = parts
    return f"from {pkg}.{kind} import {name}"


def _type_of(node: dict[str, Any], fallback: str) -> str:
    params = node.get("params", {})
    return _normalize_ros_type(params.get("rosType"), fallback)


def _normalize_ros_type(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    parts = text.split("/")
    if len(parts) == 3 and all(parts) and parts[1] in {"msg", "srv", "action"}:
        return text
    aliases = {
        "String": "std_msgs/msg/String",
        "Twist": "geometry_msgs/msg/Twist",
        "Image": "sensor_msgs/msg/Image",
        "Bool": "std_msgs/msg/Bool",
        "Int32": "std_msgs/msg/Int32",
        "Float64": "std_msgs/msg/Float64",
        "SetBool": "std_srvs/srv/SetBool",
        "NavigateToPose": "nav2_msgs/action/NavigateToPose",
    }
    return aliases.get(text, fallback)


def _default_for_type(ros_type: str) -> Any:
    if ros_type.endswith("/String"):
        return {"data": "hello from RobotStudio"}
    if ros_type.endswith("/Twist"):
        return {"linear": {"x": 0.0}, "angular": {"z": 0.0}}
    if ros_type.endswith("/Bool"):
        return {"data": True}
    if ros_type.endswith("/Int32"):
        return {"data": 0}
    if ros_type.endswith("/Float64"):
        return {"data": 0.0}
    return {}


def _cpp_type_header(ros_type: str) -> str:
    parts = ros_type.split("/")
    if len(parts) != 3:
        return ""
    pkg, kind, name = parts
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    return f'#include "{pkg}/{kind}/{snake}.hpp"'


def _generate_cpp_package(graph: dict[str, Any], workspace: Path) -> dict[str, Any]:
    package = graph["name"]
    package_dir = workspace / "src" / package
    source_dir = package_dir / "src"
    launch_dir = package_dir / "launch"
    source_dir.mkdir(parents=True, exist_ok=True)
    launch_dir.mkdir(parents=True, exist_ok=True)
    dependencies = {"rclcpp", "std_msgs", "geometry_msgs", "std_srvs"}
    headers = set()
    members: list[str] = []
    setup: list[str] = []
    callbacks: list[str] = []
    for index, node in enumerate(graph["nodes"]):
        kind = node["type"]
        params = node.get("params", {})
        fallback = "std_srvs/srv/SetBool" if kind in {"service_server", "service_client"} else "std_msgs/msg/String"
        ros_type = _type_of(node, fallback)
        dependencies.add(ros_type.split("/")[0])
        header = _cpp_type_header(ros_type)
        if header:
            headers.add(header)
        cpp_type = f"{ros_type.split('/')[0]}::{ros_type.split('/')[1]}::{ros_type.split('/')[2]}"
        if kind == "publisher":
            topic = str(params.get("topic") or f"/robotstudio/{node['id']}")
            period = float(params.get("period", 1.0))
            members.append(f"  rclcpp::Publisher<{cpp_type}>::SharedPtr pub_{index};")
            setup.append(f'  pub_{index} = this->create_publisher<{cpp_type}>("{topic}", 10);')
            setup.append(f"  timer_{index} = this->create_wall_timer(std::chrono::duration<double>({period}), [this]() {{ pub_{index}->publish({cpp_type}()); }});")
            members.append(f"  rclcpp::TimerBase::SharedPtr timer_{index};")
        elif kind == "subscriber":
            topic = str(params.get("topic") or f"/robotstudio/{node['id']}")
            members.append(f"  rclcpp::Subscription<{cpp_type}>::SharedPtr sub_{index};")
            setup.append(f'  sub_{index} = this->create_subscription<{cpp_type}>("{topic}", 10, [this]({cpp_type}::SharedPtr msg) {{ (void)msg; RCLCPP_INFO(this->get_logger(), "{node.get('label', node['id'])}"); }});')
        elif kind == "timer":
            period = float(params.get("period", 1.0))
            members.append(f"  rclcpp::TimerBase::SharedPtr timer_{index};")
            setup.append(f'  timer_{index} = this->create_wall_timer(std::chrono::duration<double>({period}), [this]() {{ RCLCPP_DEBUG(this->get_logger(), "{node.get('label', node['id'])} tick"); }});')
        elif kind == "parameter":
            name = str(params.get("name", node["id"]))
            default = params.get("default", 0.0)
            setup.append(f'  this->declare_parameter("{name}", {default!r});')
    code = "#include <chrono>\n#include <memory>\n#include <rclcpp/rclcpp.hpp>\n"
    code += "\n".join(sorted(headers)) + "\n\n"
    class_name = "".join(part.capitalize() for part in package.split("_")) + "Node"
    code += f"class {class_name} : public rclcpp::Node {{\npublic:\n  {class_name}() : Node(\"{package}\") {{\n"
    code += "\n".join(setup) if setup else "    // No entities"
    code += "\n  }\n\nprivate:\n" + ("\n".join(members) if members else "  // No members") + "\n};\n\n"
    code += f"int main(int argc, char ** argv) {{\n  rclcpp::init(argc, argv);\n  rclcpp::spin(std::make_shared<{class_name}>());\n  rclcpp::shutdown();\n  return 0;\n}}\n"
    (source_dir / "graph_node.cpp").write_text(code, encoding="utf-8")
    deps_lines = "\n".join(f"  <depend>{dep}</depend>" for dep in sorted(dependencies))
    package_xml = f"""<?xml version="1.0"?>
<package format="3">
  <name>{package}</name>
  <version>0.1.0</version>
  <description>Generated from a RobotStudio visual graph</description>
  <maintainer email="robotstudio@example.com">RobotStudio</maintainer>
  <license>Apache-2.0</license>
  <buildtool_depend>ament_cmake</buildtool_depend>
{deps_lines}
  <export><build_type>ament_cmake</build_type></export>
</package>
"""
    (package_dir / "package.xml").write_text(package_xml, encoding="utf-8")
    find_packages = "\n".join(f"find_package({dep} REQUIRED)" for dep in sorted(dependencies))
    target_deps = " ".join(sorted(dependencies))
    cmake = f"""cmake_minimum_required(VERSION 3.8)
project({package})

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
endif()

{find_packages}

add_executable({package} src/graph_node.cpp)
ament_target_dependencies({package} {target_deps})

install(TARGETS {package} DESTINATION lib/${{PROJECT_NAME}})
install(DIRECTORY launch DESTINATION share/${{PROJECT_NAME}})
ament_package()
"""
    (package_dir / "CMakeLists.txt").write_text(cmake, encoding="utf-8")
    launch = f"""from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        Node(package={package!r}, executable={package!r}, output='screen'),
    ])
"""
    (launch_dir / f"{package}.launch.py").write_text(launch, encoding="utf-8")
    graph_copy = package_dir / "robotstudio.graph.json"
    graph_copy.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "package": package,
        "language": "cpp",
        "path": str(package_dir),
        "files": [str(p.relative_to(package_dir)) for p in package_dir.rglob("*") if p.is_file()],
        "buildCommand": f"colcon build --symlink-install --packages-select {package}",
    }


def generate_ros_package(
    graph: dict[str, Any],
    workspace: Path,
    language: str = "python",
) -> dict[str, Any]:
    if language not in {"python", "cpp"}:
        raise GraphValidationError("language must be 'python' or 'cpp'")
    if language == "cpp":
        return _generate_cpp_package(graph, workspace)
    return _generate_python_package(graph, workspace)


def _generate_python_package(graph: dict[str, Any], workspace: Path) -> dict[str, Any]:
    errors = validate_robot_graph(graph)
    if errors:
        raise GraphValidationError("; ".join(errors))

    package = graph["name"]
    package_dir = workspace / "src" / package
    module_dir = package_dir / package
    module_dir.mkdir(parents=True, exist_ok=True)
    (package_dir / "resource").mkdir(exist_ok=True)
    (package_dir / "launch").mkdir(exist_ok=True)
    (package_dir / "resource" / package).touch()

    dependencies = {"rclpy", "std_msgs", "geometry_msgs", "std_srvs"}
    imports: list[str] = ["import rclpy", "from rclpy.node import Node"]
    for node in graph["nodes"]:
        if node["type"] == "publisher":
            ros_type = _type_of(node, "std_msgs/msg/String")
            dependencies.add(ros_type.split("/")[0])
            imports.append(_import_for_type(ros_type))
        elif node["type"] == "subscriber":
            ros_type = _type_of(node, "std_msgs/msg/String")
            dependencies.add(ros_type.split("/")[0])
            imports.append(_import_for_type(ros_type))
        elif node["type"] == "service_server":
            ros_type = _type_of(node, "std_srvs/srv/SetBool")
            dependencies.add(ros_type.split("/")[0])
            imports.append(_import_for_type(ros_type))

    imports = sorted(set(i for i in imports if i))
    body: list[str] = []
    setup: list[str] = []
    node_id_var: dict[str, str] = {}

    for index, node in enumerate(graph["nodes"]):
        var = f"self._node_{index}"
        node_id_var[node["id"]] = var
        label = node.get("label", node["id"])
        params = node.get("params", {})
        kind = node["type"]
        if kind == "publisher":
            ros_type = _type_of(node, "std_msgs/msg/String")
            msg_cls = ros_type.split("/")[-1]
            topic = params.get("topic") or f"/robotstudio/{node['id']}"
            period = float(params.get("period", 1.0))
            payload = params.get("message", _default_for_type(ros_type))
            body.extend([
                f"        # {label}",
                f"        {var} = self.create_publisher({msg_cls}, {_python_string(topic)}, 10)",
            ])
            setup.extend([
                f"        self._t_{index} = self.create_timer({period}, self._pub_{index})",
            ])
        elif kind == "subscriber":
            ros_type = _type_of(node, "std_msgs/msg/String")
            msg_cls = ros_type.split("/")[-1]
            topic = params.get("topic") or f"/robotstudio/{node['id']}"
            body.extend([
                f"        # {label}",
                f"        {var} = self.create_subscription({msg_cls}, {_python_string(topic)}, self._sub_{index}, 10)",
            ])
        elif kind == "timer":
            period = float(params.get("period", 1.0))
            body.extend([
                f"        # {label}",
                f"        self._t_{index} = self.create_timer({period}, self._timer_{index})",
            ])
        elif kind == "service_server":
            ros_type = _type_of(node, "std_srvs/srv/SetBool")
            srv_cls = ros_type.split("/")[-1]
            service = params.get("service") or f"/robotstudio/{node['id']}"
            body.extend([
                f"        # {label}",
                f"        {var} = self.create_service({srv_cls}, {_python_string(service)}, self._srv_{index})",
            ])
        elif kind == "parameter":
            pname = params.get("name", node["id"])
            default = params.get("default", 0.0)
            body.append(f"        self.declare_parameter({_python_string(pname)}, {default!r})")
        elif kind == "python_function":
            body.append(f"        # {label}: Python function block")

    callbacks: list[str] = []
    for index, node in enumerate(graph["nodes"]):
        kind = node["type"]
        params = node.get("params", {})
        if kind == "publisher":
            ros_type = _type_of(node, "std_msgs/msg/String")
            msg_cls = ros_type.split("/")[-1]
            payload = params.get("message", _default_for_type(ros_type))
            payload_literal = repr(payload)
            callbacks.append(
                f"    def _pub_{index}(self):\n"
                f"        msg = {msg_cls}()\n"
                f"        values = {payload_literal}\n"
                f"        for key, value in values.items():\n"
                f"            setattr(msg, key, value)\n"
                f"        self._node_{index}.publish(msg)\n"
            )
        elif kind == "subscriber":
            callbacks.append(
                f"    def _sub_{index}(self, msg):\n"
                f"        self.get_logger().info(f'{node.get('label', node['id'])}: {{msg}}')\n"
            )
        elif kind == "timer":
            callbacks.append(
                f"    def _timer_{index}(self):\n"
                f"        self.get_logger().debug('{node.get('label', node['id'])} tick')\n"
            )
        elif kind == "service_server":
            callbacks.append(
                f"    def _srv_{index}(self, request, response):\n"
                f"        response.success = True\n"
                f"        response.message = 'accepted by RobotStudio'\n"
                f"        return response\n"
            )

    code = "\n".join(imports) + "\n\n\n"
    code += f"class {''.join(p.capitalize() for p in package.split('_'))}Node(Node):\n"
    code += f"    def __init__(self):\n        super().__init__({_python_string(package)})\n"
    init_lines = body + setup
    code += "\n".join(init_lines) if init_lines else "        pass\n"
    code += "\n\n" + "\n".join(callbacks)
    code += "\n\ndef main(args=None):\n"
    code += "    rclpy.init(args=args)\n"
    code += f"    node = {''.join(p.capitalize() for p in package.split('_'))}Node()\n"
    code += "    try:\n        rclpy.spin(node)\n    finally:\n        node.destroy_node()\n        rclpy.shutdown()\n\n\n"
    code += "if __name__ == '__main__':\n    main()\n"
    (module_dir / "graph_node.py").write_text(code, encoding="utf-8")
    (module_dir / "__init__.py").write_text("", encoding="utf-8")

    entry = f"{package} = {package}.graph_node:main"
    setup_py = f"""from setuptools import find_packages, setup

package_name = {package!r}

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', ['launch/' + package_name + '.launch.py']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='RobotStudio',
    maintainer_email='robotstudio@example.com',
    description='Generated from a RobotStudio visual graph',
    license='Apache-2.0',
    entry_points={{'console_scripts': [{entry!r}]}},
)
"""
    (package_dir / "setup.py").write_text(setup_py, encoding="utf-8")
    (package_dir / "setup.cfg").write_text(
        "[develop]\nscript_dir=$base/lib/" + package + "\n[install]\ninstall_scripts=$base/lib/" + package + "\n",
        encoding="utf-8",
    )
    deps_xml = "\n".join(f"  <exec_depend>{d}</exec_depend>" for d in sorted(dependencies))
    package_xml = f"""<?xml version="1.0"?>
<?xml-model href="http://download.ros.org/schema/package_format3.xsd" schematypens="http://www.w3.org/2001/XMLSchema"?>
<package format="3">
  <name>{package}</name>
  <version>0.1.0</version>
  <description>Generated from a RobotStudio visual graph</description>
  <maintainer email="robotstudio@example.com">RobotStudio</maintainer>
  <license>Apache-2.0</license>
  <buildtool_depend>ament_python</buildtool_depend>
{deps_xml}
  <test_depend>ament_copyright</test_depend>
  <test_depend>ament_flake8</test_depend>
  <test_depend>ament_pep257</test_depend>
  <test_depend>python3-pytest</test_depend>
  <export><build_type>ament_python</build_type></export>
</package>
"""
    (package_dir / "package.xml").write_text(package_xml, encoding="utf-8")

    launch = f"""from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package={package!r}, executable={package!r}, output='screen'),
    ])
"""
    (package_dir / "launch" / f"{package}.launch.py").write_text(launch, encoding="utf-8")
    graph_copy = package_dir / "robotstudio.graph.json"
    graph_copy.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "package": package,
        "language": "python",
        "path": str(package_dir),
        "files": [str(p.relative_to(package_dir)) for p in package_dir.rglob("*") if p.is_file()],
        "buildCommand": f"colcon build --symlink-install --packages-select {package}",
    }
