import time
from pathlib import Path

from robotstudio_gateway.command_manager import CommandManager
from robotstudio_gateway.process_manager import ProcessManager
from robotstudio_gateway.project_manager import ProjectManager
from robotstudio_gateway.resource_manager import ResourceManager
from robotstudio_gateway.sim import SimManager
from robotstudio_gateway.workspace_manager import WorkspaceManager


def test_command_catalog_and_mujoco_version(tmp_path: Path) -> None:
    workspaces = WorkspaceManager(tmp_path)
    projects = ProjectManager(tmp_path, workspaces)
    processes = ProcessManager()
    sim = SimManager()
    commands = CommandManager(tmp_path, workspaces, projects, processes, sim)
    try:
        ids = {item["id"] for item in commands.catalog()}
        assert {"project.build", "ros.topic.echo", "mujoco.viewer", "ros.doctor"} <= ids
        instance = commands.start("mujoco.version", {})
        deadline = time.time() + 15
        status = None
        while time.time() < deadline:
            status = next((item for item in commands.list() if item["id"] == instance["id"]), None)
            if status and not status["running"]:
                break
            time.sleep(0.2)
        assert status and status["exitCode"] == 0
        logs = commands.logs(instance["id"])["lines"]
        assert any("MuJoCo" in line for line in logs)
    finally:
        processes.stop_all()
        sim.stop()


def test_resource_creation_and_minimal_node(tmp_path: Path) -> None:
    workspaces = WorkspaceManager(tmp_path)
    projects = ProjectManager(tmp_path, workspaces)
    project = projects.create(
        {
            "parentPath": str(tmp_path),
            "projectName": "resource_demo",
            "mode": "full",
            "language": "python",
        }
    )
    resources = ResourceManager(projects)
    package = resources.create_package("demo_nodes", "ament_python")
    node = resources.create_node("demo_nodes", "blank_node", "python")
    launch = resources.create_launch("demo_nodes", "blank")
    scene = resources.create_mjcf("empty_scene")
    cmake_package = resources.create_package("cpp_nodes", "ament_cmake")
    cpp_node = resources.create_node("cpp_nodes", "blank_cpp", "cpp")

    assert Path(package["path"]).exists()
    node_source = Path(node["path"]).read_text(encoding="utf-8")
    assert "create_publisher" not in node_source
    assert "create_subscription" not in node_source
    assert "blank_node = demo_nodes.blank_node:main" in (Path(package["path"]) / "setup.py").read_text(encoding="utf-8")
    assert Path(launch["path"]).exists()
    assert Path(scene["path"]).exists()
    cmake_text = (Path(cmake_package["path"]) / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "add_executable(blank_cpp src/blank_cpp.cpp)" in cmake_text
    assert Path(cpp_node["path"]).exists()
    assert project["path"] == str(tmp_path / "resource_demo")
