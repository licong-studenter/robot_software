from __future__ import annotations

import sys
import urllib.request

from smoke_gateway import Client


def main() -> int:
    client = Client(timeout=60)
    print("info", client.request("system.info"))
    listing = client.request("models.list", {"query": "so_arm", "limit": 3})
    print("list", listing["total"], [model["name"] for model in listing["models"]])
    model = listing["models"][0]
    preview = client.request("models.preview", {
        "modelId": model["id"],
        "xacroArgs": {"type": "so101"},
    }, timeout=120)
    print("preview", len(preview["urdf"]), len(preview["packageMap"]))
    validation = client.request("models.validate", {
        "modelId": model["id"],
        "xacroArgs": {"type": "so101"},
    }, timeout=180)
    print("validation", validation["valid"], validation["validation"])
    if model.get("thumbnailUrl"):
        with urllib.request.urlopen(model["thumbnailUrl"], timeout=20) as response:
            print("thumbnail", response.status, len(response.read()))
    print("MODEL RPC SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
