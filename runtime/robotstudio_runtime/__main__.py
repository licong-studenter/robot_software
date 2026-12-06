"""CLI entry point for RobotStudio training runs."""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

from .config import ConfigError, TrainConfig
from .events import emit, log, metric


def dry_run(config: TrainConfig, out_dir: Path) -> None:
    total = int(config.training["totalTimesteps"])
    log(f"Dry run for {config.algorithm} on {config.environment['id']}")
    for step in range(0, total + 1, max(1, total // 10)):
        metric(step, timesteps=float(step), reward=float(step % 1000) / 1000.0)
        time.sleep(0.01)
    path = out_dir / "dry-run.json"
    path.write_text(json.dumps(config.__dict__, ensure_ascii=False, indent=2), encoding="utf-8")
    emit("checkpoint", path=str(path), step=total, kind="dry-run")
    emit("done", steps=total)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="robotstudio-runtime")
    sub = parser.add_subparsers(dest="command", required=True)
    train = sub.add_parser("train")
    train.add_argument("--config", required=True)
    train.add_argument("--out", required=True)
    train.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = TrainConfig.load(args.config)
        out_dir = Path(args.out).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        if args.dry_run:
            dry_run(config, out_dir)
            return 0
        from .runners import run_training

        result = run_training(config, out_dir)
        emit("done", result=result)
        return 0
    except (ConfigError, RuntimeError, ValueError) as exc:
        emit("error", message=str(exc), traceback=traceback.format_exc())
        return 2
    except Exception as exc:
        emit("error", message=str(exc), traceback=traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
