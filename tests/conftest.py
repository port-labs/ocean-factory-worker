from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from port_ocean.context.ocean import ocean
from port_ocean.core.models import WorkflowNodeRun

from factory.catalog import catalog
from factory.worker import ExampleWorker, get_worker

API_URL = "https://api.port.io/v1"
REPORT_URL = f"{API_URL}/factory/work-items/fix-sso-login/report"


def task_envelope() -> dict[str, Any]:
    return {
        "stage_run": "fix-sso-login.r1",
        "attempt": {"number": 1, "max": 3},
        "work_item": {"identifier": "fix-sso-login", "title": "Login fails on SSO"},
        "line": "bugs",
        "stage": {
            "identifier": "fix",
            "title": "Fix",
            "instructions": "Open a PR that fixes SSO login",
        },
        "inputs": {},
        "report": {"url": REPORT_URL, "heartbeat_seconds": 300},
    }


def start_properties(**properties: Any) -> dict[str, Any]:
    return {"prompt": "Fix the SSO login loop", "task": task_envelope(), **properties}


def workflow_run(action: str, properties: dict[str, Any]) -> WorkflowNodeRun:
    return WorkflowNodeRun.parse_obj(
        {
            "identifier": "run-1",
            "status": "IN_PROGRESS",
            "config": {
                "type": "INTEGRATION_ACTION",
                "installationId": "acme-agents",
                "integrationProvider": "ocean-factory-worker",
                "integrationInvocationType": action,
                "integrationActionExecutionProperties": properties,
            },
        }
    )


@pytest.fixture(autouse=True)
async def app(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[MagicMock]:
    """A fake Ocean app behind the ``ocean`` context every module imports."""
    app = MagicMock()
    app.config.integration.config = {
        "session_base_url": "http://localhost:8000",
        "agent_golden_path_identifier": None,
        "webhook_signing_secret": None,
    }
    app.port_client.client = httpx.AsyncClient()
    app.port_client.auth.api_url = API_URL
    app.port_client.auth.headers = AsyncMock(
        return_value={"Authorization": "Bearer port-api-token"}
    )
    app.port_client.update_run_started = AsyncMock()
    app.port_client.report_run_completed = AsyncMock()
    app.integration.register_raw = AsyncMock()
    monkeypatch.setattr(ocean, "_app", app)

    catalog.reset()
    get_worker.cache_clear()
    yield app


@pytest.fixture
async def worker() -> AsyncIterator[ExampleWorker]:
    """The process's worker, slowed down so sessions stay live during a test."""
    worker = get_worker()
    worker.mock_step_seconds = 60
    yield worker
    for supervisor in worker.live.values():
        supervisor.cancel()
