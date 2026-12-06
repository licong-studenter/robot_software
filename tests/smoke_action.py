"""Verify ROS 2 action calls through the gateway."""

from __future__ import annotations

import sys
import time

from smoke_gateway import Client


def main() -> int:
    client = Client()
    client.request("ros.start")
    process = client.request("process.start", {
        "command": r'"C:\dev\rolling\Lib\action_tutorials_cpp\fibonacci_action_server.exe"',
    })
    try:
        time.sleep(2)
        result = client.request("ros.action.send", {
            "action": "/fibonacci",
            "type": "example_interfaces/action/Fibonacci",
            "goal": {"order": 5},
        }, timeout=30)
        print(result)
        assert result["accepted"] is True
        assert result["result"]["sequence"] == [0, 1, 1, 2, 3, 5]
        print("ACTION SMOKE TEST PASSED")
        return 0
    finally:
        client.request("process.stop", {"processId": process["id"]})


if __name__ == "__main__":
    sys.exit(main())
