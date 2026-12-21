from __future__ import annotations

import pytest

from factory.task import FactoryTaskParseError, parse_factory_task
from tests.conftest import sample_envelope, task_execution_properties


def test_parse_task_wrapper() -> None:
    task = parse_factory_task(task_execution_properties())
    assert task.stage_run == "str_abc123"
    assert task.work_item.identifier == "PORT-1234-fix-login"
    assert task.reporting.url.endswith("/report")
    assert task.stage.config["model"] == "fast"
    assert task.continue_session_id is None


def test_parse_session_continue_alias() -> None:
    task = parse_factory_task(
        task_execution_properties(session={"continue": "sess_9f2"})
    )
    assert task.continue_session_id == "sess_9f2"
    assert task.session is not None
    assert task.session.continue_id == "sess_9f2"


def test_reject_missing_task_wrapper() -> None:
    with pytest.raises(FactoryTaskParseError, match='expected {"task":'):
        parse_factory_task(sample_envelope())


def test_reject_missing_required_fields() -> None:
    with pytest.raises(FactoryTaskParseError, match="Invalid factory task envelope"):
        parse_factory_task({"task": {"stage_run": "str_abc123"}})
