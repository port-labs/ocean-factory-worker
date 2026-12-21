from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from factory.catalog import catalog
from factory.task import Task, parse_factory_task

REPORT_URL = "https://api.getport.io/v1/factory/work-items/PORT-1234-fix-login/report"
PORT_API_AUTH_HEADER = "Bearer port-api-token"


def sample_envelope(**overrides: Any) -> dict[str, Any]:
    envelope: dict[str, Any] = {
        "stage_run": "str_abc123",
        "attempt": {"number": 1, "max": 3, "deadline": "2026-12-13T16:00:00Z"},
        "work_item": {
            "identifier": "PORT-1234-fix-login",
            "title": "Login fails on SSO",
            "description": "SSO redirect loops",
            "source_url": "https://jira.example/browse/PORT-1234",
            "requested_by": "dana@acme.com",
        },
        "line": "bugs",
        "stage": {
            "identifier": "fix",
            "title": "Fix",
            "instructions": "Open a PR that fixes SSO login",
            "config": {"model": "fast", "playbook": "default"},
        },
        "inputs": {"artifacts": {"repro_test": "tests/test_sso.py::test_login"}},
        "expected_output": {
            "properties": {"pr_url": {"type": "string", "format": "url"}},
            "required": ["pr_url"],
        },
        "feedback": {},
        "report": {
            "url": REPORT_URL,
            "heartbeat_seconds": 300,
        },
        "prompt": "Fix the SSO login loop and open a PR.",
    }
    envelope.update(overrides)
    return envelope


def task_execution_properties(**envelope_overrides: Any) -> dict[str, Any]:
    return {"task": sample_envelope(**envelope_overrides)}


@pytest.fixture(autouse=True)
def _reset_catalog() -> None:
    catalog.reset()
    yield
    catalog.reset()


@pytest.fixture(autouse=True)
def _port_api_auth_for_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    port_client = MagicMock()
    port_client.client = httpx.AsyncClient()
    port_client.auth.api_url = "https://api.getport.io/v1"
    port_client.auth.headers = AsyncMock(
        return_value={"Authorization": PORT_API_AUTH_HEADER}
    )
    ocean = MagicMock()
    ocean.port_client = port_client
    monkeypatch.setattr("port_ocean.context.ocean.ocean", ocean)


@pytest.fixture
def envelope() -> dict[str, Any]:
    return sample_envelope()


@pytest.fixture
def task(envelope: dict[str, Any]) -> Task:
    return parse_factory_task({"task": envelope})
