"""Management transport contract tests."""

from importlib import import_module

import aiohttp
import pytest
from aiohttp import web

api = import_module("custom_components.cliproxyapi-integration.api")


@pytest.mark.allow_hosts(["127.0.0.1"])
@pytest.mark.parametrize("mode", ["success", "denied", "disconnect", "invalid"])
async def test_queue_transport(socket_enabled, aiohttp_server, mode):
    calls = []

    async def queue(request):
        calls.append(request)
        assert request.query["count"] == "100"
        assert request.headers["Authorization"] == "Bearer test-secret"
        if mode == "disconnect":
            request.transport.close()
        if mode == "denied":
            return web.Response(status=403)
        if mode == "invalid":
            return web.json_response({"unexpected": []})
        return web.json_response([])

    app = web.Application()
    app.router.add_get("/v8/management/observability/usage/queue", queue)
    server = await aiohttp_server(app)
    async with aiohttp.ClientSession(middlewares=(api.single_attempt,)) as session:
        client = api.CLIProxyAPIClient(str(server.make_url("/")), "test-secret", session)
        if mode == "success":
            assert await client.async_pop_usage(100) == []
        else:
            errors = {
                "denied": api.CLIProxyAPIAuthenticationError,
                "disconnect": api.CLIProxyAPIConnectionError,
                "invalid": api.CLIProxyAPIResponseError,
            }
            with pytest.raises(errors[mode]):
                await client.async_pop_usage(100)
    assert len(calls) == 1
