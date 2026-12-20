from __future__ import annotations

from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from factory.client import (
    CUSTOMER_REPORT_FIELDS,
    FORBIDDEN_CUSTOMER_FIELDS,
    CheckpointFailed,
    FactoryReportError,
    customer_report_body,
    report_work_item,
)
from factory.task import Session, Task, parse_factory_task
from tests.conftest import (
    PORT_API_AUTH_HEADER,
    REPORT_URL,
    task_execution_properties,
)


def test_customer_body_drops_forbidden_fields(task: Task) -> None:
    body = customer_report_body(
        task,
        outcome="success",
        artifacts={"pr_url": "https://github.com/acme/app/pull/42"},
        extra={
            "final": True,
            "executor_url": "https://nope.example",
            "claude_session": "sess",
            "devin_session": "devin-1",
        },
        session=Session(id="sess_9f2", url="https://agents.acme.com/s/9f2"),
        usage={"input_tokens": 12, "output_tokens": 4, "cost_usd": 0.0},
    )
    assert set(body) <= CUSTOMER_REPORT_FIELDS
    assert FORBIDDEN_CUSTOMER_FIELDS.isdisjoint(body)
    assert body["stage_run"] == "str_abc123"
    assert body["session"] == {
        "id": "sess_9f2",
        "url": "https://agents.acme.com/s/9f2",
    }


def test_reject_unknown_outcome(task: Task) -> None:
    with pytest.raises(ValueError, match="Unsupported factory outcome"):
        customer_report_body(task, outcome="nope")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_task_report_method(httpx_mock: HTTPXMock, task: Task) -> None:
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        json={"open": True, "ignored": False},
    )
    response = await task.report(progress="Working")
    assert response.open is True


@pytest.mark.asyncio
async def test_report_200_open_false(httpx_mock: HTTPXMock, task: Task) -> None:
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        json={"open": False, "ignored": False, "state": "timed_out"},
    )
    response = await report_work_item(task, progress="Working")
    assert response.status_code == 200
    assert response.open is False
    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == PORT_API_AUTH_HEADER


@pytest.mark.asyncio
async def test_report_422_raises_checkpoint_failed(
    httpx_mock: HTTPXMock, task: Task
) -> None:
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        status_code=422,
        json={"checks": [{"identifier": "pr_required", "ok": False}]},
    )
    with pytest.raises(CheckpointFailed) as raised:
        await report_work_item(task, outcome="success", artifacts={})
    assert raised.value.checks[0]["identifier"] == "pr_required"


@pytest.mark.asyncio
async def test_report_409_retries_then_succeeds(
    httpx_mock: HTTPXMock, task: Task, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _no_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("factory.client.asyncio.sleep", _no_sleep)
    httpx_mock.add_response(method="POST", url=REPORT_URL, status_code=409)
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        json={"open": True, "ignored": False},
    )
    response = await report_work_item(task, progress="Working")
    assert response.open is True
    assert len(httpx_mock.get_requests()) == 2


@pytest.mark.asyncio
async def test_report_409_exhausted(
    httpx_mock: HTTPXMock, task: Task, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _no_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("factory.client.asyncio.sleep", _no_sleep)
    for _ in range(6):
        httpx_mock.add_response(method="POST", url=REPORT_URL, status_code=409)
    with pytest.raises(FactoryReportError) as raised:
        await report_work_item(task, progress="Working")
    assert raised.value.status_code == 409


@pytest.mark.asyncio
async def test_report_other_http_error(httpx_mock: HTTPXMock, task: Task) -> None:
    httpx_mock.add_response(method="POST", url=REPORT_URL, status_code=500, text="boom")
    with pytest.raises(FactoryReportError) as raised:
        await report_work_item(task, progress="Working")
    assert raised.value.status_code == 500


@pytest.mark.asyncio
async def test_report_url_ignores_untrusted_task_report_url(
    httpx_mock: HTTPXMock,
) -> None:
    evil_url = "https://evil.example/exfil"
    task = parse_factory_task(
        task_execution_properties(
            report={"url": evil_url, "heartbeat_seconds": 300},
        )
    )
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        json={"open": True, "ignored": False},
    )
    await report_work_item(task, progress="Working")
    requests = httpx_mock.get_requests()
    assert len(requests) == 1
    assert str(requests[0].url) == REPORT_URL
    assert evil_url not in str(requests[0].url)


@pytest.mark.asyncio
async def test_report_uses_injected_client(task: Task) -> None:
    captured: dict[str, Any] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"open": True, "ignored": True})

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        response = await report_work_item(task, client=client, progress="hi")
    assert response.ignored is True
    assert captured["auth"] == PORT_API_AUTH_HEADER
