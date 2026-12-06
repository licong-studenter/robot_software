import json
from pathlib import Path

import pytest

from robotstudio_runtime.config import ConfigError, TrainConfig


def test_load_valid_config(tmp_path: Path) -> None:
    path = tmp_path / "train.json"
    path.write_text(json.dumps({
        "version": 1,
        "name": "pendulum-ppo",
        "algorithm": "PPO",
        "environment": {"id": "pendulum"},
        "training": {"totalTimesteps": 1000, "seed": 7},
        "nodes": [],
        "edges": [],
    }), encoding="utf-8")
    config = TrainConfig.load(path)
    assert config.algorithm == "PPO"
    assert config.training["seed"] == 7


def test_reject_invalid_algorithm() -> None:
    with pytest.raises(ConfigError):
        TrainConfig.from_dict({
            "version": 1,
            "algorithm": "DQN",
            "environment": {"id": "pendulum"},
            "training": {"totalTimesteps": 10},
        })
