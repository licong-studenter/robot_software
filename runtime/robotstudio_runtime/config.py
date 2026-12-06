"""Training configuration loading and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    pass


@dataclass
class TrainConfig:
    name: str
    algorithm: str
    environment: dict[str, Any]
    policy: dict[str, Any] = field(default_factory=dict)
    training: dict[str, Any] = field(default_factory=dict)
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TrainConfig":
        if data.get("version") != 1:
            raise ConfigError("training graph version must be 1")
        if data.get("algorithm") not in {"PPO", "SAC", "BC"}:
            raise ConfigError("algorithm must be PPO, SAC or BC")
        if not isinstance(data.get("environment"), dict) or not data["environment"].get("id"):
            raise ConfigError("environment.id is required")
        training = data.get("training") or {}
        if int(training.get("totalTimesteps", 0)) <= 0:
            raise ConfigError("training.totalTimesteps must be positive")
        return cls(
            name=str(data.get("name") or "robotstudio-run"),
            algorithm=str(data["algorithm"]),
            environment=dict(data["environment"]),
            policy=dict(data.get("policy") or {}),
            training=dict(training),
            nodes=list(data.get("nodes") or []),
            edges=list(data.get("edges") or []),
        )

    @classmethod
    def load(cls, path: str | Path) -> "TrainConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
