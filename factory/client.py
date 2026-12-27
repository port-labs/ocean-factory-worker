"""Report a try's progress and outcome to the factory."""

import asyncio
from typing import Any, Literal
from urllib.parse import quote

import httpx
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope
from pydantic import BaseModel

from factory.catalog import SessionRecord

CONFLICT_RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0, 8.0)


class Report(BaseModel):
    outcome: (
        Literal["success", "failed", "needs_info", "changes_requested", "error"] | None
    ) = None
    progress: str | None = None
    artifacts: dict[str, Any] | None = None
    usage: dict[str, Any] | None = None
    reason: str | None = None
    questions: Any = None
    to: Any = None
    retry: bool | None = None


class CheckpointFailed(RuntimeError):
    """The try stays open: fix the artifacts and report again."""

    def __init__(self, checks: list[Any]) -> None:
        super().__init__(f"Factory checkpoints failed: {checks}")
        self.checks = checks


async def report_work_item(
    task: FactoryTaskEnvelope, session: SessionRecord, report: Report
) -> bool:
    """Send a report. Returns False once the try is closed and the work should stop."""
    # task.report.url arrives as a run input, so it must never receive our credentials.
    url = (
        f"{ocean.port_client.auth.api_url}/factory/work-items/"
        f"{quote(task.work_item.identifier, safe='')}/report"
    )
    body = {
        "stage_run": task.stage_run,
        "session": {"id": session.id, "url": session.url},
        **report.model_dump(exclude_none=True),
    }
    for delay in (*CONFLICT_RETRY_DELAYS, None):
        response = await ocean.port_client.client.post(
            url, json=body, headers=await ocean.port_client.auth.headers()
        )
        if response.status_code != httpx.codes.CONFLICT or delay is None:
            break
        await asyncio.sleep(delay)
    if response.status_code == httpx.codes.UNPROCESSABLE_ENTITY:
        raise CheckpointFailed(response.json().get("checks", []))
    response.raise_for_status()
    return response.json().get("open", True)
