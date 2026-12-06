"""Verify the AI proxy against a local OpenAI-compatible mock endpoint."""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from smoke_gateway import Client


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        assert body["model"] == "mock-coder"
        payload = json.dumps({
            "model": "mock-coder",
            "choices": [{"message": {"content": "这是来自本地 mock 模型的 ROS 2 回答。"}}],
            "usage": {"total_tokens": 12},
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args) -> None:
        return


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = Client()
        result = client.request("ai.chat", {
            "provider": "openai",
            "model": "mock-coder",
            "baseUrl": f"http://127.0.0.1:{server.server_port}/v1",
            "apiKey": "test-key",
            "messages": [{"role": "user", "content": "解释当前图"}],
            "context": {"rosDistro": "rolling"},
        })
        print(result)
        assert "ROS 2" in result["content"]
        print("AI SMOKE TEST PASSED")
        return 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
