"""MuJoCo simulation host with ROS joint-state publishing and rendered frames."""

from __future__ import annotations

import base64
import io
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

os.environ.setdefault("MUJOCO_GL", "glfw")

import mujoco
import numpy as np
from PIL import Image


BUILTIN_PENDULUM = """
<mujoco model="robotstudio_pendulum">
  <option timestep="0.01" gravity="0 0 -9.81"/>
  <visual><global offwidth="960" offheight="640"/></visual>
  <worldbody>
    <light pos="0 0 3" dir="0 0 -1"/>
    <geom type="plane" size="2 2 0.1" rgba=".18 .2 .24 1"/>
    <body name="pole" pos="0 0 0.6">
      <joint name="hinge" type="hinge" axis="0 1 0"/>
      <geom type="capsule" fromto="0 0 -0.5 0 0 0.5" size="0.05" rgba="0.95 0.45 0.18 1"/>
      <body name="tip" pos="0 0 0.5">
        <geom type="sphere" size="0.08" rgba="0.2 0.8 0.9 1"/>
      </body>
    </body>
  </worldbody>
  <actuator>
    <motor joint="hinge" name="hinge_motor" ctrlrange="-2 2"/>
  </actuator>
</mujoco>
"""

JOINT_TYPES = {
    int(mujoco.mjtJoint.mjJNT_FREE): "free",
    int(mujoco.mjtJoint.mjJNT_BALL): "ball",
    int(mujoco.mjtJoint.mjJNT_SLIDE): "slide",
    int(mujoco.mjtJoint.mjJNT_HINGE): "hinge",
}


