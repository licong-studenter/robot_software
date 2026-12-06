"""RobotStudio MCP server (stdio JSON-RPC).

Run with the ROS Python environment:
    python mcp/robotstudio_mcp.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from websockets.sync.client import connect


PROTOCOL_VERSION = "2024-11-05"


TOOLS: list[dict[str, Any]] = [
    {
        "name": "graph_get",
        "description": "Read the current RobotStudio graph document.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "graph_propose_patch",
        "description": "Validate a complete RobotStudio graph and save it as a pending proposal.",
        "inputSchema": {
            "type": "object",
            "properties": {"graph": {"type": "object"}, "summary": {"type": "string"}},
            "required": ["graph"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ros_topic_list",
        "description": "List ROS 2 nodes, topics, services and actions.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ros_topic_echo",
        "description": "Subscribe to a topic for a short duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "type": {"type": "string"},
                "duration": {"type": "number", "minimum": 0.1, "maximum": 30},
            },
            "required": ["topic", "type"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ros_publish",
        "description": "Publish one ROS 2 message. Requires confirm=true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "type": {"type": "string"},
                "message": {"type": "object"},
                "confirm": {"type": "boolean"},
            },
            "required": ["topic", "type", "message", "confirm"],
            "additionalProperties": False,
        },
    },
    {
        "name": "sim_control",
        "description": "Control the MuJoCo simulation: play, pause, step, reset or estop.",
        "inputSchema": {
            "type": "object",
            "properties": {"action": {"enum": ["play", "pause", "step", "reset", "estop"]}},
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "train_status",
        "description": "Read training run status, metrics and checkpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {"runId": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "build_package",
        "description": "Run colcon build for a generated ROS 2 workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string"},
                "packagesSelect": {"type": "array", "items": {"type": "string"}},
                "confirm": {"type": "boolean"},
            },
            "required": ["workspace", "confirm"],
            "additionalProperties": False,
        },
    },
    {
        "name": "safety_estop",
        "description": "Immediately stop simulation and publish zero velocity to base controllers.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


class GatewayClient:
    def __init__(self, url: str) -> None:
        self.url = url
        self._socket: Any = None
        self._id = 0

    def _connect(self) -> Any:
        if self._socket is None:
            self._socket = connect(self.url, open_timeout=5, max_size=8 * 1024 * 1024)
            hello = json.loads(self._socket.recv(timeout=5))
            if hello.get("method") != "hello":
                raise RuntimeError("Unexpected gateway handshake")
        return self._socket

    def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        socket = self._connect()
        self._id += 1
        request_id = self._id
        socket.send(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}))
        deadline = time.time() + 120
        while time.time() < deadline:
            payload = json.loads(socket.recv(timeout=max(0.1, deadline - time.time())))
            if payload.get("id") != request_id:
                continue
            if "error" in payload:
                raise RuntimeError(payload["error"].get("message", "Gateway request failed"))
            return payload.get("result")
        raise TimeoutError(f"Gateway request timed out: {method}")


class McpServer:
    def __init__(self, project_root: Path, gateway_url: str) -> None:
        self.project_root = project_root
        self.gateway = GatewayClient(gateway_url)
        self.current_graph_path = project_root / ".robotstudio" / "current-graph.json"
        self.proposal_path = project_root / ".robotstudio" / "pending-graph-proposal.json"

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "graph_get":
            if self.current_graph_path.exists():
                return {"graph": json.loads(self.current_graph_path.read_text(encoding="utf-8"))}
            return {"graph": None, "note": "No graph has been saved yet."}
        if name == "graph_propose_patch":
            result = self.gateway.request("graph.validate", {"graph": arguments["graph"], "kind": "robot"})
            if not result.get("valid"):
                return {"valid": False, "errors": result.get("errors", [])}
            self.proposal_path.parent.mkdir(parents=True, exist_ok=True)
            self.proposal_path.write_text(
                json.dumps({"summary": arguments.get("summary", ""), "graph": arguments["graph"]}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return {"valid": True, "proposalPath": str(self.proposal_path), "requiresConfirmation": True}
        if name == "ros_topic_list":
            return self.gateway.request("ros.graph.snapshot")
        if name == "ros_topic_echo":
            return self.gateway.request("ros.topic.echo", {
                "topic": arguments["topic"],
                "type": arguments["type"],
                "duration": arguments.get("duration", 2.0),
            })
        if name == "ros_publish":
            if not arguments.get("confirm"):
                return {"published": False, "error": "Explicit confirm=true is required."}
            return self.gateway.request("ros.publish", {
                "topic": arguments["topic"],
                "type": arguments["type"],
                "message": arguments["message"],
            })
        if name == "sim_control":
            return self.gateway.request("sim.control", {"action": arguments["action"]})
        if name == "train_status":
            return self.gateway.request("train.status", {"runId": arguments["runId"]} if arguments.get("runId") else {})
        if name == "build_package":
            if not arguments.get("confirm"):
                return {"started": False, "error": "Explicit confirm=true is required."}
            return self.gateway.request("build.colcon", {
                "workspace": arguments["workspace"],
                "packagesSelect": arguments.get("packagesSelect"),
            })
        if name == "safety_estop":
            return self.gateway.request("safety.estop")
        raise KeyError(f"Unknown tool: {name}")

    def handle(self, request: dict[str, Any]) -> dict[str, Any] | None:
        request_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}
        if method == "initialize":
            return self.response(request_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "robotstudio-mcp", "version": "0.1.0"},
            })
        if method == "notifications/initialized":
            return None
        if method == "ping":
            return self.response(request_id, {})
        if method == "tools/list":
            return self.response(request_id, {"tools": TOOLS})
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            try:
                result = self.call_tool(name, arguments)
                return self.response(request_id, {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                    "isError": False,
                })
            except Exception as exc:
                return self.response(request_id, {
                    "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                    "isError": True,
                })
        if method and request_id is not None:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return None

    @staticmethod
    def response(request_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RobotStudio MCP server")
    parser.add_argument("--gateway", default=os.environ.get("ROBOTSTUDIO_GATEWAY_URL", "ws://127.0.0.1:8765"))
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[1]))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    server = McpServer(Path(args.project_root).resolve(), args.gateway)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}), flush=True)
            continue
        response = server.handle(request)
        if response is not None:
            print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
