"""Real PPO smoke training through the gateway."""

from __future__ import annotations

import sys
import time

from smoke_gateway import Client


def main() -> int:
    client = Client()
    run = client.request("train.start", {
        "config": {
            "version": 1,
            "name": "ppo-pendulum-smoke",
            "algorithm": "PPO",
            "environment": {"id": "pendulum", "maxEpisodeSteps": 200},
            "policy": {"hiddenSizes": [32, 32], "activation": "tanh"},
            "training": {
                "totalTimesteps": 10000,
                "seed": 7,
                "learningRate": 0.0003,
                "batchSize": 64,
                "gamma": 0.99,
                "checkpointInterval": 5000,
            },
            "nodes": [],
            "edges": [],
            "dryRun": False,
        },
        "outDir": r"C:\dev\robotstudio_runs\ppo-smoke",
    }, timeout=60)
    print("run:", run)
    deadline = time.time() + 300
    last = None
    while time.time() < deadline:
        last = client.request("train.status", {"runId": run["id"]})
        if last["state"] in {"completed", "failed", "stopped"}:
            break
        time.sleep(2)
    print("final:", {
        "id": last["id"],
        "state": last["state"],
        "metrics": len(last["metrics"]),
        "checkpoints": last["checkpoints"],
        "exitCode": last.get("exitCode"),
        "outputDir": last["outputDir"],
    })
    assert last["state"] == "completed", last
    assert last["checkpoints"], last
    print("TRAIN SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
