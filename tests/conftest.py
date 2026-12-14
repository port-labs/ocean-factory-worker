from __future__ import annotations

from typing import Any

import pytest

from factory.task import Task, parse_factory_task
from factory.worker import reset_worker

REPORT_URL = "https://api.getport.io/v1/factory/work-items/PORT-1234-fix-login/report"


def sample_envelope(**overrides: Any) -> dict[str, Any]:
    envelope: dict[str, Any] = {
        "version": "factory.task/v1",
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
            "token": "try-jwt",
            "heartbeat_seconds": 300,
        },
        "prompt": "Fix the SSO login loop and open a PR.",
    }
    envelope.update(overrides)
    return envelope


@pytest.fixture(autouse=True)
def _reset_runtime() -> None:
    reset_worker()
    yield
    reset_worker()


@pytest.fixture
def envelope() -> dict[str, Any]:
    return sample_envelope()


@pytest.fixture
def task(envelope: dict[str, Any]) -> Task:
    return parse_factory_task(envelope)
