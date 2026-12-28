from pathlib import Path
from typing import Any

import jq
import yaml

from factory.catalog import SessionRecord, catalog
from factory.worker import get_worker

PORT_APP_CONFIG = yaml.safe_load(
    (
        Path(__file__).resolve().parents[1] / ".port/resources/port-app-config.yml"
    ).read_text()
)


def _session() -> SessionRecord:
    session = SessionRecord(
        id="sess_1",
        title="Run",
        url="http://localhost:8000/sessions/sess_1",
        agent_id="example-worker",
        model="fast",
        prompt="p",
    )
    catalog.sessions[session.id] = session
    return session


def _map(kind: str, row: dict[str, Any]) -> dict[str, Any]:
    [resource] = [r for r in PORT_APP_CONFIG["resources"] if r["kind"] == kind]
    mappings = resource["port"]["entity"]["mappings"]

    def evaluate(expression: str) -> Any:
        return jq.compile(expression).input_value(row).first()

    return {
        "identifier": evaluate(mappings["identifier"]),
        "blueprint": evaluate(mappings["blueprint"]),
        "properties": {
            key: evaluate(value) for key, value in mappings["properties"].items()
        },
        "relations": {
            key: evaluate(value) for key, value in mappings.get("relations", {}).items()
        },
    }


def test_add_pull_request_keeps_known_details() -> None:
    session = _session()
    url = "https://github.com/acme/widgets/pull/3"
    catalog.add_pull_request(session, {"url": url, "title": "Fix widgets"})
    catalog.add_pull_request(session, {"url": url, "provider_status": "merged"})
    catalog.add_pull_request(session, {"url": "https://example.com/not-a-pr"})

    assert session.pull_request_urls == [url]
    [pull_request] = catalog.list_pull_requests()
    assert pull_request == {
        "catalog_id": "github:acme/widgets#3",
        "title": "Fix widgets",
        "provider": "github",
        "repository": "acme/widgets",
        "number": 3,
        "url": url,
        "provider_status": "merged",
    }


def test_port_app_config_maps_records_onto_system_blueprints() -> None:
    get_worker()
    session = _session()
    catalog.add_pull_request(session, {"url": "https://github.com/a/b/pull/1"})

    agent = _map("agent", catalog.list_agents()[0])
    assert agent["blueprint"] == "_agent"
    assert agent["identifier"] == "external_agent:example-worker"
    assert agent["properties"]["provider"] == "external_agent"
    assert None not in agent["properties"].values()

    mapped = _map("session", catalog.list_sessions()[0])
    assert mapped["blueprint"] == "_agent_session"
    assert mapped["properties"]["provider"] == "external_agent"
    assert mapped["properties"]["external_id"] == session.id
    assert mapped["relations"]["agent"] == agent["identifier"]
    assert None not in mapped["properties"].values()

    pull_request = _map("pull_request", catalog.list_pull_requests()[0])
    assert pull_request["blueprint"] == "_pull_request"
    assert pull_request["identifier"] == "github:a/b#1"
