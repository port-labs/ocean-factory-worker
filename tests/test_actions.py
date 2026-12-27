import json
from collections.abc import AsyncIterator
from unittest.mock import MagicMock

import pytest
from port_ocean.exceptions.execution_manager import InvalidActionParametersError
from pytest_httpx import HTTPXMock

from actions.abort_executor import AbortExecutor
from actions.create_executor import CreateExecutor
from actions.start_executor import StartExecutor
from factory.catalog import catalog
from factory.worker import ExampleWorker, get_worker
from kinds import ObjectKind
from tests.conftest import API_URL, REPORT_URL, start_properties, workflow_run


@pytest.fixture
async def worker() -> AsyncIterator[ExampleWorker]:
    worker = get_worker()
    worker.mock_step_seconds = 60
    yield worker
    for live in worker.live.values():
        live.supervisor.cancel()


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
    first_supervisor = worker.live[session.id].supervisor

    resume = workflow_run(
        "start", start_properties(sessionId=session.id, prompt="Also add a test")
    )
    await StartExecutor().execute(resume)

    assert list(catalog.sessions) == [session.id]
    assert session.prompt == "Also add a test"
    assert first_supervisor.cancelling()
    assert worker.live[session.id].supervisor is not first_supervisor


async def test_start_requires_a_prompt() -> None:
    with pytest.raises(InvalidActionParametersError, match="prompt"):
        await StartExecutor().execute(workflow_run("start", {}))


async def test_abort_stops_live_session_and_closes_the_try(
    app: MagicMock, worker: ExampleWorker, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url=REPORT_URL, json={"open": False})
    await StartExecutor().execute(workflow_run("start", start_properties()))
    [session] = catalog.sessions.values()

    await AbortExecutor().execute(workflow_run("abort", {"sessionId": session.id}))

    assert session.status == "cancelled"
    assert not worker.live
    [report] = httpx_mock.get_requests()
    assert json.loads(report.content)["outcome"] == "error"
    assert "Aborted" in app.port_client.report_run_completed.await_args.args[2]


async def test_abort_unknown_session_still_completes(app: MagicMock) -> None:
    await AbortExecutor().execute(workflow_run("abort", {"sessionId": "sess_missing"}))
    completed = app.port_client.report_run_completed.await_args.args
    assert completed[1:] == (True, "No live session sess_missing")


async def test_create_adds_agent(app: MagicMock) -> None:
    run = workflow_run("create", {"name": "Acme", "model": "fast"})
    await CreateExecutor().execute(run)

    agent = catalog.agents[run.output["agentId"]]
    assert agent.instructions == "Acme"
    assert run.output["url"] == f"http://localhost:8000/agents/{agent.id}"
    app.integration.register_raw.assert_awaited_once()


async def test_create_uses_the_golden_path(
    app: MagicMock, httpx_mock: HTTPXMock
) -> None:
    app.config.integration.config["agent_golden_path_identifier"] = "new_agent"
    httpx_mock.add_response(
        url=f"{API_URL}/actions/new_agent/runs",
        json={"run": {"output": {"agentId": "agent_42"}}},
    )

    run = workflow_run(
        "create", {"name": "Acme", "model": "fast", "config": {"team": "core"}}
    )
    await CreateExecutor().execute(run)

    assert run.output["agentId"] == "agent_42"
    [request] = httpx_mock.get_requests()
    assert json.loads(request.content)["properties"] == {
        "name": "Acme",
        "model": "fast",
        "instructions": None,
        "team": "core",
    }
