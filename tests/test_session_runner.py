import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_httpx import HTTPXMock

from factory.catalog import SessionRecord, catalog
from factory.inputs import StartInputs
from factory.worker import ExampleWorker
from kinds import ObjectKind
from tests.conftest import REPORT_URL, start_properties


async def _finish(worker: ExampleWorker, inputs: StartInputs) -> SessionRecord:
    session = await worker.dispatch(inputs, None)
    await worker.live[session.id]
    return session


def _reports(httpx_mock: HTTPXMock) -> list[dict[str, Any]]:
    return [json.loads(request.content) for request in httpx_mock.get_requests()]


def _inputs() -> StartInputs:
    return StartInputs.model_validate(start_properties())


def _worker(mock_step_seconds: float = 0) -> ExampleWorker:
    return ExampleWorker("http://localhost:8000", mock_step_seconds)


async def test_reports_success_with_the_pull_request(
    app: MagicMock, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"ok": True, "ignored": False})
    worker = _worker()

    session = await _finish(worker, _inputs())

    [report] = _reports(httpx_mock)
    assert report == {
        "stage_run": "fix-sso-login.r1",
        "outcome": "success",
        "artifacts": {"pr_url": "https://github.com/example/repo/pull/1"},
    }
    assert session.status == "ended"
    assert session.pull_request_urls == [report["artifacts"]["pr_url"]]
    assert not worker.live
    upserted = [call.args[0] for call in app.integration.register_raw.await_args_list]
    assert upserted == [ObjectKind.SESSION, ObjectKind.PULL_REQUEST]


async def test_runs_without_a_factory_task() -> None:
    session = await _finish(_worker(), StartInputs(prompt="Just do it"))
    assert session.status == "ended"
    assert session.title == "Just do it"


async def test_closed_try_stops_the_session(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    httpx_mock.add_response(
        url=REPORT_URL, status_code=409, json={"error": "stage_run_closed"}
    )
    inputs = _inputs()
    assert inputs.task
    inputs.task.report.heartbeat_seconds = 0.01  # type: ignore[assignment]
    worker = _worker(mock_step_seconds=60)
    terminate = AsyncMock()
    monkeypatch.setattr(worker, "terminate", terminate)

    session = await _finish(worker, inputs)

    assert [report["progress"] for report in _reports(httpx_mock)] == ["Working"]
    assert session.status == "cancelled"
    terminate.assert_awaited_once_with(session.id)


async def test_failed_checkpoints_are_reported_for_the_next_try(
    httpx_mock: HTTPXMock,
) -> None:
    message = 'pr_url: "pr_url" is required'
    httpx_mock.add_response(
        url=REPORT_URL,
        status_code=422,
        json={"error": "checks_failed", "message": message},
    )
    httpx_mock.add_response(url=REPORT_URL, json={"ok": True, "ignored": False})

    session = await _finish(_worker(), _inputs())

    success, failure = _reports(httpx_mock)
    assert success["outcome"] == "success"
    assert failure == {
        "stage_run": "fix-sso-login.r1",
        "outcome": "failed",
        "retry": True,
        "reason": message,
    }
    assert session.status == "failed"


async def test_crash_reports_a_retryable_failure(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"ok": True, "ignored": False})

    class CrashingWorker(ExampleWorker):
        async def run(self, inputs: StartInputs, session: SessionRecord) -> None:
            raise RuntimeError("out of memory")

    worker = CrashingWorker("http://localhost:8000")
    session = await _finish(worker, _inputs())

    [report] = _reports(httpx_mock)
    assert report["outcome"] == "failed"
    assert report["retry"] is True
    assert report["reason"] == "out of memory"
    assert catalog.sessions[session.id].status == "failed"


async def test_unknown_session_starts_a_new_one() -> None:
    inputs = StartInputs(prompt="Continue", sessionId="sess_gone")
    session = await _finish(_worker(), inputs)
    assert session.id != "sess_gone"
