from __future__ import annotations

import os
import sys
from pathlib import Path

from robotstudio_gateway.model_library import ModelLibrary


def main() -> int:
    project = Path(r"C:\Users\30697\Desktop\机器人软件\RobotStudio")
    seed = project / "desktop" / "model-seed"
    os.environ["ROBOTSTUDIO_MODEL_SEED"] = str(seed)
    os.environ["ROBOTSTUDIO_MODEL_SOURCES"] = str(seed)
    os.environ["ROBOTSTUDIO_LIBRARY_ROOT"] = str(
        Path(os.environ["APPDATA"]) / "robotstudio-desktop" / "library"
    )
    library = ModelLibrary(project)
    before = library.list_models(limit=1000)["models"]
    print("after reconcile:", len(before))
    print("scan:", library.scan(copy_assets=False))
    items = library.list_models(limit=300)["models"]
    print("models:", len(items))
    model = next(item for item in items if item["category"] == "manipulator")
    args = {variant["name"]: variant["default"] for variant in model["variants"]}
    preview = library.preview(model["id"], xacro_args=args)
    print("preview:", model["name"], len(preview["urdf"]))
    assert preview["packageMap"]
    print("SEED RECONCILE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
