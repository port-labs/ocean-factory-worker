import json
from pathlib import Path
from typing import Any

from port_ocean.config.dynamic import default_config_factory
from port_ocean.core.integration_definitions.syncer import build_definitions

from integration import FactoryWorkerIntegration

ROOT = Path(__file__).resolve().parents[1]


def _definitions() -> dict[str, dict[str, Any]]:
    return {
        name: definition.to_json_dict()
        for name, definition in build_definitions(
            FactoryWorkerIntegration, ROOT
        ).items()
    }


def test_publishes_every_definition() -> None:
    assert set(_definitions()) == {
        "spec",
        "port-app-config",
        "port-app-config-ui",
        "factory-executor",
        "actions",
    }


def test_factory_executor_contract() -> None:
    definitions = _definitions()
    executor = definitions["factory-executor"]
    assert executor["actions"] == {
        "start": {"name": "start"},
        "resume": {"name": "start"},
        "cancel": {"name": "abort"},
    }

    actions = {action["name"]: action for action in definitions["actions"]["actions"]}
    assert set(actions) == {"create", "start", "abort"}
    start_inputs = actions["start"]["inputs"]
    assert start_inputs["required"] == ["prompt"]
    settings = executor["settingsSchema"]["properties"]
    assert set(start_inputs["properties"]) == set(settings) | {
        "prompt",
        "sessionId",
        "task",
    }
    assert settings["apiToken"]["sensitive"] is True
    assert start_inputs["properties"]["apiToken"]["sensitive"] is True


def test_example_factory_line_uses_real_stage_settings() -> None:
    line = json.loads((ROOT / "examples/factory-line/line.json").read_text())
    settings = _definitions()["factory-executor"]["settingsSchema"]["properties"]

    for stage in line["stages"]:
        assert set(stage["executor_settings"]["config"]) <= set(settings)


def test_spec_configuration_loads_and_leaves_actions_to_the_code() -> None:
    spec = _definitions()["spec"]
    assert "actions" not in spec
    assert spec["actionsProcessingEnabled"] is True

    config = default_config_factory(spec["configurations"])()
    assert config.model_dump(mode="json") == {
        "session_base_url": "http://localhost:8000",
        "agent_golden_path_identifier": None,
        "webhook_signing_secret": None,
    }
