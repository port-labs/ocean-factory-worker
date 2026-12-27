import hashlib
import hmac
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from port_ocean.core.handlers.webhook.webhook_event import WebhookEvent

from factory.catalog import SessionRecord, catalog
from factory.examples import polling_live_status
from factory.examples.webhook_live_status import SessionWebhookProcessor
from integration import FactoryWorkerPortAppConfig

VENDOR_SESSION = {
    "id": "sess_1",
    "status": "ended",
    "usage": {"input_tokens": 7},
    "pull_requests": [{"url": "https://github.com/a/b/pull/9"}],
}


@pytest.fixture(autouse=True)
def session() -> SessionRecord:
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


def _processor(payload: dict[str, Any]) -> SessionWebhookProcessor:
    return SessionWebhookProcessor(
        WebhookEvent(trace_id="trace", payload=payload, headers={})
    )


async def test_polling_applies_vendor_status(
    monkeypatch: pytest.MonkeyPatch, session: SessionRecord
) -> None:
    monkeypatch.setattr(
        polling_live_status,
        "fetch_vendor_sessions",
        AsyncMock(return_value=[VENDOR_SESSION]),
    )

    [row] = await polling_live_status.refresh_sessions_from_vendor()

    assert row["status"] == "ended"
    assert row["input_tokens"] == 7
    assert row["pull_request_urls"] == ["https://github.com/a/b/pull/9"]


async def test_webhook_returns_rows_for_each_kind() -> None:
    payload = {"session": VENDOR_SESSION}
    processor = _processor(payload)
    config = FactoryWorkerPortAppConfig.parse_obj(
        yaml.safe_load(
            (
                Path(__file__).resolve().parents[1]
                / ".port/resources/port-app-config.yml"
            ).read_text()
        )
    )
    resources = {resource.kind: resource for resource in config.resources}

    assert await processor.validate_payload(payload)
    sessions = await processor.handle_event(payload, resources["session"])
    pull_requests = await processor.handle_event(payload, resources["pull_request"])

    assert [row["id"] for row in sessions.updated_raw_results] == ["sess_1"]
    assert [row["number"] for row in pull_requests.updated_raw_results] == [9]


@pytest.mark.parametrize(
    "secret, signature_secret, authenticated",
    [
        ("top-secret", "top-secret", True),
        ("top-secret", "wrong", False),
        (None, "top-secret", False),
    ],
)
async def test_webhook_signature(
    app: MagicMock,
    secret: str | None,
    signature_secret: str,
    authenticated: bool,
) -> None:
    app.config.integration.config["webhook_signing_secret"] = secret
    payload = {"session": VENDOR_SESSION}
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    signature = hmac.new(signature_secret.encode(), body, hashlib.sha256).hexdigest()

    result = await _processor(payload).authenticate(
        payload, {"x-signature": f"sha256={signature}"}
    )

    assert result is authenticated