class SimManager:
    def __init__(self, publish_joint_state: Callable[[list[str], np.ndarray, np.ndarray, float], None] | None = None) -> None:
        self._publish = publish_joint_state or (lambda *_args: None)
        self._lock = threading.RLock()
        self._model: mujoco.MjModel | None = None
        self._data: mujoco.MjData | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._paused = False
        self._loaded = False
        self._name = "none"
        self._model_id = "none"
        self._source_model_id: str | None = None
        self._metadata: dict[str, Any] = {}
        self._control: dict[str, float] = {}
        self._renderer: mujoco.Renderer | None = None
        self._camera: mujoco.MjvCamera | None = None
        self._renderer_dirty = False
        self._renderer_error: str | None = None
        self._frame_data_url: str | None = None
        self._frame_id = 0
        self._frame_width = 0
        self._frame_height = 0

    def load(
        self,
        model_id: str = "pendulum",
        xml: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if xml:
                self._model = mujoco.MjModel.from_xml_string(xml)
                self._model_id = model_id or "custom"
            elif model_id == "pendulum":
                self._model = mujoco.MjModel.from_xml_string(BUILTIN_PENDULUM)
                self._model_id = "pendulum"
            else:
                path = Path(model_id)
                self._model = mujoco.MjModel.from_xml_path(str(path))
                self._model_id = path.stem
            self._metadata = metadata or (
                {"xmlPath": str(Path(model_id).resolve())}
                if model_id != "pendulum" and not xml
                else {}
            )
            self._name = str(self._metadata.get("name") or self._model_id)
            self._source_model_id = self._metadata.get("sourceModelId")
            self._data = mujoco.MjData(self._model)
            mujoco.mj_forward(self._model, self._data)
            self._loaded = True
            self._paused = False
            self._control.clear()
            self._renderer_dirty = True
            self._renderer_error = None
            self._frame_data_url = None
            self._frame_id = 0
            self._frame_width = 0
            self._frame_height = 0
            self._ensure_thread()
            return self.state()

    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="robotstudio-sim", daemon=True)
        self._thread.start()

    def _make_renderer(self) -> None:
        assert self._model is not None
        if self._renderer is not None:
            try:
                self._renderer.close()
            except Exception:
                pass
        self._renderer = mujoco.Renderer(self._model, height=480, width=640)
        self._frame_width = 640
        self._frame_height = 480
        camera = mujoco.MjvCamera()
        camera.type = mujoco.mjtCamera.mjCAMERA_FREE
        camera.lookat[:] = self._model.stat.center
        extent = max(float(self._model.stat.extent), 0.3)
        camera.distance = extent * 1.35
        camera.azimuth = 135
        camera.elevation = -20
        self._camera = camera
        self._renderer_dirty = False

    def _render_frame(self) -> None:
        if self._model is None or self._data is None:
            return
        if self._renderer_dirty or self._renderer is None:
            self._make_renderer()
        if self._renderer is None or self._camera is None:
            return
        self._renderer.update_scene(self._data, camera=self._camera)
        pixels = self._renderer.render()
        height, width = pixels.shape[:2]
        mask = pixels.max(axis=2) > 6
        y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        top = np.array([242, 247, 251], dtype=np.float32)
        bottom = np.array([218, 231, 242], dtype=np.float32)
        background = (top[None, None, :] * (1.0 - y[:, :, None]) + bottom[None, None, :] * y[:, :, None])
        image = np.where(mask[:, :, None], pixels.astype(np.float32), background).astype(np.uint8)
        buffer = io.BytesIO()
        Image.fromarray(image).save(buffer, format="JPEG", quality=80, optimize=True)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        self._frame_data_url = f"data:image/jpeg;base64,{encoded}"
        self._frame_id += 1
        self._renderer_error = None

    def _loop(self) -> None:
        last = time.perf_counter()
        while self._running:
            with self._lock:
                if not self._loaded or self._model is None or self._data is None:
                    time.sleep(0.02)
                    continue
                if not self._paused:
                    for name, value in self._control.items():
                        try:
                            actuator_id = mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_ACTUATOR, name)
                            if actuator_id >= 0:
                                self._data.ctrl[actuator_id] = value
                        except Exception:
                            pass
                    mujoco.mj_step(self._model, self._data)
                qpos = self._data.qpos.copy()
                qvel = self._data.qvel.copy()
                names = [self._model.joint(i).name for i in range(self._model.njnt)]
                sim_time = float(self._data.time)
            try:
                self._publish(names, qpos, qvel, sim_time)
            except Exception:
                pass
            target = 1.0 / 120.0
            elapsed = time.perf_counter() - last
            if elapsed < target:
                time.sleep(target - elapsed)
            last = time.perf_counter()

    def state(self) -> dict[str, Any]:
        with self._lock:
            if not self._loaded or self._model is None or self._data is None:
                return {
                    "loaded": False,
                    "name": self._name,
                    "modelId": self._model_id,
                    "paused": True,
                    "time": 0.0,
                    "joints": [],
                    "jointInfo": [],
                    "actuators": [],
                }
            joint_info = []
            for index in range(self._model.njnt):
                joint = self._model.joint(index)
                qpos_address = int(self._model.jnt_qposadr[index])
                qvel_address = int(self._model.jnt_dofadr[index])
                joint_info.append(
                    {
                        "name": joint.name or f"joint_{index}",
                        "type": JOINT_TYPES.get(int(self._model.jnt_type[index]), "unknown"),
                        "qposAddress": qpos_address,
                        "qvelAddress": qvel_address,
                        "position": float(self._data.qpos[qpos_address]),
                        "velocity": float(self._data.qvel[qvel_address]),
                    }
                )
            actuators = []
            for index in range(self._model.nu):
                actuator = self._model.actuator(index)
                joint_id = int(self._model.actuator_trnid[index][0])
                joint_name = self._model.joint(joint_id).name if joint_id >= 0 else ""
                limited = bool(self._model.actuator_ctrllimited[index])
                control_range = self._model.actuator_ctrlrange[index]
                control_min = float(control_range[0]) if limited else -1.0
                control_max = float(control_range[1]) if limited else 1.0
                actuators.append(
                    {
                        "name": actuator.name or f"actuator_{index}",
                        "joint": joint_name,
                        "controlMin": control_min,
                        "controlMax": control_max,
                        "value": float(self._data.ctrl[index]),
                    }
                )
            return {
                "loaded": True,
                "name": self._name,
                "modelId": self._model_id,
                "sourceModelId": self._source_model_id,
                "xmlPath": self._metadata.get("xmlPath"),
                "time": float(self._data.time),
                "paused": self._paused,
                "qpos": [float(v) for v in self._data.qpos],
                "qvel": [float(v) for v in self._data.qvel],
                "nq": int(self._model.nq),
                "nv": int(self._model.nv),
                "nu": int(self._model.nu),
                "joints": [item["name"] for item in joint_info],
                "jointInfo": joint_info,
                "actuators": actuators,
            }

    def frame(self) -> dict[str, Any]:
        with self._lock:
            if self._loaded:
                try:
                    self._render_frame()
                except Exception as exc:
                    self._renderer_error = str(exc)
                    self._frame_data_url = None
            return {
                "loaded": self._loaded,
                "frameId": self._frame_id,
                "image": self._frame_data_url,
                "width": self._frame_width,
                "height": self._frame_height,
                "name": self._name,
                "error": self._renderer_error,
            }

    def control(self, action: str) -> dict[str, Any]:
        with self._lock:
            if not self._loaded:
                raise RuntimeError("No MuJoCo model loaded")
            if action == "play":
                self._paused = False
            elif action == "pause":
                self._paused = True
            elif action == "step":
                assert self._model is not None and self._data is not None
                mujoco.mj_step(self._model, self._data)
            elif action == "reset":
                assert self._data is not None
                mujoco.mj_resetData(self._model, self._data)
                mujoco.mj_forward(self._model, self._data)
                self._control.clear()
            elif action == "estop":
                self._paused = True
                self._control.clear()
                assert self._data is not None
                self._data.ctrl[:] = 0
            else:
                raise ValueError(f"Unknown simulation action: {action}")
            return self.state()

    def set_controls(self, controls: dict[str, float]) -> dict[str, Any]:
        with self._lock:
            self._control = {str(k): float(v) for k, v in controls.items()}
            return self.state()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._renderer is not None:
            try:
                self._renderer.close()
            except Exception:
                pass
            self._renderer = None
