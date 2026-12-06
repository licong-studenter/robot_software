"""Model library scan, preview and validation smoke test."""

from __future__ import annotations

import sys
from pathlib import Path

from robotstudio_gateway.model_library import ModelLibrary


def main() -> int:
    project = Path(r"C:\Users\30697\Desktop\机器人软件\RobotStudio")
    library = ModelLibrary(project)
    scan = library.scan(copy_assets=False)
    print("scan:", scan)
    passed = 0
    for query, args in (
        ("agibot_g1", {"type": "omni-picker"}),
        ("so_arm", {"type": "so101"}),
        ("galaxea_r1", {"enable_wheel_joints": "false"}),
    ):
        models = library.list_models(query=query)["models"]
        if not models:
            print(f"{query}: not found")
            continue
        model = models[0]
        print("model:", {k: model[k] for k in ("id", "name", "category", "license", "entrypoints", "variants")})
        try:
            preview = library.preview(model["id"], xacro_args=args)
            print("preview:", len(preview["urdf"]), len(preview["packageMap"]))
            report = library.validate(model["id"], xacro_args=args)
            print("validation:", {
                "valid": report["valid"],
                "errors": report["errors"][:5],
                "warnings": report["warnings"][:5],
                "stats": report.get("stats"),
                "checks": report.get("validation"),
            })
            assert "robot" in preview["urdf"]
            assert preview["packageMap"]
            passed += 1
        except Exception as exc:
            print(f"{query}: preview failed: {exc}")
    assert passed >= 1
    assert scan["packages"] >= 32
    assert scan["missingSubmodules"] >= 14
    print("MODEL LIBRARY SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
