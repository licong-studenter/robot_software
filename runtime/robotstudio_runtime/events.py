"""JSON-lines event protocol used by the gateway and the UI."""

from __future__ import annotations

import json
import sys
from typing import Any


def emit(event_type: str, **fields: Any) -> None:
    payload = {"type": event_type, **fields}
    print(json.dumps(payload, ensure_ascii=False), file=sys.stdout, flush=True)


def metric(step: int, **values: float) -> None:
    emit("metric", step=step, values=values)


def checkpoint(path: str, step: int, kind: str = "model") -> None:
    emit("checkpoint", path=path, step=step, kind=kind)


def log(message: str, level: str = "info") -> None:
    emit("log", level=level, message=message)
