import json
from unittest.mock import MagicMock

import pytest
from port_ocean.exceptions.execution_manager import (
    ActionExecutionError,
    InvalidActionParametersError,
)
from pytest_httpx import HTTPXMock

from actions.abort_executor import AbortExecutor
from actions.create_executor import CreateExecutor
from actions.start_executor import StartExecutor
from factory.catalog import SessionRecord, catalog
from factory.inputs import StartInputs
from factory.worker import ExampleWorker
from kinds import ObjectKind
from tests.conftest import API_URL, start_properties, workflow_run


async def test_start_passes_sensitive_api_token_to_worker(
    worker: ExampleWorker, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str | None] = []
    original_start = ExampleWorker.start

    async def capture(
        self: ExampleWorker, inputs: StartInputs, port_token: str | None
    ) -> SessionRecord:
        seen.append(inputs.apiToken)
        return await original_start(self, inputs, port_token)

    monkeypatch.setattr(ExampleWorker, "start", capture)
    await StartExecutor().execute(
        workflow_run("start", start_properties(apiToken="resolved-platform-token"))
    )
    assert seen == ["resolved-platform-token"]


async def test_start_dispatches_and_returns_session_id(
    app: MagicMock, worker: ExampleWorker
) -> None:
    run = workflow_run("start", start_properties(model="deep", apiToken="secret"))
    await StartExecutor().execute(run)

    [session] = catalog.sessions.values()
    assert session.model == "deep"
    assert session.title == "Login fails on SSO"
    assert session.id in worker.live
    started = app.port_client.update_run_started.await_args
    assert started.kwargs["extra_output"] == {
        "sessionId": session.id,
        "url": session.url,
    }
    assert app.port_client.report_run_completed.await_args.args[1] is True
    upserted = [call.args[0] for call in app.integration.register_raw.await_args_list]
    assert upserted == [ObjectKind.AGENT, ObjectKind.SESSION]


async def test_start_continues_the_given_session(worker: ExampleWorker) -> None:
    await StartExecutor().execute(workflow_run("start", start_properties()))
    [session] = catalog.sessions.values()
    first_supervisor = worker.live[session.id]

    resume = workflow_run(
        "start", start_properties(sessionId=session.id, prompt="Also add a test")
    )
    await StartExecutor().execute(resume)

    assert list(catalog.sessions) == [session.id]
    assert session.prompt == "Also add a test"
    assert first_supervisor.cancelling()
    assert worker.live[session.id] is not first_supervisor


async def test_start_requires_a_prompt() -> None:
    with pytest.raises(InvalidActionParametersError, match="prompt"):
        await StartExecutor().execute(workflow_run("start", {}))


async def test_abort_stops_the_session_without_reporting(
    app: MagicMock, worker: ExampleWorker, httpx_mock: HTTPXMock
) -> None:
    await StartExecutor().execute(workflow_run("start", start_properties()))
    [session] = catalog.sessions.values()

    await AbortExecutor().execute(workflow_run("abort", {"sessionId": session.id}))

    assert session.status == "cancelled"
    assert not worker.live
    assert not httpx_mock.get_requests()
    completed = app.port_client.report_run_completed.await_args.args
    assert completed[1:] == (True, f"Stopped session {session.id}")


async def test_abort_reaches_sessions_this_process_forgot(
    app: MagicMock, worker: ExampleWorker, monkeypatch: pytest.MonkeyPatch
) -> None:
    terminated = []

    async def terminate(session_id: str) -> None:
        terminated.append(session_id)

    monkeypatch.setattr(worker, "terminate", terminate)
    await AbortExecutor().execute(workflow_run("abort", {"sessionId": "sess_old"}))

    assert terminated == ["sess_old"]
    assert app.port_client.report_run_completed.await_args.args[1] is True


async def test_create_adds_agent(app: MagicMock) -> None:
    run = workflow_run("create", {"name": "Acme", "model": "fast"})
    await CreateExecutor().execute(run)

    agent = catalog.agents[run.output["agentId"]]
    assert agent.instructions == "Acme"
    assert run.output["url"] == f"http://localhost:8000/agents/{agent.id}"
    app.integration.register_raw.assert_awaited_once()


@pytest.fixture
def golden_path(app: MagicMock, monkeypatch: pytest.MonkeyPatch) -> None:
    app.config.integration.config["agent_golden_path_identifier"] = "new_agent"
    monkeypatch.setattr("factory.golden_path.POLL_SECONDS", 0)


@pytest.mark.usefixtures("golden_path")
async def test_create_waits_for_the_golden_path(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url=f"{API_URL}/actions/new_agent/runs",
        status_code=202,
        json={"run": {"id": "r_1", "status": "IN_PROGRESS"}},
    )
    httpx_mock.add_response(
        url=f"{API_URL}/actions/runs/r_1?version=v2",
        json={
            "run": {
                "id": "r_1",
                "status": "SUCCESS",
                "response": {"agentId": "agent_42"},
            }
        },
    )

    run = workflow_run(
        "create", {"name": "Acme", "model": "fast", "config": {"team": "core"}}
    )
    await CreateExecutor().execute(run)

    assert run.output["agentId"] == "agent_42"
    started = httpx_mock.get_requests()[0]
    assert json.loads(started.content)["properties"] == {
        "name": "Acme",
        "model": "fast",
        "team": "core",
    }


@pytest.mark.parametrize(
    "finished_run, error",
    [
        ({"id": "r_1", "status": "FAILURE"}, "ended with status FAILURE"),
        ({"id": "r_1", "status": "SUCCESS"}, "did not answer with an agentId"),
    ],
)
@pytest.mark.usefixtures("golden_path")
async def test_create_fails_when_the_golden_path_does(
    httpx_mock: HTTPXMock, finished_run: dict[str, str], error: str
) -> None:
    httpx_mock.add_response(
        url=f"{API_URL}/actions/new_agent/runs",
        status_code=202,
        json={"run": finished_run},
    )

    with pytest.raises(ActionExecutionError, match=error):
        await CreateExecutor().execute(
            workflow_run("create", {"name": "Acme", "model": "fast"})
        )
    assert list(catalog.agents) == ["example-worker"]
