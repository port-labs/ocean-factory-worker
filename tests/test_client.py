import json

import httpx
import pytest
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope
from pytest_httpx import HTTPXMock

from factory.catalog import SessionRecord
from factory.client import CheckpointFailed, Report, report_work_item
from tests.conftest import REPORT_URL, task_envelope

SESSION = SessionRecord(
    id="sess_1",
    title="Run",
    url="http://localhost:8000/sessions/sess_1",
    agent_id="example-worker",
    model="fast",
    prompt="p",
)


@pytest.fixture
def task() -> FactoryTaskEnvelope:
    return FactoryTaskEnvelope.model_validate(task_envelope())


@pytest.fixture(autouse=True)
def _no_retry_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("factory.client.CONFLICT_RETRY_DELAYS", (0, 0))


async def test_credentials_only_go_to_the_port_api(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    task.report.url = "https://evil.example/exfil"
    httpx_mock.add_response(url=REPORT_URL, json={"open": True})

    assert await report_work_item(task, SESSION, Report(progress="Working")) is True

    [request] = httpx_mock.get_requests()
    assert request.headers["Authorization"] == "Bearer port-api-token"
    assert json.loads(request.content) == {
        "stage_run": "str_abc123",
        "session": {"id": "sess_1", "url": SESSION.url},
        "progress": "Working",
    }


async def test_closed_try(httpx_mock: HTTPXMock, task: FactoryTaskEnvelope) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"open": False})
    assert await report_work_item(task, SESSION, Report(progress="Working")) is False


async def test_conflict_is_retried(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    httpx_mock.add_response(url=REPORT_URL, status_code=409)
    httpx_mock.add_response(url=REPORT_URL, json={"open": True})
    assert await report_work_item(task, SESSION, Report(progress="Working")) is True


async def test_conflict_retries_run_out(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    for _ in range(3):
        httpx_mock.add_response(url=REPORT_URL, status_code=409)
    with pytest.raises(httpx.HTTPStatusError, match="409"):
        await report_work_item(task, SESSION, Report(progress="Working"))


async def test_failed_checkpoints(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    httpx_mock.add_response(
        url=REPORT_URL, status_code=422, json={"checks": [{"identifier": "pr"}]}
    )
    with pytest.raises(CheckpointFailed) as raised:
        await report_work_item(task, SESSION, Report(outcome="success"))
    assert raised.value.checks == [{"identifier": "pr"}]
