from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from port_ocean.core.handlers.port_app_config.models import ResourceConfig

from factory.examples.webhook_live_status import (
    ExampleSessionWebhookProcessor,
    _webhook_signature_hex,
)
from integration import ObjectKind


class _TestWebhookProcessor(ExampleSessionWebhookProcessor):
    async def get_matching_kinds(self, payload: dict[str, Any]) -> list[str]:
        return []

    async def should_process_event(
        self, payload: dict[str, Any], resource: ResourceConfig
    ) -> bool:
        return True

    async def validate_payload(self, payload: dict[str, Any]) -> bool:
        return True


def _processor() -> _TestWebhookProcessor:
    return _TestWebhookProcessor.__new__(_TestWebhookProcessor)


@pytest.mark.asyncio
async def test_authenticate_false_when_secret_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ocean = MagicMock()
    ocean.integration_config = {}
    monkeypatch.setattr(
        "factory.examples.webhook_live_status.ocean",
        ocean,
    )
    processor = _processor()
    assert await processor.authenticate({"kind": ObjectKind.SESSION}, {}) is False


@pytest.mark.asyncio
async def test_authenticate_rejects_invalid_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "top-secret"
    payload = {
        "kind": ObjectKind.SESSION,
        "data": {"id": "sess_1", "status": "running"},
    }
    ocean = MagicMock()
    ocean.integration_config = {"webhook_signing_secret": secret}
    monkeypatch.setattr(
        "factory.examples.webhook_live_status.ocean",
        ocean,
    )
    processor = _processor()
    assert await processor.authenticate(payload, {"X-Signature": "not-valid"}) is False


@pytest.mark.asyncio
async def test_authenticate_accepts_valid_hmac_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "top-secret"
    payload = {
        "kind": ObjectKind.SESSION,
        "data": {"id": "sess_1", "status": "running"},
    }
    signature = _webhook_signature_hex(secret, payload)
    ocean = MagicMock()
    ocean.integration_config = {"webhook_signing_secret": secret}
    monkeypatch.setattr(
        "factory.examples.webhook_live_status.ocean",
        ocean,
    )
    processor = _processor()
    assert await processor.authenticate(payload, {"x-signature": signature}) is True
    assert (
        await processor.authenticate(payload, {"X-Signature": f"sha256={signature}"})
        is True
    )
