from __future__ import annotations

import uuid
from typing import Any

import httpx
from loguru import logger
from port_ocean.clients.port.utils import handle_port_status_code
from port_ocean.context.ocean import ocean

from factory.catalog import AgentRecord

OUTPUT_AGENT_ID_KEYS = ("agentId", "agent_id", "id")


async def provision_agent(
    *,
    name: str,
    model: str,
    instructions: str | None,
    config: dict[str, Any],
    session_base_url: str,
) -> AgentRecord:
    """Create an agent instance and return catalog-shaped data.

    When ``agentGoldenPathIdentifier`` is set on the install, triggers that Port
    self-service action (your golden path) and reads ``agentId`` from the run
    output. Otherwise uses a deterministic cookie-cutter id for local dev.
    """
    golden_path = ocean.integration_config.get("agent_golden_path_identifier")
    if golden_path:
        agent_id = await invoke_agent_golden_path(
            str(golden_path),
            name=name,
            model=model,
            instructions=instructions,
            config=config,
        )
    else:
        agent_id = f"agent_{uuid.uuid4().hex[:12]}"

    base = session_base_url.rstrip("/")
    return AgentRecord(
        id=agent_id,
        name=name,
        model=model,
        prompt=instructions or name,
        url=f"{base}/agents/{agent_id}",
    )


async def invoke_agent_golden_path(
    identifier: str,
    *,
    name: str,
    model: str,
    instructions: str | None,
    config: dict[str, Any],
) -> str:
    """Run a Port self-service action and return the created agent id from its output."""
    port_client = ocean.port_client
    properties = {
        "name": name,
        "model": model,
        "instructions": instructions,
        **config,
    }
    payload: dict[str, Any] = {"properties": properties}
    response = await port_client.client.post(
        f"{port_client.auth.api_url}/actions/{identifier}/runs",
        json=payload,
        headers=await port_client.auth.headers(),
        timeout=httpx.Timeout(60.0),
    )
    handle_port_status_code(response)
    body = response.json()
    run = body.get("run") if isinstance(body, dict) else None
    output = run.get("output") if isinstance(run, dict) else body
    if not isinstance(output, dict):
        raise RuntimeError(
            f"Golden path action {identifier} did not return an object output with agentId"
        )
    for key in OUTPUT_AGENT_ID_KEYS:
        value = output.get(key)
        if isinstance(value, str) and value:
            return value
    raise RuntimeError(
        f"Golden path action {identifier} output missing agentId "
        f"(tried {', '.join(OUTPUT_AGENT_ID_KEYS)})"
    )


async def provision_agent_mock(
    *,
    name: str,
    model: str,
    instructions: str | None,
    session_base_url: str,
    agent_id: str | None = None,
) -> AgentRecord:
    """Test helper: skip Port and assign a fixed or generated id."""
    resolved = agent_id or f"agent_{uuid.uuid4().hex[:12]}"
    base = session_base_url.rstrip("/")
    logger.debug(f"Mock provision agent {resolved}")
    return AgentRecord(
        id=resolved,
        name=name,
        model=model,
        prompt=instructions or name,
        url=f"{base}/agents/{resolved}",
    )
