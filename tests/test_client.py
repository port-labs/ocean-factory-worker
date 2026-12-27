import json

import httpx
import pytest
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope
from pytest_httpx import HTTPXMock

from factory.client import CheckpointFailed, Report, report_work_item
from tests.conftest import REPORT_URL, task_envelope

PROGRESS = Report(progress="Working")
BUSY = {"ok": False, "error": "busy", "message": "Try again in a moment"}


@pytest.fixture
def task() -> FactoryTaskEnvelope:
    return FactoryTaskEnvelope.model_validate(task_envelope())


@pytest.fixture(autouse=True)
def _no_retry_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("factory.client.BUSY_RETRY_DELAYS", (0, 0))


async def test_credentials_only_go_to_the_port_api(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    task.report.url = "https://evil.example/exfil"
    httpx_mock.add_response(url=REPORT_URL, json={"ok": True, "ignored": False})

    assert await report_work_item(task, PROGRESS) is True

    [request] = httpx_mock.get_requests()
    assert request.headers["Authorization"] == "Bearer port-api-token"
    assert json.loads(request.content) == {
        "stage_run": "fix-sso-login.r1",
        "progress": "Working",
    }


@pytest.mark.parametrize("error", ["stage_run_closed", "awaiting_input"])
async def test_try_that_is_not_open(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope, error: str
) -> None:
    httpx_mock.add_response(url=REPORT_URL, status_code=409, json={"error": error})
    assert await report_work_item(task, PROGRESS) is False


async def test_busy_work_item_is_retried(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    httpx_mock.add_response(url=REPORT_URL, status_code=409, json=BUSY)
    httpx_mock.add_response(url=REPORT_URL, json={"ok": True, "ignored": False})
    assert await report_work_item(task, PROGRESS) is True


async def test_busy_retries_run_out(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    for _ in range(3):
        httpx_mock.add_response(url=REPORT_URL, status_code=409, json=BUSY)
    with pytest.raises(httpx.HTTPStatusError, match="409"):
        await report_work_item(task, PROGRESS)


async def test_failed_checkpoints(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    httpx_mock.add_response(
        url=REPORT_URL,
        status_code=422,
        json={"error": "checks_failed", "message": "pr_url is required"},
    )
    with pytest.raises(CheckpointFailed, match="pr_url is required"):
        await report_work_item(task, Report(outcome="success"))


async def test_invalid_report_is_not_a_checkpoint_failure(
    httpx_mock: HTTPXMock, task: FactoryTaskEnvelope
) -> None:
    httpx_mock.add_response(
        url=REPORT_URL, status_code=422, json={"error": "bad_request"}
    )
    with pytest.raises(httpx.HTTPStatusError, match="422"):
        await report_work_item(task, Report(outcome="success"))
