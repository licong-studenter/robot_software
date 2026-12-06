"""PPO, SAC and behavior-cloning training loops."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import TrainConfig
from .envs import make_env
from .events import checkpoint, log, metric


def _sb3(config: TrainConfig, env: Any, tensorboard_dir: Path) -> Any:
    try:
        from stable_baselines3 import PPO, SAC
        from stable_baselines3.common.callbacks import BaseCallback
    except ImportError as exc:
        raise RuntimeError(
            "stable-baselines3 is missing. Run scripts/setup-runtime.ps1."
        ) from exc

    class StreamCallback(BaseCallback):
        def __init__(self) -> None:
            super().__init__()
            self.best = float("-inf")

        def _on_step(self) -> bool:
            if self.num_timesteps % 100 == 0:
                metric(self.num_timesteps, timesteps=float(self.num_timesteps))
            for info in self.locals.get("infos", []):
                episode = info.get("episode")
                if episode:
                    metric(
                        self.num_timesteps,
                        timesteps=float(self.num_timesteps),
                        episode_reward=float(episode.get("r", 0.0)),
                        episode_length=float(episode.get("l", 0.0)),
                    )
            interval = int(config.training.get("checkpointInterval", 5000))
            if self.num_timesteps > 0 and self.num_timesteps % interval == 0:
                path = tensorboard_dir / f"checkpoint_{self.num_timesteps}.zip"
                self.model.save(path)
                checkpoint(str(path), self.num_timesteps)
            return True

    training = config.training
    policy_sizes = config.policy.get("hiddenSizes") or [64, 64]
    policy_kwargs = {"net_arch": list(policy_sizes)}
    common = {
        "policy": "MlpPolicy",
        "env": env,
        "verbose": 1,
        "seed": int(training.get("seed", 0)),
        "learning_rate": float(training.get("learningRate", 3e-4)),
        "gamma": float(training.get("gamma", 0.99)),
        "policy_kwargs": policy_kwargs,
    }
    if config.algorithm == "PPO":
        model = PPO(**common, n_steps=min(2048, max(64, int(training.get("batchSize", 64)))))
    elif config.algorithm == "SAC":
        model = SAC(**common, batch_size=int(training.get("batchSize", 64)))
    else:
        raise ValueError(f"Unsupported SB3 algorithm: {config.algorithm}")
    log(f"Training {config.algorithm} for {training['totalTimesteps']} timesteps")
    model.learn(total_timesteps=int(training["totalTimesteps"]), callback=StreamCallback())
    output = tensorboard_dir / "final_model.zip"
    model.save(output)
    checkpoint(str(output), int(training["totalTimesteps"]), "final")
    return model


def run_bc(config: TrainConfig, out_dir: Path) -> dict[str, Any]:
    try:
        import numpy as np
        import torch
        from torch import nn
    except ImportError as exc:
        raise RuntimeError("PyTorch is missing. Run scripts/setup-runtime.ps1.") from exc

    dataset_path = config.training.get("dataset")
    if not dataset_path:
        raise RuntimeError("BC training requires training.dataset (an .npz file)")
    data = np.load(dataset_path)
    observations = torch.as_tensor(data["observations"], dtype=torch.float32)
    actions = torch.as_tensor(data["actions"], dtype=torch.float32)
    sizes = config.policy.get("hiddenSizes") or [128, 128]
    layers: list[nn.Module] = []
    last = observations.shape[1]
    for size in sizes:
        layers.extend([nn.Linear(last, int(size)), nn.Tanh()])
        last = int(size)
    layers.append(nn.Linear(last, actions.shape[1]))
    model = nn.Sequential(*layers)
    optimizer = torch.optim.Adam(model.parameters(), lr=float(config.training.get("learningRate", 1e-3)))
    batch_size = int(config.training.get("batchSize", 128))
    epochs = max(1, int(config.training.get("totalTimesteps", 1000)) // max(1, len(observations)))
    for step in range(epochs):
        indices = torch.randperm(len(observations))[:batch_size]
        prediction = model(observations[indices])
        loss = nn.functional.mse_loss(prediction, actions[indices])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        metric(step, loss=float(loss.detach()), epoch=float(step))
    path = out_dir / "bc_policy.pt"
    torch.save({"state_dict": model.state_dict(), "input_dim": observations.shape[1], "action_dim": actions.shape[1]}, path)
    checkpoint(str(path), epochs, "final")
    return {"checkpoint": str(path)}


def run_training(config: TrainConfig, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "resolved-config.json").write_text(
        json.dumps(config.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if config.algorithm == "BC":
        return run_bc(config, out_dir)
    env = make_env(config.environment, int(config.training.get("seed", 0)))
    try:
        model = _sb3(config, env, out_dir)
        return {"checkpoint": str(out_dir / "final_model.zip"), "algorithm": config.algorithm}
    finally:
        env.close()
