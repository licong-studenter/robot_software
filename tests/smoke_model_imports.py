from __future__ import annotations

import shutil
import sys
from pathlib import Path

from robotstudio_gateway.model_library import ModelLibrary


def main() -> int:
    project = Path(r"C:\Users\30697\Desktop\机器人软件\RobotStudio")
    library = ModelLibrary(project)
    models = library.list_models(query="so_arm")["models"]
    if not models:
        raise RuntimeError("so_arm model not found")
    model = models[0]
    workspace = Path(r"C:\dev\robotstudio_workspaces\model-import-smoke")
    if workspace.exists():
        shutil.rmtree(workspace)
    try:
        ros = library.import_ros(model["id"], str(workspace))
        node = library.import_node(model["id"], str(workspace))
        sim = library.import_sim(model["id"], xacro_args={"type": "so101"})
        training = library.import_training(model["id"])
        exported = library.export_zip(model["id"])
        print("ros:", ros)
        print("node:", node["launchFile"])
        print("sim:", {"xmlPath": sim["xmlPath"], "nq": sim["nq"], "nu": sim["nu"]})
        print("training:", training["environment"])
        print("export:", exported)
        assert Path(ros["path"]).exists()
        assert Path(node["launchFile"]).exists()
        assert Path(sim["xmlPath"]).exists()
        assert Path(training["environment"]["xml"]).exists()
        assert Path(exported["path"]).exists()
        print("MODEL IMPORT SMOKE TEST PASSED")
        return 0
    finally:
        if workspace.exists():
            shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
