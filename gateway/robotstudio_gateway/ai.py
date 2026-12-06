"""OpenAI-compatible chat proxy for cloud and local model providers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


SYSTEM_PROMPT = """You are RobotStudio AI, an expert ROS 2, MuJoCo and reinforcement-learning engineer.
You help the user build robot software inside RobotStudio.

Rules:
- Prefer ROS 2 Rolling, rclpy, ament_python and std_msgs/geometry_msgs/sensor_msgs.
- Treat the supplied graph JSON as the source of truth.
- When proposing a graph edit, return a complete valid RobotStudio graph in one ```json fenced block.
- The graph must have version=1, name, nodes[] and edges[]. Node types are publisher, subscriber, timer,
  service_server, service_client, action_client, parameter, python_function. Edge kinds are topic, service,
  action, data. Never omit existing nodes unless the user explicitly asks to remove them.
- Explain safety-sensitive actions. Do not claim a motor command, build, launch or training run has executed.
- Answer in the user's language.
"""


class AiError(RuntimeError):
    pass


def chat(
    messages: list[dict[str, str]],
    *,
    provider: str = "openai",
    model: str = "gpt-4.1-mini",
    base_url: str = "https://api.openai.com/v1",
    api_key: str = "",
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not model:
        raise AiError("model is required")
    if provider == "openai" and not api_key:
        raise AiError("Cloud provider requires an API key. Switch to Ollama for local inference.")
    if provider not in {"openai", "ollama"}:
        raise AiError(f"Unsupported provider: {provider}")

    context_message = {
        "role": "system",
        "content": "RobotStudio context:\n" + json.dumps(context or {}, ensure_ascii=False),
    }
    body = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, context_message, *messages],
        "temperature": 0.2,
    }
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise AiError(f"Model request failed ({exc.code}): {detail[:1000]}") from exc
    except urllib.error.URLError as exc:
        raise AiError(f"Cannot reach model endpoint {url}: {exc.reason}") from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AiError(f"Unexpected model response: {str(payload)[:800]}") from exc
    return {
        "content": content,
        "model": payload.get("model", model),
        "usage": payload.get("usage", {}),
    }
