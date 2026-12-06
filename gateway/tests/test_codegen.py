import py_compile
from pathlib import Path

import pytest

from robotstudio_gateway.codegen import GraphValidationError, generate_ros_package, validate_robot_graph


def graph() -> dict:
    return {
        "version": 1,
        "name": "demo_nodes",
        "nodes": [
            {
                "id": "talker",
                "type": "publisher",
                "label": "Talker",
                "params": {"topic": "/chatter", "rosType": "std_msgs/msg/String", "period": 1.0},
            },
            {
                "id": "listener",
                "type": "subscriber",
                "label": "Listener",
                "params": {"topic": "/chatter", "rosType": "std_msgs/msg/String"},
            },
        ],
        "edges": [{"id": "e1", "from": "talker", "to": "listener", "kind": "topic"}],
    }


def test_validate_graph() -> None:
    assert validate_robot_graph(graph()) == []


def test_invalid_edge_rejected() -> None:
    data = graph()
    data["edges"][0]["to"] = "missing"
    errors = validate_robot_graph(data)
    assert any("unknown node" in error for error in errors)
    with pytest.raises(GraphValidationError):
        generate_ros_package(data, Path("."))


def test_generate_compiles(tmp_path: Path) -> None:
    result = generate_ros_package(graph(), tmp_path)
    source = Path(result["path"]) / "demo_nodes" / "graph_node.py"
    py_compile.compile(str(source), doraise=True)
    assert "entry_points" in (Path(result["path"]) / "setup.py").read_text(encoding="utf-8")


def test_short_ros_type_aliases_are_normalized(tmp_path: Path) -> None:
    data = graph()
    for node in data["nodes"]:
        node["params"]["rosType"] = "String"
    python_result = generate_ros_package(data, tmp_path / "python")
    python_source = Path(python_result["path"]) / "demo_nodes" / "graph_node.py"
    content = python_source.read_text(encoding="utf-8")
    assert "from std_msgs.msg import String" in content
    py_compile.compile(str(python_source), doraise=True)

    cpp_result = generate_ros_package(data, tmp_path / "cpp", language="cpp")
    assert (Path(cpp_result["path"]) / "src" / "graph_node.cpp").exists()
