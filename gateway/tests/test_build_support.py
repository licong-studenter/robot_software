from pathlib import Path

from robotstudio_gateway.build_support import prepare_resource_packages


def make_package(root: Path, name: str, cmake: str) -> Path:
    package = root / "src" / name
    package.mkdir(parents=True)
    (package / "package.xml").write_text(
        f"""<package format="3"><name>{name}</name><version>0.1.0</version>
<description>test</description><maintainer email="test@example.com">Test</maintainer>
<license>Apache-2.0</license><buildtool_depend>ament_cmake</buildtool_depend>
<export><build_type>ament_cmake</build_type></export></package>
""",
        encoding="utf-8",
    )
    (package / "CMakeLists.txt").write_text(cmake, encoding="utf-8")
    return package


def test_pure_resource_package_disables_compilers(tmp_path: Path) -> None:
    package = make_package(tmp_path, "pure_resource", "project(pure_resource)\nament_package()\n")
    changed = prepare_resource_packages(tmp_path)
    assert str(package / "CMakeLists.txt") in changed
    assert "project(pure_resource LANGUAGES NONE)" in (package / "CMakeLists.txt").read_text(encoding="utf-8")


def test_compiled_package_is_not_modified(tmp_path: Path) -> None:
    cmake = "project(cpp_package)\nadd_executable(node src/main.cpp)\nament_package()\n"
    package = make_package(tmp_path, "cpp_package", cmake)
    changed = prepare_resource_packages(tmp_path)
    assert changed == []
    assert (package / "CMakeLists.txt").read_text(encoding="utf-8") == cmake
