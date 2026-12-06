from pathlib import Path

from robotstudio_gateway.workspace_manager import WorkspaceManager


PYTHON = """
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

class Talker(Node):
    def __init__(self):
        super().__init__("talker")
        self.pub = self.create_publisher(String, "/chatter", 10)
        self.sub = self.create_subscription(String, "/chatter", self.cb, 10)
        self.declare_parameter("rate", 10)
"""


CPP = """
auto pub = this->create_publisher<std_msgs::msg::String>("/chatter", 10);
auto sub = this->create_subscription<std_msgs::msg::String>("/chatter", 10, cb);
this->declare_parameter("rate", 10);
"""


def test_parse_python(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path)
    graph = manager.parse_python(PYTHON, "talker.py")
    types = [node["type"] for node in graph["nodes"]]
    assert "publisher" in types
    assert "subscriber" in types
    assert "parameter" in types
    assert len(graph["edges"]) == 1
    assert {node["params"].get("rosType") for node in graph["nodes"] if node["type"] in {"publisher", "subscriber"}} == {
        "std_msgs/msg/String"
    }


def test_parse_cpp(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path)
    graph = manager.parse_cpp(CPP, "talker.cpp")
    assert any(node["type"] == "publisher" for node in graph["nodes"])
    assert any(node["type"] == "subscriber" for node in graph["nodes"])
    assert len(graph["edges"]) == 1
