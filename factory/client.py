from __future__ import annotations

import asyncio
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field

from factory.task import Session, Task

CUSTOMER_REPORT_FIELDS = frozenset(
    {
        "stage_run",
        "outcome",
        "artifacts",
        "progress",
        "reason",
        "questions",
        "to",
        "retry",
        "usage",
        "session",
    }
)

FORBIDDEN_CUSTOMER_FIELDS = frozenset(
    {
        "final",
        "timed_out",
        "error",
        "output",
        "claude_session",
        "devin_session",
        "custom_run",
        "work_item",
        "responded_by",
        "executor_url",
    }
)

Outcome = Literal[
    "success",
    "failed",
    "needs_info",
    "changes_requested",
    "error",
]

_MAX_409_RETRIES = 5
_409_BACKOFF_SECONDS = (0.5, 1.0, 2.0, 4.0, 8.0)


class ReportResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    open: bool = True
    ignored: bool = False
    state: str | None = None
    checks: list[Any] = Field(default_factory=list)
    status_code: int = 200


class FactoryReportError(RuntimeError):
    def __init__(self, message: str, status_code: int, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class CheckpointFailed(FactoryReportError):
    """HTTP 422: output checkpoints failed; the try stays open — fix and report again."""

    def __init__(self, checks: list[Any], body: Any = None) -> None:
        super().__init__(
            "Factory report checkpoints failed; fix artifacts and report again",
            status_code=422,
            body=body,
        )
        self.checks = checks


def factory_report_url(work_item_identifier: str, api_base_url: str) -> str:
    base = api_base_url.rstrip("/")
    encoded = quote(work_item_identifier, safe="")
    return f"{base}/factory/work-items/{encoded}/report"


def customer_report_body(
    task: Task,
    *,
    outcome: Outcome | None = None,
    artifacts: dict[str, Any] | None = None,
    progress: str | None = None,
    reason: str | None = None,
    questions: Any = None,
    to: Any = None,
    retry: bool | None = None,
    usage: dict[str, Any] | None = None,
    session: Session | dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the customer-allowed report subset. Forbidden keys are dropped."""
    body: dict[str, Any] = {"stage_run": task.stage_run}
    if outcome is not None:
        body["outcome"] = _require_outcome(outcome)
    if artifacts is not None:
        body["artifacts"] = artifacts
    if progress is not None:
        body["progress"] = progress
    if reason is not None:
        body["reason"] = reason
    if questions is not None:
        body["questions"] = questions
    if to is not None:
        body["to"] = to
    if retry is not None:
        body["retry"] = retry
    if usage is not None:
        body["usage"] = usage
    if session is not None:
        body["session"] = (
            session.model_dump() if isinstance(session, Session) else session
        )
    if extra:
        body.update(extra)
    return {
        key: value
        for key, value in body.items()
        if key in CUSTOMER_REPORT_FIELDS and key not in FORBIDDEN_CUSTOMER_FIELDS
    }


def _require_outcome(outcome: str) -> Outcome:
    match outcome:
        case "success" | "failed" | "needs_info" | "changes_requested" | "error":
            return outcome
        case _ as unreachable:
            raise ValueError(f"Unsupported factory outcome: {unreachable!r}")


def _parse_response(status_code: int, payload: Any) -> ReportResponse:
    data = payload if isinstance(payload, dict) else {}
    raw_checks = data.get("checks")
    checks: list[Any] = raw_checks if isinstance(raw_checks, list) else []
    return ReportResponse(
        open=bool(data.get("open", True)),
        ignored=bool(data.get("ignored", False)),
        state=data.get("state") if isinstance(data.get("state"), str) else None,
        checks=checks,
        status_code=status_code,
    )


async def _port_report_headers() -> dict[str, str]:
    from port_ocean.context.ocean import ocean

    headers = dict(await ocean.port_client.auth.headers())
    headers.setdefault("Content-Type", "application/json")
    headers.setdefault("Accept", "application/json")
    return headers


async def _trusted_factory_report_url(task: Task) -> str:
    from port_ocean.context.ocean import ocean

    return factory_report_url(
        task.work_item.identifier,
        ocean.port_client.auth.api_url,
    )


async def report_work_item(
    task: Task,
    *,
    client: httpx.AsyncClient | None = None,
    outcome: Outcome | None = None,
    artifacts: dict[str, Any] | None = None,
    progress: str | None = None,
    reason: str | None = None,
    questions: Any = None,
    to: Any = None,
    retry: bool | None = None,
    usage: dict[str, Any] | None = None,
    session: Session | dict[str, Any] | None = None,
) -> ReportResponse:
    """POST the customer report subset using the Ocean install's Port API credentials."""
    body = customer_report_body(
        task,
        outcome=outcome,
        artifacts=artifacts,
        progress=progress,
        reason=reason,
        questions=questions,
        to=to,
        retry=retry,
        usage=usage,
        session=session,
    )
    headers = await _port_report_headers()
    url = await _trusted_factory_report_url(task)
    owns_client = client is None
    if client is not None:
        http = client
    else:
        from port_ocean.context.ocean import ocean

        http = ocean.port_client.client
    try:
        return await _post_with_409_retry(http, url, headers, body)
    finally:
        if owns_client and client is not None:
            await http.aclose()


async def _post_with_409_retry(
    http: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
) -> ReportResponse:
    last_error: FactoryReportError | None = None
    for attempt in range(_MAX_409_RETRIES + 1):
        response = await http.post(url, headers=headers, json=body)
        status = response.status_code
        payload: Any
        try:
            payload = response.json()
        except Exception:
            payload = response.text

        if status == 200:
            return _parse_response(status, payload)
        if status == 422:
            raw_checks = payload.get("checks") if isinstance(payload, dict) else None
            failed_checks: list[Any] = (
                raw_checks if isinstance(raw_checks, list) else []
            )
            raise CheckpointFailed(failed_checks, body=payload)
        if status == 409:
            last_error = FactoryReportError(
                "Factory report conflict (409); retrying",
                status_code=409,
                body=payload,
            )
            if attempt < _MAX_409_RETRIES:
                delay = _409_BACKOFF_SECONDS[
                    min(attempt, len(_409_BACKOFF_SECONDS) - 1)
                ]
                await asyncio.sleep(delay)
                continue
            raise last_error
        raise FactoryReportError(
            f"Factory report failed with HTTP {status}",
            status_code=status,
            body=payload,
        )
    raise last_error or FactoryReportError("Factory report failed", status_code=0)
