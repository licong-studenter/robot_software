"""Verify MuJoCo simulation publishes ROS joint states and clock."""

from __future__ import annotations

import sys

from smoke_gateway import Client


def main() -> int:
    client = Client()
    client.request("ros.start")
    state = client.request("sim.load", {"modelId": "pendulum"})
    assert state["loaded"] is True
    joints = client.request("ros.topic.echo", {
        "topic": "/joint_states",
        "type": "sensor_msgs/msg/JointState",
        "duration": 3,
        "limit": 3,
    }, timeout=8)
    clock = client.request("ros.topic.echo", {
        "topic": "/clock",
        "type": "rosgraph_msgs/msg/Clock",
        "duration": 3,
        "limit": 2,
    }, timeout=8)
    print({"joint_samples": len(joints["samples"]), "clock_samples": len(clock["samples"])})
    assert joints["samples"], "no /joint_states"
    assert clock["samples"], "no /clock"
    stop = client.request("safety.estop")
    print("estop:", stop)
    print("SIM SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
