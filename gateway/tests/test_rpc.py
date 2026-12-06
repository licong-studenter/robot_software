import pytest

from robotstudio_gateway.rpc import InvalidParams, MethodNotFound, RpcDispatcher


@pytest.mark.asyncio
async def test_dispatches_keyword_and_async_methods() -> None:
    rpc = RpcDispatcher()

    async def add(a: int, b: int) -> int:
        return a + b

    rpc.register("add", add)
    assert await rpc.dispatch("add", {"a": 2, "b": 3}) == 5


@pytest.mark.asyncio
async def test_unknown_method() -> None:
    rpc = RpcDispatcher()
    with pytest.raises(MethodNotFound):
        await rpc.dispatch("missing", {})


@pytest.mark.asyncio
async def test_invalid_params() -> None:
    rpc = RpcDispatcher()
    rpc.register("noargs", lambda: 1)
    with pytest.raises(InvalidParams):
        await rpc.dispatch("noargs", {"unexpected": True})
