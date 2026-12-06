"""Verify ROS 2 service calls through the gateway."""

from __future__ import annotations

import sys
import time

from smoke_gateway import Client


def main() -> int:
    client = Client()
    client.request("ros.start")
    process = client.request("process.start", {
        "command": r'"C:\dev\rolling\Lib\demo_nodes_cpp\add_two_ints_server.exe"',
    })
    try:
        time.sleep(2)
        result = client.request("ros.service.call", {
            "service": "/add_two_ints",
            "type": "example_interfaces/srv/AddTwoInts",
            "request": {"a": 19, "b": 23},
        }, timeout=20)
        print(result)
        assert result["response"]["sum"] == 42
        print("SERVICE SMOKE TEST PASSED")
        return 0
    finally:
        client.request("process.stop", {"processId": process["id"]})


if __name__ == "__main__":
    sys.exit(main())
