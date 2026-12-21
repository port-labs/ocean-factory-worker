from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from factory.runtime_definition_schema import (
    FACTORY_STAGE_SETTINGS_SCHEMA,
    register_factory_executor_definition_schema,
)


def _make_ocean(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    client = MagicMock()
    port_client = MagicMock()
    port_client.client = client
    port_client.auth.api_url = "https://api.getport.io/v1"
    port_client.auth.headers = AsyncMock(
        return_value={"Authorization": "Bearer port-api-token"}
    )
    app_config = MagicMock()
    app_config.integration.identifier = "acme-agents"
    ocean = MagicMock()
    ocean.port_client = port_client
    ocean.app.config = app_config
    monkeypatch.setattr(
        "factory.runtime_definition_schema.ocean",
        ocean,
    )
    return client


def _http_response(status_code: int) -> httpx.Response:
    return httpx.Response(
        status_code,
        request=httpx.Request("POST", "https://api.getport.io"),
    )


@pytest.mark.asyncio
async def test_register_factory_executor_posts_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_ocean(monkeypatch)
    client.post = AsyncMock(return_value=_http_response(200))
    status_spy = MagicMock()
    monkeypatch.setattr(
        "factory.runtime_definition_schema.handle_port_status_code",
        status_spy,
    )

    await register_factory_executor_definition_schema()

    client.post.assert_awaited_once()
    call = client.post.await_args
    assert call.args[0] == (
        "https://api.getport.io/v1/integrations/acme-agents/"
        "runtime-definition-schema/factory-executor/ocean-factory-worker"
    )
    assert call.kwargs["json"] == {
        "settingsSchema": FACTORY_STAGE_SETTINGS_SCHEMA,
    }
    status_spy.assert_called_once()


@pytest.mark.asyncio
async def test_register_factory_executor_error_uses_handle_port_status_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_ocean(monkeypatch)
    failed = _http_response(500)
    client.post = AsyncMock(return_value=failed)
    status_spy = MagicMock(side_effect=lambda response: response.raise_for_status())
    monkeypatch.setattr(
        "factory.runtime_definition_schema.handle_port_status_code",
        status_spy,
    )

    with pytest.raises(httpx.HTTPStatusError):
        await register_factory_executor_definition_schema()

    client.post.assert_awaited_once()
    status_spy.assert_called_once_with(failed)
