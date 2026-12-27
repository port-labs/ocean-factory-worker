"""Create agents through one of your Port self-service actions.

Set ``agentGoldenPathIdentifier`` to an action that:

- accepts ``name``, ``model``, ``instructions`` and any extra ``config`` keys as inputs;
- has a webhook backend with "Synchronized" on, so Port saves the webhook's response;
- answers with JSON that holds the new agent's ``agentId``.
"""

import asyncio
from typing import Any

from port_ocean.clients.port.utils import handle_port_status_code
from port_ocean.context.ocean import ocean
from port_ocean.exceptions.execution_manager import ActionExecutionError

POLL_SECONDS = 3
TIMEOUT_SECONDS = 300


async def _port_run(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    response = await ocean.port_client.client.request(
        method,
        f"{ocean.port_client.auth.api_url}{path}",
        headers=await ocean.port_client.auth.headers(),
        **kwargs,
    )
    handle_port_status_code(response)
    return response.json()["run"]


async def run_agent_golden_path(identifier: str, properties: dict[str, Any]) -> str:
    """Run the action, wait for it to finish and return the ``agentId`` it answered."""
    run = await _port_run(
        "POST", f"/actions/{identifier}/runs", json={"properties": properties}
    )
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            while run["status"] == "IN_PROGRESS" or run["status"].startswith("WAITING"):
                await asyncio.sleep(POLL_SECONDS)
                run = await _port_run("GET", f"/actions/runs/{run['id']}?version=v2")
    except TimeoutError as error:
        raise ActionExecutionError(
            f"Golden path run {run['id']} did not finish in {TIMEOUT_SECONDS} seconds"
        ) from error

    if run["status"] != "SUCCESS":
        raise ActionExecutionError(
            f"Golden path run {run['id']} ended with status {run['status']}"
        )
    response = run.get("response")
    if not isinstance(response, dict) or not response.get("agentId"):
        raise ActionExecutionError(
            f"Golden path run {run['id']} did not answer with an agentId"
        )
    return response["agentId"]
