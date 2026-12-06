"""ROS 2 topic and generated-package smoke test."""

from __future__ import annotations

import sys
import time

from smoke_gateway import Client


def wait_process(client: Client, process_id: str, timeout: float = 120) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        logs = client.request("process.logs", {"processId": process_id, "tail": 200})
        status = next((item for item in client.request("process.list") if item["id"] == process_id), None)
        last = status
        if status and not status["running"]:
            return {"status": status, "logs": logs["lines"]}
        time.sleep(0.25)
    return {"status": last, "logs": []}


def main() -> int:
    client = Client()
    client.request("ros.start")
    talker = client.request("process.start", {
        "command": r'"C:\dev\rolling\Lib\demo_nodes_cpp\talker.exe"',
    })
    print("talker:", talker)
    try:
        echo = client.request("ros.topic.echo", {
            "topic": "/chatter",
            "type": "std_msgs/msg/String",
            "duration": 4.0,
            "limit": 3,
        }, timeout=10)
        print("echo samples:", len(echo["samples"]), echo["samples"][:1])
        assert echo["samples"], "no /chatter samples received"

        graph = {
            "version": 1,
            "name": "ascii_demo",
            "nodes": [
                {
                    "id": "talker",
                    "type": "publisher",
                    "label": "Smoke talker",
                    "params": {
                        "topic": "/smoke_chatter",
                        "rosType": "std_msgs/msg/String",
                        "period": 0.2,
                        "message": {"data": "hello robotstudio"},
                    },
                },
                {
                    "id": "listener",
                    "type": "subscriber",
                    "label": "Smoke listener",
                    "params": {"topic": "/smoke_chatter", "rosType": "std_msgs/msg/String"},
                },
            ],
            "edges": [{"id": "e1", "from": "talker", "to": "listener", "kind": "topic"}],
        }
        generated = client.request("graph.generate", {
            "graph": graph,
            "workspace": "smoke_ros",
        })
        print("generated:", generated["package"], generated["path"])
        build = client.request("build.colcon", {
            "workspace": "smoke_ros",
            "packagesSelect": ["ascii_demo"],
        })
        result = wait_process(client, build["id"], 180)
        print("build exit:", result["status"])
        if result["status"]["exitCode"] != 0:
            print("\n".join(result["logs"][-30:]))
            raise RuntimeError("colcon build failed")
        print("ROS SMOKE TEST PASSED")
        return 0
    finally:
        client.request("process.stop", {"processId": talker["id"]})


if __name__ == "__main__":
    sys.exit(main())
