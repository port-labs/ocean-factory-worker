from __future__ import annotations

from typing import Any

import httpx
from loguru import logger
from port_ocean.clients.port.utils import handle_port_status_code
from port_ocean.context.ocean import ocean

FACTORY_EXECUTOR_FEATURE_IDENTIFIER = "ocean-factory-worker"

FACTORY_STAGE_SETTINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "model": {
            "type": "string",
            "title": "Model",
            "default": "fast",
        },
        "playbook": {
            "type": "string",
            "title": "Playbook",
        },
    },
}

REQUEST_TIMEOUT = httpx.Timeout(30.0)


def factory_executor_url(integration_id: str, api_base_url: str) -> str:
    base = api_base_url.rstrip("/")
    return (
        f"{base}/integration/{integration_id}/runtime-feature-schema/"
        f"factory-executor/{FACTORY_EXECUTOR_FEATURE_IDENTIFIER}"
    )


async def register_factory_executor_feature_schema() -> None:
    integration_id = ocean.app.config.integration.identifier
    url = factory_executor_url(integration_id, ocean.port_client.auth.api_url)
    payload = {"settingsSchema": FACTORY_STAGE_SETTINGS_SCHEMA}
    response = await ocean.port_client.client.post(
        url,
        json=payload,
        headers=await ocean.port_client.auth.headers(),
        timeout=REQUEST_TIMEOUT,
    )
    handle_port_status_code(response)
    logger.info(
        f"Upserted factory executor feature schema for {FACTORY_EXECUTOR_FEATURE_IDENTIFIER}"
    )