from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from factory.runtime_feature_schema import (
    FACTORY_STAGE_SETTINGS_SCHEMA,
    register_factory_executor_feature_schema,
)


def _make_ocean(monkeypatch: pytest.MonkeyPatch) -> tuple[MagicMock, MagicMock]:
    client = MagicMock()
    port_client = MagicMock()
    port_client.client = client
    port_client.auth.api_url = "https://api.getport.io/v1"
    port_client.auth.headers = AsyncMock(
        return_value={"Authorization": "Bearer port-api-token"}
    )
    port_client.integration_version = "0.1.42"
    app_config = MagicMock()
    app_config.integration.identifier = "acme-agents"
    ocean = MagicMock()
    ocean.port_client = port_client
    ocean.app.config = app_config
    monkeypatch.setattr(
        "factory.runtime_feature_schema.ocean",
        ocean,
    )
    return client, port_client


def _http_response(status_code: int, body: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status_code,
        json=body or {},
        request=httpx.Request("PUT", "https://api.getport.io"),
    )


@pytest.mark.asyncio
async def test_register_factory_executor_puts_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = _make_ocean(monkeypatch)
    client.put = AsyncMock(return_value=_http_response(200))
    status_spy = MagicMock()
    monkeypatch.setattr(
        "factory.runtime_feature_schema.handle_port_status_code",
        status_spy,
    )

    await register_factory_executor_feature_schema()

    client.put.assert_awaited_once()
    call = client.put.await_args
    assert (
        call.args[0]
        == "https://api.getport.io/v1/factory/installations/acme-agents/executor"
    )
    assert call.kwargs["json"] == {
        "version": "0.1.42",
        "settings_schema": FACTORY_STAGE_SETTINGS_SCHEMA,
    }
    status_spy.assert_called_once()


@pytest.mark.asyncio
async def test_register_factory_executor_retries_version_mismatch_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = _make_ocean(monkeypatch)
    mismatch = _http_response(409, {"error": {"code": "version_mismatch"}})
    success = _http_response(200)
    client.put = AsyncMock(side_effect=[mismatch, success])
    sleep_spy = AsyncMock()
    monkeypatch.setattr("factory.runtime_feature_schema.asyncio.sleep", sleep_spy)
    status_spy = MagicMock()
    monkeypatch.setattr(
        "factory.runtime_feature_schema.handle_port_status_code",
        status_spy,
    )

    await register_factory_executor_feature_schema()

    assert client.put.await_count == 2
    sleep_spy.assert_awaited_once()
    status_spy.assert_called_once_with(success)


@pytest.mark.asyncio
async def test_register_factory_executor_executor_conflict_no_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = _make_ocean(monkeypatch)
    conflict = _http_response(409, {"error": {"code": "executor_conflict"}})
    client.put = AsyncMock(return_value=conflict)
    sleep_spy = AsyncMock()
    monkeypatch.setattr("factory.runtime_feature_schema.asyncio.sleep", sleep_spy)
    status_spy = MagicMock(side_effect=lambda response: response.raise_for_status())
    monkeypatch.setattr(
        "factory.runtime_feature_schema.handle_port_status_code",
        status_spy,
    )

    with pytest.raises(httpx.HTTPStatusError):
        await register_factory_executor_feature_schema()

    client.put.assert_awaited_once()
    sleep_spy.assert_not_awaited()
    status_spy.assert_called_once_with(conflict)
