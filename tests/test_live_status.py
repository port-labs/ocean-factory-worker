import hashlib
import hmac
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from port_ocean.core.handlers.webhook.webhook_event import EventPayload, WebhookEvent

from factory.catalog import SessionRecord, catalog
from factory.webhook import SessionWebhookProcessor
from integration import FactoryWorkerPortAppConfig

PLATFORM_SESSION = {
    "id": "sess_1",
    "status": "ended",
    "usage": {"input_tokens": 7},
    "pull_requests": [{"url": "https://github.com/a/b/pull/9"}],
}
BODY = b'{"session": {"id": "sess_1"}}'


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


def _processor(
    payload: EventPayload, request: MagicMock | None = None
) -> SessionWebhookProcessor:
    event = WebhookEvent(
        trace_id="trace", payload=payload, headers={}, original_request=request
    )
    return SessionWebhookProcessor(event)


async def test_webhook_returns_rows_for_each_kind() -> None:
    payload = {"session": PLATFORM_SESSION}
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

    [row] = sessions.updated_raw_results
    assert row["status"] == "ended"
    assert row["input_tokens"] == 7
    assert [row["number"] for row in pull_requests.updated_raw_results] == [9]


@pytest.mark.parametrize(
    "secret, signing_secret, authenticated",
    [
        ("top-secret", "top-secret", True),
        ("top-secret", "wrong", False),
        (None, "top-secret", False),
    ],
)
async def test_webhook_signature_covers_the_raw_body(
    app: MagicMock, secret: str | None, signing_secret: str, authenticated: bool
) -> None:
    app.config.integration.config["webhook_signing_secret"] = secret
    signature = hmac.new(signing_secret.encode(), BODY, hashlib.sha256).hexdigest()
    request = MagicMock(body=AsyncMock(return_value=BODY))

    result = await _processor({}, request).authenticate(
        {}, {"x-signature": f"sha256={signature}"}
    )

    assert result is authenticated
