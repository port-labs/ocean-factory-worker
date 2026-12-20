from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from actions.abort_executor import AbortExecutor
from actions.create_executor import CreateExecutor
from actions.start_executor import StartExecutor
from factory.catalog import AgentRecord, catalog
from factory.task import parse_factory_task
from factory.worker import ExampleWorker
from tests.conftest import REPORT_URL, task_execution_properties


def _run(properties: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        id="run-1",
        execution_properties=properties,
        output={},
    )


def _port_client() -> MagicMock:
    client = MagicMock()
    client.post_run_log = AsyncMock()
    client.update_run_started = AsyncMock()
    client.report_run_completed = AsyncMock()
    return client


@pytest.mark.asyncio
async def test_start_dispatches_and_completes_ocean_run() -> None:
    properties = task_execution_properties()
    worker = ExampleWorker(mock_step_seconds=5.0)
    session = await worker.start(parse_factory_task(properties))
    worker.dispatch = AsyncMock(return_value=session)  # type: ignore[method-assign]
    executor = StartExecutor()
    port_client = _port_client()
    with (
        patch("actions.start_executor.ocean") as ocean,
        patch.object(executor, "worker", return_value=worker),
        patch.object(executor, "register_entity", new=AsyncMock()),
    ):
        ocean.port_client = port_client
        await executor.execute(_run(properties))  # type: ignore[arg-type]

    port_client.update_run_started.assert_awaited()
    extra = port_client.update_run_started.await_args.kwargs["extra_output"]
    assert extra["dispatched"] is True
    assert extra["sessionId"] == session.id
    assert extra["url"] == session.url
    assert "session" not in extra
    port_client.report_run_completed.assert_awaited()
    assert port_client.report_run_completed.await_args.args[1] is True


@pytest.mark.asyncio
async def test_start_rejects_bad_envelope() -> None:
    executor = StartExecutor()
    with pytest.raises(Exception, match="Invalid factory task envelope"):
        await executor.execute(_run({"task": {"stage_run": "str_only"}}))  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_create_provisions_and_upserts_agent() -> None:
    executor = CreateExecutor()
    port_client = _port_client()
    worker = ExampleWorker()
    record = AgentRecord(
        id="agent_abc",
        name="Acme",
        model="fast",
        prompt="Do work",
        url="http://localhost:8000/agents/agent_abc",
    )
    catalog.reset()
    with (
        patch("actions.create_executor.ocean") as ocean,
        patch.object(executor, "worker", return_value=worker),
        patch.object(executor, "register_entity", new=AsyncMock()) as register,
        patch(
            "actions.create_executor.provision_agent",
            new=AsyncMock(return_value=record),
        ),
    ):
        ocean.port_client = port_client
        await executor.execute(
            _run({"name": "Acme", "model": "fast", "instructions": "Do work"})  # type: ignore[arg-type]
        )

    port_client.report_run_completed.assert_awaited()
    register.assert_awaited()
    assert catalog.agents.get("agent_abc") is record


@pytest.mark.asyncio
async def test_abort_strips_external_worker_session_prefix() -> None:
    executor = AbortExecutor()
    port_client = _port_client()
    worker = ExampleWorker(mock_step_seconds=5.0)
    session = await worker.dispatch(parse_factory_task(task_execution_properties()))
    assert worker.live(session.id) is not None
    abort_spy = AsyncMock(wraps=worker.abort)
    with (
        patch("actions.abort_executor.ocean") as ocean,
        patch.object(executor, "worker", return_value=worker),
        patch.object(worker, "abort", abort_spy),
        patch.object(executor, "register_entity", new=AsyncMock()),
        patch("actions.abort_executor.report_work_item", new=AsyncMock()),
    ):
        ocean.port_client = port_client
        await executor.execute(
            _run({"sessionId": f"external_worker:{session.id}"})  # type: ignore[arg-type]
        )
    abort_spy.assert_awaited_once_with(session.id)
    port_client.report_run_completed.assert_awaited()


@pytest.mark.asyncio
async def test_abort_unknown_session_still_completes() -> None:
    executor = AbortExecutor()
    port_client = _port_client()
    worker = ExampleWorker()
    with (
        patch("actions.abort_executor.ocean") as ocean,
        patch.object(executor, "worker", return_value=worker),
        patch.object(executor, "register_entity", new=AsyncMock()),
    ):
        ocean.port_client = port_client
        await executor.execute(_run({"sessionId": "sess_missing"}))  # type: ignore[arg-type]
    port_client.report_run_completed.assert_awaited()


def test_spec_action_names_match_executors() -> None:
    spec = json.loads(
        (Path(__file__).resolve().parents[1] / ".port" / "spec.json").read_text()
    )
    names = {action["name"] for action in spec["actions"]}
    assert names == {
        CreateExecutor.ACTION_NAME,
        StartExecutor.ACTION_NAME,
        AbortExecutor.ACTION_NAME,
    }
    assert "heartbeat" not in names
    assert spec["actionsProcessingEnabled"] is True
    assert "factoryExecutor" not in spec
    kinds = {
        resource["kind"]
        for feature in spec["features"]
        for resource in feature["resources"]
    }
    assert kinds == {"agent", "session", "pull_request"}


def test_port_app_config_maps_system_blueprints() -> None:
    config = yaml.safe_load(
        (
            Path(__file__).resolve().parents[1]
            / ".port"
            / "resources"
            / "port-app-config.yml"
        ).read_text()
    )
    by_kind = {item["kind"]: item for item in config["resources"]}
    assert by_kind["agent"]["port"]["entity"]["mappings"]["blueprint"] == '"_agent"'
    assert (
        by_kind["session"]["port"]["entity"]["mappings"]["blueprint"]
        == '"_agent_session"'
    )
    agent_props = by_kind["agent"]["port"]["entity"]["mappings"]["properties"]
    session_props = by_kind["session"]["port"]["entity"]["mappings"]["properties"]
    assert "model" in agent_props
    assert "instructions" in agent_props
    assert "url" in agent_props
    assert "cost_usd" in session_props
    assert "input_tokens" in session_props
    assert "output_tokens" in session_props
    pr = by_kind["pull_request"]["port"]["entity"]["mappings"]
    assert pr["blueprint"] == '"_pull_request"'
    assert pr["identifier"] == ".catalog_id"
    pr_props = pr["properties"]
    for field in (
        "provider",
        "repository",
        "number",
        "url",
        "provider_status",
        "source_branch",
        "target_branch",
        "created_at",
    ):
        assert field in pr_props
    assert "relations" not in pr


def test_report_url_constant_used_in_fixture() -> None:
    assert "work-items" in REPORT_URL
