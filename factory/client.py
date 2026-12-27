"""Report a try's progress and outcome to the factory."""

import asyncio
from typing import Any, Literal
from urllib.parse import quote

import httpx
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope
from pydantic import BaseModel

BUSY_RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0, 8.0)


class Report(BaseModel):
    """What the factory accepts from an integration. Only ``outcome`` ends a try."""

    outcome: Literal["success", "failed", "needs_info", "changes_requested"] | None = (
        None
    )
    progress: str | None = None
    """One line, up to 280 characters."""
    artifacts: dict[str, Any] | None = None
    """What the try produced, matched against the stage's schema checkpoint."""
    reason: str | None = None
    questions: list[Any] | None = None
    """With ``needs_info``."""
    to: str | None = None
    """With ``changes_requested``: the earlier stage to send the work back to."""
    retry: bool | None = None
    """With ``failed``: whether another try could work."""


class CheckpointFailed(RuntimeError):
    """The artifacts failed the stage's checkpoints. The try stays open for a fixed report."""


async def report_work_item(task: FactoryTaskEnvelope, report: Report) -> bool:
    """Send a report. Returns False if the try is no longer open, so the work should stop."""
    # task.report.url arrives as a run input, so it must never receive our credentials.
    url = (
        f"{ocean.port_client.auth.api_url}/factory/work-items/"
        f"{quote(task.work_item.identifier, safe='')}/report"
    )
    body = {"stage_run": task.stage_run, **report.model_dump(exclude_none=True)}
    for delay in (*BUSY_RETRY_DELAYS, None):
        response = await ocean.port_client.client.post(
            url,
            json=body,
            headers=await ocean.port_client.auth.headers(),
            # Port's client only retries a POST that opts in. A lost outcome would waste the try.
            extensions={"retryable": True},
        )
        # "busy" means another change to the work item holds its lock.
        busy = (
            response.status_code == httpx.codes.CONFLICT
            and response.json().get("error") == "busy"
        )
        if not busy or delay is None:
            break
        await asyncio.sleep(delay)
    if response.status_code == httpx.codes.CONFLICT and not busy:
        return False
    if (
        response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
        and response.json().get("error") == "checks_failed"
    ):
        raise CheckpointFailed(response.json()["message"])
    response.raise_for_status()
    return True
