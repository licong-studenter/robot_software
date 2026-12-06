from __future__ import annotations

import sys

from smoke_gateway import Client


GRAPH = {
    "version": 1,
    "name": "workspace_demo",
    "nodes": [
        {
            "id": "talker",
            "type": "publisher",
            "label": "Talker",
            "params": {"topic": "/workspace_demo", "rosType": "std_msgs/msg/String", "period": 1.0},
        },
        {
            "id": "listener",
            "type": "subscriber",
            "label": "Listener",
            "params": {"topic": "/workspace_demo", "rosType": "std_msgs/msg/String"},
        },
    ],
    "edges": [{"id": "e1", "from": "talker", "to": "listener", "kind": "topic"}],
}


def main() -> int:
    client = Client(timeout=30)
    environment = client.request("environment.scan", timeout=120)
    print("environment:", environment["selectedRosRoot"], len(environment["rosEnvironments"]), len(environment["pythonEnvironments"]))
    assert environment["rosEnvironments"]
    extensions = client.request("extensions.list")
    print("extensions:", [item["name"] for item in extensions["extensions"]])
    assert extensions["extensions"]
    for language in ("python", "cpp"):
        preview = client.request("graph.generatePreview", {"graph": GRAPH, "language": language}, timeout=120)
        print(language, preview["package"], [item["path"] for item in preview["files"]])
        assert preview["files"]
    source = (
        "import rclpy\n"
        "from rclpy.node import Node\n"
        "from std_msgs.msg import String\n"
        "class Talker(Node):\n"
        "    def __init__(self):\n"
        "        super().__init__('talker')\n"
        "        self.create_publisher(String, '/sync_demo', 10)\n"
        "        self.create_subscription(String, '/sync_demo', self.cb, 10)\n"
    )
    graph = client.request("node.sync.parse", {"content": source, "language": "python", "source": "talker.py"})
    print("code sync:", [node["type"] for node in graph["nodes"]], len(graph["edges"]))
    assert graph["nodes"] and graph["edges"]
    market = client.request("extensions.searchOpenVsx", {"query": "ros2", "size": 3}, timeout=120)
    print("openvsx:", [item["id"] for item in market["extensions"]])
    assert market["extensions"]
    print("WORKSPACE BACKEND SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
