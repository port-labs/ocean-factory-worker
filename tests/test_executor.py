from __future__ import annotations

import asyncio
import json

import pytest
from pytest_httpx import HTTPXMock

from factory.catalog import catalog, catalog_identifier
from factory.task import Session, parse_factory_task
from factory.worker import ExampleWorker
from tests.conftest import REPORT_URL, task_execution_properties


def _success_payload() -> dict[str, object]:
    return {"open": True, "ignored": False, "state": "accepted"}


@pytest.mark.asyncio
async def test_dispatch_returns_before_report(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(method="POST", url=REPORT_URL, json=_success_payload())
    worker = ExampleWorker(mock_step_seconds=0.2)
    task = parse_factory_task(task_execution_properties())
    started = asyncio.get_event_loop().time()
    session = await worker.dispatch(task)
    elapsed = asyncio.get_event_loop().time() - started
    assert elapsed < 0.15
    assert session.id.startswith("sess_")
    assert session.url.endswith(session.id)
    live = worker.live(session.id)
    assert live is not None
    await asyncio.wait_for(live.background, timeout=2)  # type: ignore[arg-type]
    requests = httpx_mock.get_requests()
    assert requests
    payloads = [json.loads(request.content) for request in requests]
    assert any(payload.get("outcome") == "success" for payload in payloads)
    assert any((payload.get("artifacts") or {}).get("pr_url") for payload in payloads)
    record = catalog.get_session(session.id)
    assert record is not None
    assert record.status == "ended"
    assert record.input_tokens == 12
    assert record.cost_usd == 0.0
    assert record.pull_request_urls == ["https://github.com/example/repo/pull/1"]
    prs = catalog.list_pull_requests()
    assert len(prs) == 1
    assert prs[0]["catalog_id"] == "github:example/repo#1"


@pytest.mark.asyncio
async def test_open_false_stops_loop(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        json={"open": False, "ignored": False, "state": "cancelled"},
    )
    worker = ExampleWorker(mock_step_seconds=1.0)
    task = parse_factory_task(task_execution_properties())
    # Force a heartbeat before the mock finishes: interval 0, long mock step.
    task.reporting.heartbeat_seconds = 0
    session = await worker.dispatch(task)
    live = worker.live(session.id)
    assert live is not None
    await asyncio.wait_for(live.background, timeout=2)  # type: ignore[arg-type]
    assert worker.live(session.id) is None
    assert httpx_mock.get_requests()


@pytest.mark.asyncio
async def test_abort_after_restart_terminates_provider_session() -> None:
    worker = ExampleWorker(mock_step_seconds=30.0)
    task = parse_factory_task(task_execution_properties())
    session = await worker.start(task)
    await worker.provider_client.attach_session_trace(session.id, task.stage_run)
    worker._live.clear()
    aborted = await worker.abort(session.id)
    assert aborted is True
    record = catalog.get_session(session.id)
    assert record is not None
    assert record.status == "cancelled"


@pytest.mark.asyncio
async def test_abort_cancels_live_work() -> None:
    worker = ExampleWorker(mock_step_seconds=5.0)
    task = parse_factory_task(task_execution_properties())
    session = await worker.dispatch(task)
    background = worker.live(session.id).background if worker.live(session.id) else None
    assert await worker.abort(session.id) is True
    if background is not None:
        try:
            await asyncio.wait_for(asyncio.shield(background), timeout=2)
        except (asyncio.CancelledError, TimeoutError, Exception):
            pass
    for _ in range(50):
        if worker.live(session.id) is None:
            break
        await asyncio.sleep(0.02)
    assert worker.live(session.id) is None


@pytest.mark.asyncio
async def test_continue_reuses_session() -> None:
    worker = ExampleWorker(mock_step_seconds=0.01)
    first = parse_factory_task(task_execution_properties())
    session = await worker.start(first)
    continued = parse_factory_task(
        task_execution_properties(session={"continue": session.id})
    )
    again = await worker.start(continued)
    assert again.id == session.id
    assert again.url == session.url


@pytest.mark.asyncio
async def test_checkpoint_failed_retries_once(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=REPORT_URL,
        status_code=422,
        json={"checks": [{"identifier": "pr_required"}]},
    )
    httpx_mock.add_response(method="POST", url=REPORT_URL, json=_success_payload())
    worker = ExampleWorker(mock_step_seconds=0.01)
    task = parse_factory_task(task_execution_properties())
    session = await worker.dispatch(task)
    live = worker.live(session.id)
    assert live is not None
    await asyncio.wait_for(live.background, timeout=2)  # type: ignore[arg-type]
    assert len(httpx_mock.get_requests()) == 2


def test_catalog_identifier() -> None:
    assert catalog_identifier("example-worker") == "external_worker:example-worker"
    assert (
        catalog_identifier("external_worker:example-worker")
        == "external_worker:example-worker"
    )


@pytest.mark.asyncio
async def test_mock_run_uses_stage_config_model_default() -> None:
    worker = ExampleWorker(mock_step_seconds=0.01)
    task = parse_factory_task(
        task_execution_properties(stage={"identifier": "fix", "config": {}})
    )
    session = await worker.start(task)
    record = catalog.get_session(session.id)
    assert record is not None
    assert record.model == "mock"


def test_session_model() -> None:
    session = Session(id="sess_1", url="http://localhost:8000/sessions/sess_1")
    assert session.model_dump() == {
        "id": "sess_1",
        "url": "http://localhost:8000/sessions/sess_1",
    }
