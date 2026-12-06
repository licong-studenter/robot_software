"""Small JSON-RPC 2.0 dispatcher with typed application errors."""

from __future__ import annotations

import inspect
import traceback
from collections.abc import Awaitable, Callable
from typing import Any


class RpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class MethodNotFound(RpcError):
    def __init__(self, method: str) -> None:
        super().__init__(-32601, f"Method not found: {method}")


class InvalidParams(RpcError):
    def __init__(self, message: str) -> None:
        super().__init__(-32602, message)


class InternalError(RpcError):
    def __init__(self, message: str, data: Any = None) -> None:
        super().__init__(-32603, message, data)


Handler = Callable[..., Any | Awaitable[Any]]


class RpcDispatcher:
    def __init__(self) -> None:
        self._methods: dict[str, Handler] = {}

    def register(self, name: str, handler: Handler) -> None:
        self._methods[name] = handler

    def method(self, name: str) -> Callable[[Handler], Handler]:
        def decorator(handler: Handler) -> Handler:
            self.register(name, handler)
            return handler

        return decorator

    def methods(self) -> list[str]:
        return sorted(self._methods)

    async def dispatch(self, method: str, params: Any) -> Any:
        handler = self._methods.get(method)
        if handler is None:
            raise MethodNotFound(method)
        try:
            if params is None:
                result = handler()
            elif isinstance(params, dict):
                result = handler(**params)
            elif isinstance(params, list):
                result = handler(*params)
            else:
                raise InvalidParams("params must be an object or array")
            if inspect.isawaitable(result):
                result = await result
            return result
        except RpcError:
            raise
        except TypeError as exc:
            raise InvalidParams(str(exc)) from exc
        except Exception as exc:  # pragma: no cover - boundary translation
            raise InternalError(str(exc), traceback.format_exc()) from exc


def success(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def failure(request_id: Any, error: RpcError | Exception) -> dict[str, Any]:
    if isinstance(error, RpcError):
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": error.code, "message": error.message, "data": error.data},
        }
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": -32603, "message": str(error)},
    }


def notification(method: str, params: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "method": method, "params": params}
