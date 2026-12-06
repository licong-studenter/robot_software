from pathlib import Path

import mujoco

from robotstudio_gateway.model_library import ModelLibrary


def make_package(root: Path) -> Path:
    pkg = root / "humanoid" / "Demo" / "demo_robot_description"
    (pkg / "xacro").mkdir(parents=True)
    (pkg / "meshes").mkdir()
    (pkg / "meshes" / "base.stl").write_text("solid demo\nendsolid demo\n", encoding="utf-8")
    (pkg / "package.xml").write_text(
        """<?xml version="1.0"?>
<package format="3">
  <name>demo_robot_description</name>
  <version>1.2.3</version>
  <description>Demo robot description</description>
  <maintainer email="demo@example.com">Demo</maintainer>
  <license>Apache-2.0</license>
  <exec_depend>rclpy</exec_depend>
</package>
""",
        encoding="utf-8",
    )
    (pkg / "README.md").write_text("# Demo Robot\nA test humanoid robot.\n", encoding="utf-8")
    (pkg / "xacro" / "robot.xacro").write_text(
        """<robot name="demo" xmlns:xacro="http://www.ros.org/wiki/xacro">
  <xacro:arg name="variant" default="a"/>
  <link name="base_link"/>
</robot>
""",
        encoding="utf-8",
    )
    return pkg


def test_scan_copy_search_and_favorite(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source"
    library_root = tmp_path / "library"
    make_package(source)
    monkeypatch.setenv("ROBOTSTUDIO_MODEL_SOURCES", str(source))
    monkeypatch.setenv("ROBOTSTUDIO_LIBRARY_ROOT", str(library_root))

    library = ModelLibrary(tmp_path)
    result = library.scan(copy_assets=True)
    assert result["packages"] == 1
    assert result["models"] == 1

    models = library.list_models(query="demo")["models"]
    assert len(models) == 1
    model = library.get_model(models[0]["id"])
    assert model["name"] == "Demo Robot"
    assert model["license_status"] == "known"
    assert model["entrypoints"][0] in {"xacro/robot.xacro", "xacro\\robot.xacro"}
    assert model["variants"] == [{"name": "variant", "default": "a"}]
    assert model["managed_path"]
    assert (Path(model["managed_path"]) / "xacro" / "robot.xacro").exists()
    assert model["files"]

    favorite = library.toggle_favorite(model["id"], True)
    assert favorite["favorite"] is True
    updated = library.update_model(model["id"], {"tags": ["humanoid", "demo"]})
    assert updated["tags"] == ["humanoid", "demo"]


def test_sim_model_adds_actuators_for_movable_joints(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ROBOTSTUDIO_LIBRARY_ROOT", str(tmp_path / "library"))
    library = ModelLibrary(tmp_path)
    urdf = """<robot name="actuator_demo">
  <link name="base_link"/>
  <link name="arm_link">
    <inertial>
      <mass value="1.0"/>
      <inertia ixx="0.01" ixy="0" ixz="0" iyy="0.01" iyz="0" izz="0.01"/>
    </inertial>
  </link>
  <joint name="shoulder" type="revolute">
    <parent link="base_link"/>
    <child link="arm_link"/>
    <origin xyz="0 0 0.2"/>
    <axis xyz="0 0 1"/>
    <limit lower="-1.5" upper="1.5" effort="10" velocity="2"/>
  </joint>
</robot>"""
    sim_path = library._prepare_sim_model("actuator_demo", urdf, tmp_path, {})
    compiled = mujoco.MjModel.from_xml_path(str(sim_path))
    assert compiled.nu == 1
    assert compiled.actuator(0).name == "shoulder_motor"
