import py_compile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from robotstudio_gateway.project_manager import ProjectCreationError, ProjectManager
from robotstudio_gateway.workspace_manager import WorkspaceManager


def manager(tmp_path: Path) -> ProjectManager:
    workspaces = WorkspaceManager(tmp_path)
    return ProjectManager(tmp_path, workspaces)


def test_skeleton_creates_directories(tmp_path: Path) -> None:
    projects = manager(tmp_path)
    record = projects.create(
        {
            "parentPath": str(tmp_path),
            "projectName": "skeleton_robot",
            "mode": "skeleton",
        }
    )

    root = Path(record["path"])
    assert record["packages"] == []
    assert record["mode"] == "skeleton"
    for directory in ("src", "build", "install", "log", "urdf", "config", "launch", "worlds", "meshes", "scripts"):
        assert (root / directory).is_dir()
    assert (root / "README.md").exists()
    assert (root / ".gitignore").exists()
    assert (root / ".robotstudio" / "project.json").exists()
    ros_graph = projects.load_graph("ros", str(root))
    train_graph = projects.load_graph("train", str(root))
    assert ros_graph["graph"]["nodes"] == []
    assert train_graph["graph"]["nodes"] == []


def test_full_python_project_uses_official_build_types(tmp_path: Path) -> None:
    projects = manager(tmp_path)
    record = projects.create(
        {
            "parentPath": str(tmp_path),
            "projectName": "demo_robot",
            "mode": "full",
            "language": "python",
            "description": "Demo robot",
            "maintainer": "Test Maintainer",
            "maintainerEmail": "test@example.com",
            "license": "Apache-2.0",
        }
    )

    root = Path(record["path"])
    package_types = {package["name"]: package["buildType"] for package in record["packages"]}
    assert package_types == {
        "demo_robot_description": "ament_cmake",
        "demo_robot_bringup": "ament_cmake",
        "demo_robot_application": "ament_python",
    }
    ElementTree.parse(root / "src" / "demo_robot_description" / "urdf" / "demo_robot.urdf")
    ElementTree.parse(root / "src" / "demo_robot_description" / "urdf" / "demo_robot.urdf.xacro")
    assert not (root / "src" / "demo_robot_application" / "demo_robot_application" / "node.py").exists()
    py_compile.compile(str(root / "src" / "demo_robot_application" / "setup.py"), doraise=True)
    py_compile.compile(
        str(root / "src" / "demo_robot_bringup" / "launch" / "display.launch.py"),
        doraise=True,
    )
    tree = projects.tree(str(root))
    assert tree["entries"]


def test_full_cpp_project_uses_ament_cmake_application(tmp_path: Path) -> None:
    projects = manager(tmp_path)
    record = projects.create(
        {
            "parentPath": str(tmp_path),
            "projectName": "cpp_robot",
            "mode": "full",
            "language": "cpp",
        }
    )

    application = next(package for package in record["packages"] if package["role"] == "application")
    assert application["buildType"] == "ament_cmake"
    root = Path(record["path"]) / "src" / "cpp_robot_application"
    assert (root / "CMakeLists.txt").exists()
    assert not (root / "src" / "main.cpp").exists()


def test_project_graph_round_trip(tmp_path: Path) -> None:
    projects = manager(tmp_path)
    record = projects.create({
        "parentPath": str(tmp_path),
        "projectName": "graph_robot",
        "mode": "full",
        "language": "python",
    })
    graph = {
        "version": 1,
        "name": "graph_robot_application",
        "nodes": [{"id": "talker", "type": "publisher", "label": "Talker", "params": {"topic": "/chatter"}}],
        "edges": [],
    }
    saved = projects.save_graph("ros", graph, record["path"])
    assert Path(saved["path"]).exists()
    loaded = projects.load_graph("ros", record["path"])
    assert loaded["exists"] is True
    assert loaded["graph"]["nodes"][0]["id"] == "talker"


def test_non_empty_target_is_rejected(tmp_path: Path) -> None:
    projects = manager(tmp_path)
    target = tmp_path / "occupied"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")

    with pytest.raises(ProjectCreationError, match="not empty"):
        projects.create(
            {
                "parentPath": str(tmp_path),
                "projectName": "occupied",
                "mode": "skeleton",
            }
        )

    assert (target / "keep.txt").read_text(encoding="utf-8") == "keep"
