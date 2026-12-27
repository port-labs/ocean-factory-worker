import json
from typing import Any

from pytest_httpx import HTTPXMock

from factory.catalog import catalog
from factory.inputs import StartInputs
from factory.worker import ExampleWorker
from tests.conftest import REPORT_URL, start_properties


async def _finish(worker: ExampleWorker, inputs: StartInputs) -> Any:
    session = await worker.dispatch(inputs, None)
    await worker.live[session.id].supervisor
    return session


def _reports(httpx_mock: HTTPXMock) -> list[dict[str, Any]]:
    return [json.loads(request.content) for request in httpx_mock.get_requests()]


async def test_reports_success_with_the_pull_request(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"open": True})
    worker = ExampleWorker("http://localhost:8000", mock_step_seconds=0)

    session = await _finish(worker, StartInputs.model_validate(start_properties()))

    [report] = _reports(httpx_mock)
    assert report["outcome"] == "success"
    assert report["artifacts"] == {"pr_url": "https://github.com/example/repo/pull/1"}
    assert session.status == "ended"
    assert session.pull_request_urls == [report["artifacts"]["pr_url"]]
    assert not worker.live


async def test_runs_without_a_factory_task() -> None:
    worker = ExampleWorker("http://localhost:8000", mock_step_seconds=0)
    session = await _finish(worker, StartInputs(prompt="Just do it"))
    assert session.status == "ended"
    assert session.title == "Just do it"


async def test_closed_try_stops_the_work(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"open": False})
    inputs = StartInputs.model_validate(start_properties())
    inputs.task.report.heartbeat_seconds = 0.01
    worker = ExampleWorker("http://localhost:8000", mock_step_seconds=60)

    session = await _finish(worker, inputs)

    assert [report["progress"] for report in _reports(httpx_mock)] == ["Working"]
    assert session.status == "cancelled"


async def test_failed_checkpoints_leave_the_try_open(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url=REPORT_URL, status_code=422, json={"checks": [{"identifier": "pr"}]}
    )
    worker = ExampleWorker("http://localhost:8000", mock_step_seconds=0)

    session = await _finish(worker, StartInputs.model_validate(start_properties()))

    assert [report["outcome"] for report in _reports(httpx_mock)] == ["success"]
    assert session.status == "error"


async def test_crash_reports_a_retryable_error(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"open": True})

    class CrashingWorker(ExampleWorker):
        async def run(self, inputs: StartInputs, session: Any) -> None:
            raise RuntimeError("out of memory")

    worker = CrashingWorker("http://localhost:8000")
    session = await _finish(worker, StartInputs.model_validate(start_properties()))

    [report] = _reports(httpx_mock)
    assert report["outcome"] == "error"
    assert report["retry"] is True
    assert report["reason"] == "out of memory"
    assert catalog.sessions[session.id].status == "error"
