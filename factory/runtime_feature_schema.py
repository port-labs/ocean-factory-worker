from __future__ import annotations

import asyncio
from typing import Any

import httpx
from loguru import logger
from port_ocean.clients.port.utils import handle_port_status_code
from port_ocean.context.ocean import ocean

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

ERROR_VERSION_MISMATCH = "version_mismatch"
ERROR_EXECUTOR_CONFLICT = "executor_conflict"
VERSION_MISMATCH_RETRY_DELAY_SECONDS = 0.5
VERSION_MISMATCH_MAX_ATTEMPTS = 2
REQUEST_TIMEOUT = httpx.Timeout(30.0)


def factory_executor_url(integration_id: str, api_base_url: str) -> str:
    base = api_base_url.rstrip("/")
    return f"{base}/factory/installations/{integration_id}/executor"


def _response_error_code(response: httpx.Response) -> str | None:
    code: str | None = None
    try:
        payload = response.json()
    except Exception:
        return code
    if not isinstance(payload, dict):
        return code
    error = payload.get("error")
    if isinstance(error, dict):
        raw = error.get("code") or error.get("name")
        if isinstance(raw, str):
            code = raw
    elif isinstance(payload.get("code"), str):
        code = payload["code"]
    return code


async def register_factory_executor_feature_schema() -> None:
    integration_id = ocean.app.config.integration.identifier
    version = ocean.port_client.integration_version
    url = factory_executor_url(integration_id, ocean.port_client.auth.api_url)
    body = {
        "version": version,
        "settings_schema": FACTORY_STAGE_SETTINGS_SCHEMA,
    }
    headers = await ocean.port_client.auth.headers()
    client = ocean.port_client.client
    response: httpx.Response | None = None
    for attempt in range(VERSION_MISMATCH_MAX_ATTEMPTS):
        response = await client.put(
            url, json=body, headers=headers, timeout=REQUEST_TIMEOUT
        )
        if not response.is_error:
            break
        if response.status_code == 409:
            code = _response_error_code(response)
            if (
                code == ERROR_VERSION_MISMATCH
                and attempt + 1 < VERSION_MISMATCH_MAX_ATTEMPTS
            ):
                logger.warning(
                    f"Factory executor version_mismatch for {integration_id}; retrying"
                )
                await asyncio.sleep(VERSION_MISMATCH_RETRY_DELAY_SECONDS)
                continue
            if code == ERROR_EXECUTOR_CONFLICT:
                logger.error(
                    f"Factory executor_conflict for {integration_id} ({version}); "
                    "not retrying"
                )
        break
    if response is None:
        raise RuntimeError("factory executor registration did not run")
    handle_port_status_code(response)
    if not response.is_error:
        logger.info(
            f"Registered factory executor for install {integration_id} ({version})"
        )
