"""MCP handshake and tool-call smoke test."""

from __future__ import annotations

import json
import subprocess
import sys


def main() -> int:
    process = subprocess.Popen(
        [
            r"C:\Users\30697\AppData\Local\Programs\Python\Python312\python.exe",
            r"C:\Users\30697\Desktop\机器人软件\RobotStudio\mcp\robotstudio_mcp.py",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin and process.stdout
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "smoke", "version": "1"},
        }},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "graph_get", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ros_topic_list", "arguments": {}}},
    ]
    for request in requests:
        process.stdin.write(json.dumps(request) + "\n")
    process.stdin.flush()
    responses = [json.loads(process.stdout.readline()) for _ in requests]
    process.stdin.close()
    process.wait(timeout=10)
    print("initialize:", responses[0]["result"]["serverInfo"])
    graph_get = json.loads(responses[1]["result"]["content"][0]["text"])
    topic_list = json.loads(responses[2]["result"]["content"][0]["text"])
    print("graph_get:", graph_get)
    print("ros_topic_list:", {k: len(v) for k, v in topic_list.items() if isinstance(v, list)})
    assert graph_get["graph"] is not None
    assert topic_list["topics"]
    print("MCP SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
