"""Gymnasium environments backed by MuJoCo or standard control tasks."""

from __future__ import annotations

from typing import Any


def _import_gymnasium() -> Any:
    try:
        import gymnasium as gym
    except ImportError as exc:
        raise RuntimeError(
            "Training dependencies are missing. Run scripts/setup-runtime.ps1 first."
        ) from exc
    return gym


class MujocoXmlEnv:
    """Minimal Gymnasium adapter for a MuJoCo MJCF XML file.

    Observation = qpos + qvel, action = normalized actuator controls.
    The reward defaults to a configurable squared-distance-to-target objective.
    """

    def __init__(self, xml: str, frame_skip: int = 4, max_episode_steps: int = 500,
                 target: list[float] | None = None) -> None:
        gym = _import_gymnasium()
        import mujoco
        import numpy as np

        class _Env(gym.Env):
            metadata = {"render_modes": ["human", "rgb_array"]}

            def __init__(self) -> None:
                self.model = mujoco.MjModel.from_xml_path(xml) if not xml.lstrip().startswith("<") else mujoco.MjModel.from_xml_string(xml)
                self.data = mujoco.MjData(self.model)
                self.frame_skip = frame_skip
                self.max_episode_steps = max_episode_steps
                self.steps = 0
                self._target = np.array(target, dtype=np.float32) if target else np.zeros(self.model.nq, dtype=np.float32)
                obs_dim = self.model.nq + self.model.nv
                act_dim = max(1, self.model.nu)
                self.observation_space = gym.spaces.Box(-np.inf, np.inf, shape=(obs_dim,), dtype=np.float32)
                self.action_space = gym.spaces.Box(-1.0, 1.0, shape=(act_dim,), dtype=np.float32)
                self.renderer = None

            def _obs(self) -> Any:
                return np.concatenate([self.data.qpos, self.data.qvel]).astype(np.float32)

            def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None):
                super().reset(seed=seed)
                mujoco.mj_resetData(self.model, self.data)
                self.steps = 0
                mujoco.mj_forward(self.model, self.data)
                return self._obs(), {}

            def step(self, action: Any):
                self.data.ctrl[:] = action[: self.model.nu]
                for _ in range(self.frame_skip):
                    mujoco.mj_step(self.model, self.data)
                self.steps += 1
                distance = float(np.sum((self.data.qpos[: len(self._target)] - self._target) ** 2))
                reward = -distance
                terminated = distance < 1e-4
                truncated = self.steps >= self.max_episode_steps
                return self._obs(), reward, terminated, truncated, {"distance": distance}

            def render(self):
                if self.renderer is None:
                    self.renderer = mujoco.Renderer(self.model)
                self.renderer.update_scene(self.data)
                return self.renderer.render()

            def close(self):
                self.renderer = None

        self._env = _Env()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._env, name)


def make_env(environment: dict[str, Any], seed: int = 0) -> Any:
    gym = _import_gymnasium()
    env_id = environment.get("id", "pendulum")
    frame_skip = int(environment.get("frameSkip", 4))
    max_steps = int(environment.get("maxEpisodeSteps", 500))
    if env_id == "pendulum":
        return gym.make("Pendulum-v1", render_mode=None, g=9.81)
    if env_id == "cartpole":
        return gym.make("CartPole-v1", render_mode=None)
    if env_id == "mujoco-xml":
        xml = environment.get("xml")
        if not xml:
            raise RuntimeError("environment.xml is required for mujoco-xml")
        return MujocoXmlEnv(xml, frame_skip=frame_skip, max_episode_steps=max_steps)
    raise RuntimeError(f"Unknown environment: {env_id}")
