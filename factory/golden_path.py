"""Provision agents through your own Port self-service action."""

from typing import Any

import httpx
from port_ocean.clients.port.utils import handle_port_status_code
from port_ocean.context.ocean import ocean
from port_ocean.exceptions.execution_manager import ActionExecutionError


async def run_agent_golden_path(identifier: str, properties: dict[str, Any]) -> str:
    """Run the action and return the ``agentId`` from its run output."""
    response = await ocean.port_client.client.post(
        f"{ocean.port_client.auth.api_url}/actions/{identifier}/runs",
        json={"properties": properties},
        headers=await ocean.port_client.auth.headers(),
        timeout=httpx.Timeout(60.0),
    )
    handle_port_status_code(response)
    agent_id = response.json()["run"].get("output", {}).get("agentId")
    if not agent_id:
        raise ActionExecutionError(
            f"Golden path action {identifier} returned no agentId in its run output"
        )
    return agent_id
