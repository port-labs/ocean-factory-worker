from __future__ import annotations

import pytest

from factory.task import FACTORY_TASK_VERSION, FactoryTaskParseError, parse_factory_task
from tests.conftest import sample_envelope


def test_parse_root_envelope() -> None:
    task = parse_factory_task(sample_envelope())
    assert task.version == FACTORY_TASK_VERSION
    assert task.stage_run == "str_abc123"
    assert task.work_item.identifier == "PORT-1234-fix-login"
    assert task.reporting.url.endswith("/report")
    assert task.stage.config["model"] == "fast"
    assert task.continue_session_id is None


def test_parse_nested_task_wrapper() -> None:
    task = parse_factory_task({"task": sample_envelope()})
    assert task.work_item.title == "Login fails on SSO"


def test_parse_session_continue_alias() -> None:
    task = parse_factory_task(sample_envelope(session={"continue": "sess_9f2"}))
    assert task.continue_session_id == "sess_9f2"
    assert task.session is not None
    assert task.session.continue_id == "sess_9f2"


def test_reject_wrong_version() -> None:
    with pytest.raises(FactoryTaskParseError, match="Unsupported factory task version"):
        parse_factory_task(sample_envelope(version="factory.task/v0"))


def test_reject_missing_required() -> None:
    with pytest.raises(FactoryTaskParseError, match="Invalid factory.task/v1"):
        parse_factory_task({"version": "factory.task/v1"})
