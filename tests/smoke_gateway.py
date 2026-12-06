"""End-to-end gateway smoke test against a running RobotStudio gateway."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from websockets.sync.client import connect


class Client:
    def __init__(self, url: str = "ws://127.0.0.1:8765", timeout: float = 5) -> None:
        self.socket = connect(url, open_timeout=5, max_size=8 * 1024 * 1024)
        hello = json.loads(self.socket.recv(timeout=timeout))
        assert hello.get("method") == "hello", hello
        self.next_id = 0

    def request(self, method: str, params: dict | None = None, timeout: float = 60) -> object:
        self.next_id += 1
        request_id = self.next_id
        self.socket.send(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            payload = json.loads(self.socket.recv(timeout=max(0.1, deadline - time.time())))
            if payload.get("id") != request_id:
                continue
            if "error" in payload:
                raise RuntimeError(f"{method}: {payload['error']}")
            return payload["result"]
        raise TimeoutError(method)


def main() -> int:
    client = Client()
    info = client.request("system.info")
    print("system.info:", info)
    print("ros.start:", client.request("ros.start"))
    snapshot = client.request("ros.graph.snapshot")
    print("ros snapshot:", {k: len(v) for k, v in snapshot.items() if isinstance(v, list)})
    sim = client.request("sim.load", {"modelId": "pendulum"})
    print("sim.load:", {k: sim[k] for k in ("loaded", "name", "nq", "nu")})
    time.sleep(0.5)
    sim_state = client.request("sim.state")
    print("sim.state time:", sim_state["time"], "qpos:", sim_state["qpos"][:2])
    run = client.request("train.start", {
        "config": {
            "version": 1,
            "name": "smoke-ppo",
            "algorithm": "PPO",
            "environment": {"id": "pendulum"},
            "training": {"totalTimesteps": 1000, "seed": 7},
            "nodes": [],
            "edges": [],
            "dryRun": True,
        }
    })
    print("train.start:", run)
    deadline = time.time() + 30
    last = None
    while time.time() < deadline:
        last = client.request("train.status", {"runId": run["id"]})
        if last["state"] in {"completed", "failed", "stopped"}:
            break
        time.sleep(0.5)
    print("train.status:", {"id": last["id"], "state": last["state"], "metrics": len(last["metrics"]), "checkpoints": len(last["checkpoints"]), "outputDir": last["outputDir"]})
    assert last["state"] == "completed", last
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
