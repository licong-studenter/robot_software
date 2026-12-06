from __future__ import annotations

import sys
import time

from smoke_gateway import Client


def main() -> int:
    client = Client()
    client.request("ros.start")
    setup = r"C:\dev\robotstudio_workspaces\smoke_ros\install\setup.bat"
    process = client.request("process.start", {
        "command": f'call "{setup}" && ros2 run ascii_demo ascii_demo',
    })
    print("generated node process:", process)
    try:
        time.sleep(2)
        echo = client.request("ros.topic.echo", {
            "topic": "/smoke_chatter",
            "type": "std_msgs/msg/String",
            "duration": 4,
            "limit": 3,
        }, timeout=10)
        print("samples:", echo["samples"])
        logs = client.request("process.logs", {"processId": process["id"], "tail": 20})
        print("logs:", logs["lines"])
        assert echo["samples"], "generated publisher did not publish"
        print("GENERATED NODE PASSED")
        return 0
    finally:
        client.request("process.stop", {"processId": process["id"]})


if __name__ == "__main__":
    sys.exit(main())
