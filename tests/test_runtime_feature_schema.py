from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from factory.runtime_feature_schema import (
    FACTORY_STAGE_SETTINGS_SCHEMA,
    register_factory_executor_feature_schema,
)


@pytest.mark.asyncio
async def test_register_factory_executor_feature_schema_posts_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = MagicMock()
    response.status_code = 200
    response.json = MagicMock(return_value={})
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    port_client = MagicMock()
    port_client.client = client
    port_client.auth.api_url = "https://api.getport.io"
    port_client.auth.headers = AsyncMock(
        return_value={"Authorization": "Bearer port-api-token"}
    )
    app_config = MagicMock()
    app_config.integration.identifier = "acme-agents"
    ocean = MagicMock()
    ocean.port_client = port_client
    ocean.app.config = app_config
    monkeypatch.setattr(
        "factory.runtime_feature_schema.ocean",
        ocean,
    )
    monkeypatch.setattr(
        "factory.runtime_feature_schema.handle_port_status_code",
        lambda _response: None,
    )

    await register_factory_executor_feature_schema()

    client.post.assert_awaited_once()
    call = client.post.await_args
    assert call.args[0] == (
        "https://api.getport.io/v1/integration/acme-agents/"
        "runtime-feature-schema/factory-executor/ocean-factory-worker"
    )
    assert call.kwargs["json"] == {
        "settingsSchema": FACTORY_STAGE_SETTINGS_SCHEMA,
    }
